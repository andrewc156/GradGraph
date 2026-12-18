import json
from pathlib import Path

import pytest

from packages.planner.audit import audit
from packages.planner.audit_check import check_audit
from packages.planner.audit_types import AuditRequest
from packages.planner.catalog import CURRENT, catalog
from packages.planner.records import Approval

CONCENTRATIONS = {
    "ai": ["AI 3642", "AI 4267", "AI 4732", "AI 4742", "AI 4277"],
    "data": ["CS 4265", "CS 4412", "CS 4422", "CS 4522", "CS 4524"],
    "cyber": ["CS 3626", "CS 4612", "CS 4622", "CS 4626", "IT 4823"],
}


def transcript(branch="general"):
    data = json.loads(Path("fixtures/current.json").read_text())
    if branch in CONCENTRATIONS:
        data["branch"] = branch
        ids = ["i1", "i2", "i3", "j2", "j3"]
        for row in data["attempts"]:
            if row["id"] in ids:
                row["course"] = CONCENTRATIONS[branch][ids.index(row["id"])]
    return AuditRequest.model_validate(data)


@pytest.mark.parametrize("path", ["general", *CONCENTRATIONS])
def test_pathways(path):
    req = transcript(path)
    assert sum(item.credits for item in req.attempts) == 120
    view = audit(req).posted
    assert view.complete and view.validated
    assert view.applied == view.earned == 120 and not view.unused
    assert all(r.state == "met" for r in view.progress)
    assert sum(a.hours for r in view.progress for a in r.evidence) == 120
    assert not check_audit(req, view.model_dump(mode="json"))
    next(row for row in req.attempts if row.id == "j3").course = "GEOG 1101"
    miss = audit(req).posted
    assert miss.earned == 120 and not miss.complete
    assert any(s.state == "unmet" and s.rule.group == "electives" for s in miss.progress)


def test_applied_math_surplus_and_science_pair():
    req = transcript()
    calc = next(a for a in req.attempts if a.id == "b2")
    calc.course = "STAT 1401"
    calc.credits = 3
    assert audit(req).posted.applied == 119
    lab = next(a for a in req.attempts if a.id == "e2")
    lab.course = "CHEM 1211L"
    assert audit(req).posted.applied == 118


def test_no_unverified_prefix_resolution_and_scoped_equivalence():
    req = transcript("ai")
    next(a for a in req.attempts if a.id == "i1").course = "CS 3642"
    assert not audit(req).posted.complete
    exception = Approval(
        kind="prerequisite",
        courses=["CS 3642"],
        substitutes_for=["AI 3642"],
        status="documented",
        evidence="Example approval",
    )
    req.approvals = [exception]
    assert not audit(req).posted.complete
    req.approvals = [exception.model_copy(update={"kind": "degree"})]
    assert audit(req).posted.complete


def test_grade_boundary_and_conditional_credit():
    req = transcript()
    row = next(a for a in req.attempts if a.id == "b4")
    row.grade = "C"
    assert audit(req).posted.complete
    row.grade = "D"
    assert not audit(req).posted.complete
    row.status = "in_progress"
    row.grade = None
    result = audit(req)
    assert not result.posted.complete and result.conditional.complete
    assert result.posted.earned == 119 and result.posted.in_progress == 1


def test_major_elective_cs_quota():
    req = transcript()
    next(a for a in req.attempts if a.id == "i2").course = "SWE 3683"
    assert not audit(req).posted.complete


def test_corruption_caught():
    req = transcript()
    payload = audit(req).posted.model_dump(mode="json")
    payload["progress"][0]["evidence"][0]["hours"] += 1
    assert check_audit(req, payload)


def test_synthetic_flag_identifies_the_demo_without_skipping_audit():
    demo = AuditRequest.model_validate_json(Path("fixtures/current.json").read_bytes())
    assert audit(demo).synthetic
    demo.attempts = [a for a in demo.attempts if a.course != "CS 4850"]
    result = audit(demo)
    own = audit(demo.model_copy(update={"synthetic": False}))
    assert not result.posted.complete
    assert result.posted == own.posted
    assert not own.synthetic


def test_current_identity():
    degree = catalog(CURRENT)
    assert degree.year == "2026-2027" and set(degree.pathways) == {"ai", "data", "cyber", "general"}
    assert degree.progression == []
    assert {"CSE 3801", "STAT 2332"} <= degree.courses.keys()
