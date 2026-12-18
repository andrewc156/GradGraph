"""Conserve the originating attempts, even if forged rows still add up."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.audit_types import AuditRequest
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def course(code, hours=3, grade="B", **updates):
    return Attempt(
        id=code.replace(" ", ""),
        course=code,
        term="Fall 2026",
        credits=hours,
        grade=grade,
        **updates,
    )


def substitute(courses, targets=None):
    return Approval(
        kind="degree",
        courses=courses,
        substitutes_for=targets or ["CS 3305"],
        status="documented",
        evidence="Synthetic degree decision",
    )


def slot(result, rule="major.CS3305"):
    return next(p for p in result.progress if p.rule.id == rule)


def test_simultaneous_approval_cannot_leak_an_unused_component_to_free_electives():
    request = AuditRequest(
        attempts=[course("EXAM 3305"), course("EXAM 3305L", 1)],
        approvals=[substitute(["EXAM 3305", "EXAM 3305L"])],
        allocation_pins={"EXAM3305": "major.CS3305"},
    )
    view = allocate(request)
    assert view.validated and view.earned == 4 and view.applied == 3
    assert not slot(view, "free").evidence
    assert view.unused[0].attempt_id == "EXAM3305L"
    assert "substitution" in view.unused[0].reason
    request.attempts[1].grade = "D"
    assert allocate(request).status == "infeasible"


def test_approval_component_order_cannot_change_which_courses_must_be_present():
    original = passing_record("2026-2027")
    original.attempts = [a for a in original.attempts if a.course != "CS 3305"]
    original.attempts.append(course("EXAM 3305"))
    original.approvals = [substitute(["EXAM 3305", "MATH 1111"])]
    req = PlanRequest(
        record=original,
        settings={"start": "Fall 2030", "terms": 2, "excluded": ["CS 3305"]},
    )
    assert "MATH 1111" not in {a.course for a in original.attempts}
    result = solve_plan(req, repairs=False)
    assert result.validated and result.status == "optimal", result.conflicts
    assert [a.attempt.course for a in result.assignments] == ["MATH 1111"]
    assert result.assignments[0].requirements == ["major.CS3305"]


def test_independent_replay_rejects_two_partial_replacements_for_one_target():
    request = AuditRequest(
        attempts=[course("EXAM 3305"), course("TEST 3305")],
        approvals=[substitute(["EXAM 3305"]), substitute(["TEST 3305"])],
    )
    view = allocate(request)
    major = slot(view)
    free = slot(view, "free")
    assert view.validated and view.applied == 6
    a, b = major.evidence[0], free.evidence[0]
    major.evidence = [
        a.model_copy(update={"hours": 2}),
        a.model_copy(update={"attempt_id": b.attempt_id, "course": b.course, "hours": 1}),
    ]
    free.evidence = []
    free.applied, free.missing = 0, 5
    view.applied, view.remaining = 3, 117
    payload = view.model_dump(mode="json")
    payload["unused"] = [
        {"attempt_id": a.attempt_id, "hours": 1, "reason": "Unused"},
        {"attempt_id": b.attempt_id, "hours": 2, "reason": "Unused"},
    ]
    assert check_audit(request, payload)


def test_replay_rejects_a_free_elective_made_of_unnecessary_fractions():
    request = AuditRequest(attempts=[course(f"XXXX {n}") for n in (1300, 1400, 1500)])
    view = allocate(request)
    assert view.validated and view.applied == 5
    free = slot(view, "free")
    assert len(free.evidence) == 2
    extra = view.unused
    untouched = next(a for a in extra if a.hours == 3)
    row = next(a for a in request.attempts if a.id == untouched.attempt_id)
    first = next(a for a in free.evidence if a.hours == 3)
    first.hours = 2
    free.evidence.append(
        first.model_copy(
            update={
                "hours": 1,
                "course": row.course,
                "applied_as": row.course,
                "attempt_id": row.id,
            }
        )
    )
    untouched.hours = 2
    view.unused.append(untouched.model_copy(update={"attempt_id": first.attempt_id, "hours": 1}))
    assert check_audit(request, view.model_dump(mode="json"))


@pytest.mark.parametrize("reverse", [False, True])
def test_replay_binds_an_approval_to_every_actual_attempt(reverse):
    codes = ["EXAM 1100", "EXAM 1200", "EXAM 1300"]
    request = AuditRequest(
        attempts=[course(c, 1) for c in codes],
        approvals=[substitute(codes)],
        allocation_pins={"EXAM1100": "major.CS3305"},
    )
    if reverse:
        request.attempts.reverse()
    view = allocate(request)
    assert view.validated and view.applied == 3
    assert not check_audit(request, view.model_dump(mode="json"))
    evidence = slot(view).evidence
    assert len(evidence) == 3
    assert evidence[0].substitution.attempt_ids == [c.replace(" ", "") for c in codes]
    evidence[0].substitution.attempt_ids.pop()
    assert check_audit(request, view.model_dump(mode="json"))
