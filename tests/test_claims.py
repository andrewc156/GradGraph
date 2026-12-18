"""Reconstruct academic and scheduling warnings even when the numerical totals still agree."""

from copy import deepcopy

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


@pytest.fixture(scope="module")
def record():
    req = passing_record(CURRENT)
    req.attempts = [a for a in req.attempts if a.course != "CS 4850"]
    return req


@pytest.fixture(scope="module")
def missing(record):
    view = allocate(record).model_dump(mode="json")
    assert not check_audit(record, view)
    return view


@pytest.mark.parametrize(
    "change",
    [
        "status",
        "missing",
        "duplicate",
        "state",
        "warning",
        "trace",
        "unused",
        "empty",
        "invalid",
        "unknown",
        "totals",
        "progress",
        "source",
        "decision",
    ],
)
def test_replay_rejects_unsubstantiated_credit_claims(record, missing, change):
    data = deepcopy(missing)
    progress = {p["rule"]["id"]: p for p in data["progress"]}
    absent = progress["major.CS4850"]
    course = progress["major.CS3305"]
    if change == "status":
        data["status"] = "infeasible"
    if change == "missing":
        data["progress"].pop()
    if change == "duplicate":
        data["progress"][-1] = data["progress"][0]
    if change == "state":
        absent["state"] = "review"
    if change == "warning":
        data["review"].append("All requirements met")
    if change == "trace":
        absent["issues"].append("No prerequisite check required")
    if change == "unused":
        req = record.model_copy(deep=True)
        req.attempts.extend(
            [
                req.attempts[0].model_copy(
                    update={"id": "spare", "course": "HIST 3304", "credits": 3}
                )
            ]
        )
        data = allocate(req).model_dump(mode="json")
        data["unused"][0]["reason"] = "Drop all future courses"
        assert check_audit(req, data)
        return
    if change == "empty":
        data["progress"] = []
    if change == "invalid":
        del data["unused"]
    if change == "unknown":
        course["evidence"][0]["attempt_id"] = "unknown"
    if change == "totals":
        data["attempted"] += 3
    if change == "progress":
        data["in_progress"] += 1
    if change == "source":
        course["evidence"][0]["reason"] = "Additional credit"
    if change == "decision":
        course["evidence"][0]["authorization"] = "Fabricated permission"
    assert check_audit(record, data)


@pytest.fixture(scope="module")
def recommendation(record):
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3})
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated and plan.audit.validated
    return req, plan.model_dump(mode="json")


@pytest.mark.parametrize(
    "change",
    [
        "label",
        "claimed_failure",
        "repairs",
        "diagnostic",
        "assumptions",
        "limits",
        "warnings",
        "reason",
        "duplicate",
        "review",
        "unverified",
    ],
)
def test_the_plan_has_to_explain_itself(recommendation, change):
    req, raw = recommendation
    data = deepcopy(raw)
    item = data["assignments"][0]
    if change == "label":
        data["label"] = "Guaranteed degree"
    if change == "assumptions":
        data["assumptions"] = []
    if change == "limits":
        data["limits"] = []
    if change == "claimed_failure":
        data["conflicts"] = ["Conflict"]
    if change == "repairs":
        data["repairs"] = [
            {"status": "optimal", "finish": data["finish"], "change": "Invented", "settings": {}}
        ]
    if change == "diagnostic":
        data["diagnostic"] = "Invalid"
    if change == "warnings":
        item["warnings"] = []
    if change == "reason":
        item["reason"] = "Requested course"
    if change == "duplicate":
        item["requirements"] *= 2
    if change == "review":
        data["audit"]["review"].append("All checks cleared")
    if change == "unverified":
        data["audit"]["validated"] = False
    assert raw != data
    assert check_plan(req, data)


def test_dividing_one_entry_in_the_same_requirement_cannot_duplicate_its_trace(record, missing):
    data = deepcopy(missing)
    target = next(p for p in data["progress"] if p["rule"]["id"] == "major.CS3305")
    piece = target["evidence"][0]
    assert piece["hours"] == 3
    target["evidence"] = [piece | {"hours": 1}, piece | {"hours": 2}]
    assert any("Duplicate use" in e for e in check_audit(record, data))


def test_a_label_cannot_hide_inconsistent_credits_or_other_facts(recommendation):
    from packages.planner.plan_check import PLAN_TEXT

    req, raw = recommendation
    data = deepcopy(raw)
    data["label"] = "Invented guarantee"
    assert check_plan(req, data) == [PLAN_TEXT]
    data["audit"]["earned"] += 3
    assert any("Credit total" in e for e in check_plan(req, data))
