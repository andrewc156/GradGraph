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
    original.approvals = [substitute(["EXAM 3305", "POLS 2401"])]
    req = PlanRequest(
        record=original,
        settings={"start": "Fall 2030", "terms": 2, "excluded": ["CS 3305"]},
    )
    assert "POLS 2401" not in {a.course for a in original.attempts}
    result = solve_plan(req, repairs=False)
    assert result.validated and result.status == "optimal", result.conflicts
    assert [a.attempt.course for a in result.assignments] == ["POLS 2401"]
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
    codes = ["EXAM 2100", "EXAM 2200", "EXAM 2300"]
    request = AuditRequest(
        attempts=[course(c, 1) for c in codes],
        approvals=[substitute(codes)],
        allocation_pins={"EXAM2100": "major.CS3305"},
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


@pytest.mark.parametrize("case", ["waiver", "split", "extra", "deficit"])
def test_search_accounts_for_every_hour_and_falls_back_when_exact_fit_is_impossible(case):
    record = passing_record("2026-2027")
    if case in ("waiver", "deficit"):
        next(a for a in record.attempts if a.course == "CS 4850").course = "TEST 4102"
    if case == "waiver":
        record.approvals = [
            Approval(kind="waiver", rule="major.CS4850", status="documented", evidence="Synthetic")
        ]
    if case == "split":
        targets = ["CS 4850", "CS 4504"]
        record.attempts = [a for a in record.attempts if a.course not in targets]
        record.attempts.append(course("MOCK 4001", 6))
        record.approvals = [substitute(["MOCK 4001"], targets)]
    if case == "extra":
        record.attempts.append(course("MOCK 1000"))
    req = PlanRequest(record=record, settings={"terms": 1, "start": "Fall 2030"})
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated and plan.audit.applied == 120
    assert plan.audit.earned == (123 if case in ("deficit", "extra") else 120)
    assert sum(plan.loads.values()) == (3 if case == "deficit" else 0)
