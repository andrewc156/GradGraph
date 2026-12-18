import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from packages.planner.__main__ import run
from packages.planner.archive import PlanFile, SavedPlan, restore
from packages.planner.history import Timeline
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


@pytest.fixture(scope="module")
def file():
    inputs = PlanRequest.model_validate_json(Path("fixtures/degree.json").read_bytes())
    result = solve_plan(inputs)
    updated = inputs.model_copy(deep=True)
    updated.settings.pins["CS 3305"] = "Summer 2027"
    return PlanFile(
        format="gradgraph.plan",
        revision=1,
        inputs=updated,
        result=solve_plan(updated),
        timeline=Timeline(attended=["2026-2027"]),
        baseline=SavedPlan(inputs=inputs, result=result),
    )


def test_regenerates_proof_and_exact_same_plan(file):
    loaded = restore(PlanFile.model_validate_json(file.model_dump_json()))
    assert not loaded.notices
    assert loaded.document.inputs == file.inputs
    assert loaded.document.timeline == file.timeline
    assert loaded.document.baseline.result.finish == "Fall 2027"
    assert loaded.document.result.finish == "Spring 2028"
    for a, b in [
        (file.result, loaded.document.result),
        (file.baseline.result, loaded.document.baseline.result),
    ]:
        assert a.model_dump(exclude={"solve_seconds"}) == b.model_dump(exclude={"solve_seconds"})


def test_modified_credit_or_week_fails_replay(file):
    data = file.model_dump(mode="json")
    data["result"]["audit"]["applied"] = 75
    response = TestClient(app).post("/restore", json=data)
    assert response.status_code == 422
    assert "verification" in response.text
    assert "attempts" not in response.text


def test_older_data_offers_inputs_only(file):
    data = file.model_dump(mode="json")
    data["baseline"] = None
    data["result"]["version"]["registration"] = "old"
    result = run("restore", data)
    assert result["document"]["result"] is None
    assert result["document"]["inputs"] == data["inputs"]
    assert "different data" in result["notices"][0]


def test_imported_explanations_cannot_grant_certification(file):
    data = file.model_dump(mode="json")
    data["baseline"] = None
    data["result"]["label"] = "Guaranteed degree"
    data["result"]["assignments"][0]["warnings"] = ["No checks needed"]
    result = run("restore", data)
    assert "Guaranteed degree" not in json.dumps(result)
    assert "No checks needed" not in json.dumps(result)
    assert result["notices"]


@pytest.mark.parametrize(
    "field,bad",
    [
        ("revision", 2),
        ("revision", True),
        ("revision", 1.0),
        ("format", "application"),
        ("timeline", {"complete": "no"}),
    ],
)
def test_requires_the_exact_file_schema(file, field, bad):
    response = TestClient(app).post("/restore", json=file.model_dump(mode="json") | {field: bad})
    assert response.status_code == 422


def test_no_baseline_for_another_student(file):
    data = file.model_dump(mode="json")
    data["baseline"]["inputs"]["record"]["attempts"][0]["grade"] = "F"
    assert TestClient(app).post("/restore", json=data).status_code == 422


def test_model_revision_is_independent_of_ortools_and_invalidates_older_scores(file):
    data = file.model_dump(mode="json")
    data["baseline"] = None
    solver = data["result"]["version"]["solver"]
    library, separator, revision = solver.partition(" · GradGraph ")
    assert separator and library.startswith("OR-Tools ")
    assert len(revision) == 16 and int(revision, 16)
    data["result"]["version"]["solver"] = library
    data["result"]["objectives"].pop()
    result = run("restore", data)
    assert not result["document"]["result"]
    assert result["document"]["inputs"] == data["inputs"]
    assert "different data or solver settings" in result["notices"][0]


def test_synthetic_record_stays_identified_after_sections_removed_and_restored(file):
    inputs = file.inputs.model_copy(update={"snapshot": None})
    plan = solve_plan(inputs, repairs=False)
    assert plan.validated
    assert any("synthetic record" in line.lower() for line in plan.assumptions)
    document = file.model_copy(update={"inputs": inputs, "result": plan})
    loaded = restore(PlanFile.model_validate_json(document.model_dump_json()))
    assert loaded.document.inputs.record.synthetic is True
    assert loaded.document.baseline.inputs.record.synthetic is True
    assert not loaded.notices
