"""A critical path is a measured counterfactual, including the zero-delay control."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from packages.planner.__main__ import run
from packages.planner.alternatives import ScenarioComparison, Variant, compare_plans
from packages.planner.comparison import CatalogComparison, compare_catalogs
from packages.planner.explain import ExplainRequest, explain
from packages.planner.history import Timeline
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest


@pytest.fixture
def scenario():
    return PlanRequest.model_validate_json(Path("fixtures/degree.json").read_bytes())


def test_prove_a_specific_chain_and_replay_the_changed_request(scenario):
    before = scenario.model_dump()
    report = explain(ExplainRequest(scenario=scenario, course="CS3305", action="delay"))
    assert scenario.model_dump() == before
    assert report.baseline_finish == "Fall 2027"
    assert report.result.finish == "Spring 2028"
    assert report.delta.terms == 1 and report.delta.finish_proven and report.bottleneck
    assert report.delta.credits == 0
    assert [(edge.source, edge.target) for edge in report.chain] == [
        ("CS 3305", "CS 3502"),
        ("CS 3502", "CS 4850"),
    ]
    assert all(edge.rule_id and edge.timing == "prior" for edge in report.chain)
    changed = PlanRequest.model_validate(before | {"settings": report.settings})
    assert not check_plan(changed, report.result.model_dump(mode="json"))
    assert "CS 3305" in changed.settings.requested


def test_zero_is_a_measured_result(scenario):
    data = {"scenario": scenario.model_dump(mode="json"), "course": "CS4308", "action": "forbid"}
    report = run("explain", data)
    assert report["delta"]["terms"] == 0
    assert report["bottleneck"] is False and not report["chain"]
    assert "unchanged" in report["summary"]


def test_why_not_reports_first_unmet_branch_and_source(scenario):
    data = {
        "scenario": scenario.model_dump(mode="json"),
        "course": "CS4850",
        "action": "why_not",
        "term": "Summer 2027",
    }
    response = TestClient(app).post("/explain", json=data)
    assert response.status_code == 200
    report = response.json()
    assert "CS 3502" in report["issues"][0]
    assert report["enrollment"]["source"]["edition"] == "2026-2027"
    assert report["offering"]["state"] == "not_expected"
    assert not report["result"]
    data["term"] = "Summer 2037"
    assert TestClient(app).post("/explain", json=data).status_code == 422


def test_pins_are_never_silently_removed(scenario):
    scenario.settings.pins = {"CS 3305": "Spring 2027"}
    report = explain(
        ExplainRequest(scenario=scenario, course="CS3305", action="move", term="Summer 2027")
    )
    assert report.settings is None and "pinned" in report.issues[0]
    assert report.delta is None and report.bottleneck is None


def test_unproved_or_unavailable_plan_never_gets_a_delay(scenario):
    scenario.settings.time_limit = 0.001
    report = explain(ExplainRequest(scenario=scenario, course="CS3305", action="delay"))
    assert report.baseline_status == "timeout" and report.delta is None
    assert report.bottleneck is None
    scenario.settings.time_limit = 6
    scenario.settings.deadline = "Fall 2027"
    report = explain(ExplainRequest(scenario=scenario, course="CS3305", action="delay"))
    assert report.result.status == "infeasible" and not report.delta
    assert report.bottleneck is None


def test_deduplication_and_known_timing(scenario):
    a = scenario.settings
    request = ScenarioComparison(
        kind="scenarios",
        scenario=scenario,
        alternatives=[
            Variant(label="Duplicate", settings=a),
            Variant(
                label="Lower peak",
                settings=a.model_copy(update={"objective": "balanced", "deadline": "Spring 2028"}),
            ),
        ],
    )
    result = compare_plans(request)
    assert result.duplicates == ["Duplicate"] and len(result.alternatives) == 1
    alt = result.alternatives[0]
    assert alt.delta.terms == 1 and alt.delta.peak == -3
    assert not alt.delta.timing_complete and not alt.delta.finish_proven
    assert "3 fewer credits" in alt.delta.tradeoff
    response = TestClient(app).post("/compare", json=request.model_dump(mode="json"))
    assert response.status_code == 200 and response.json()["duplicates"] == ["Duplicate"]


def test_eleven_plans_use_identical_inputs_without_promoting_ineligible_editions(scenario):
    req = CatalogComparison(
        record=scenario.record,
        settings=scenario.settings,
        snapshot=scenario.snapshot,
        timeline=Timeline(complete=True, attended=["Fall 2024", "Summer 2026", "Fall 2026"]),
    )
    before = req.model_dump()
    result = compare_catalogs(req)
    assert before == req.model_dump()
    assert len(result.rows) == 11 and all(row.status for row in result.rows)
    assert len({row.version_used.sections for row in result.rows}) == 1
    assert len({row.version_used.registration for row in result.rows}) == 1
    assert len({row.version_used.degree for row in result.rows}) == 11
    assert all(row.finish is None and row.status == "incomplete" for row in result.rows[:5])
    assert result.rows[5].eligibility.label == "Hypothetical only"
    assert result.rows[5].finish == "Spring 2028"
    assert result.rows[8].eligibility.label == "Potentially eligible"
    assert result.rows[-1].eligibility.label == "Current record"
    assert result.rows[-1].finish == "Fall 2027" and result.rows[-1].remaining_load == 27
    assert result.rows[-1].conditional_terms == ["Summer 2027", "Fall 2027"]
