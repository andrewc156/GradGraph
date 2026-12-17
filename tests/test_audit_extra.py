from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app
from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.records import Approval, Attempt


def example():
    return AuditRequest.model_validate_json(Path("fixtures/current.json").read_bytes())


def test_real_surpluses_and_no_invented_hours():
    request = example()
    item = next(a for a in request.attempts if a.course == "MATH 1190")
    item.course = "MATH 1160"
    result = audit(request).posted
    assert not result.complete
    assert result.review
    assert all(a.course != "MATH 1160" for r in result.progress for a in r.evidence)
    request.allocation_pins = {"d1": "field.MATH2202"}
    pinned = audit(request).posted
    assert pinned.validated
    assert not next(r for r in pinned.progress if r.rule.id == "carry.applied").applied


def test_non_greedy_and_pinned_assignment():
    rows = [
        Attempt(id=k, course=code, term="Spring 2027", grade="A", credits=3)
        for k, code in [("x", "MATH 1113"), ("y", "MATH 1111")]
    ]
    request = AuditRequest(attempts=rows)
    view = audit(request).posted
    assert view.applied == 6
    chosen = {a.attempt_id: a.rule_id for r in view.progress for a in r.evidence}
    assert chosen == {"x": "core.applied", "y": "core.math"}
    request.allocation_pins = {"x": "core.math"}
    assert (
        next(p for p in audit(request).posted.progress if p.rule.id == "core.math")
        .evidence[0]
        .attempt_id
        == "x"
    )
    request.allocation_pins = {"x": "core.us"}
    result = audit(request).posted
    assert result.status == "infeasible" and not result.validated


def test_substitution_can_split_only_documented_amounts():
    request = example()
    rows = [a for a in request.attempts if a.id not in {"a3", "a4"}]
    request.attempts = rows + [
        Attempt(id="old", course="CS 1301", credits=4, grade="B", term="Fall 2026")
    ]
    permission = Approval(
        kind="degree",
        courses=["CS 1301"],
        substitutes_for=["CSE 1321", "CSE 1321L"],
        status="documented",
        evidence="Synthetic approval",
    )
    for status, credits, expected in [
        ("hypothetical", 4, False),
        ("documented", 3, False),
        ("documented", 4, True),
    ]:
        request.approvals = [permission.model_copy(update={"status": status, "credits": credits})]
        assert audit(request).posted.complete == expected


def test_unknown_articulation_is_review_and_no_credit():
    request = example()
    row = next(a for a in request.attempts if a.course == "CS 4850")
    row.origin = "transfer"
    result = audit(request)
    assert result.posted.earned == 117
    assert next(p for p in result.posted.progress if p.rule.id == "major.CS4850").state == "review"
    row.accepted = True
    assert audit(request).posted.complete


def test_duplicate_or_crossed_physics_is_not_both_earned():
    request = AuditRequest(
        attempts=[
            Attempt(
                id=str(i),
                course=code,
                credits=1 if code.endswith("L") else 3,
                term="Fall 2026",
                grade="A",
            )
            for i, code in enumerate(
                ["PHYS 1111", "PHYS 1111L", "PHYS 2211", "PHYS 2211L", "PHYS 2211"]
            )
        ]
    )
    result = audit(request).posted
    assert result.earned == 4 and result.applied <= 4


def test_tampered_totals_are_rejected_and_private_data_is_not_echoed():
    request = example()
    payload = audit(request).posted.model_dump(mode="json")
    payload["resident"] = 1000
    assert check_audit(request, payload)
    client = TestClient(app)
    response = client.post("/audit", json={"attempts": [{"course": "sensitive"}]})
    assert response.status_code == 422 and "sensitive" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/catalogs/2026-2027").json()["program"] == "Computer Science, B.S."
    assert client.post("/audit", json=request.model_dump()).json()["posted"]["complete"]
