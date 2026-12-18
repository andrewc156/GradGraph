"""An approved prerequisite may need several codes and a minimum distinct credit value."""

from itertools import permutations

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TERM = "Fall 2030"
TARGET = "AI 4732"


def approved(kind, codes, **kwargs):
    return Approval(
        kind=kind,
        courses=list(codes),
        status="documented",
        evidence="Synthetic department decision",
        **kwargs,
    )


def request(courses, minimum, duplicate=(), terms=1):
    record = passing_record(CURRENT)
    for index, (code, term, hours) in enumerate(courses):
        if term:
            record.attempts.append(
                Attempt(id=f"row-{index}", course=code, credits=hours, term=term, grade="A")
            )
    record.approvals = [
        approved(
            "prerequisite",
            [c for c, _, _ in courses],
            rule=TARGET,
            substitutes_for=["AI 3642"],
            credits=minimum,
        )
    ]
    if duplicate:
        record.approvals.append(approved("duplicate", duplicate))
    return PlanRequest(
        record=record,
        settings={"requested": [TARGET], "start": TERM, "terms": terms, "excluded": ["AI 3642"]},
    )


def check(req, expected):
    proof = enrollment_check(TARGET, TERM, req.record.attempts, req.record.approvals)
    assert proof.qualified is expected
    result = solve_plan(req, repairs=False)
    if expected:
        assert result.validated and [p.attempt.course for p in result.assignments] == [TARGET]
        assert not check_plan(req, result.model_dump(mode="json"))
    else:
        assert not result.validated and result.status in {"infeasible", "incomplete"}
        assert any("distinct credit" in n for n in proof.notes)


@pytest.mark.parametrize(
    "courses", list(permutations([("CS 4267", "Fall 2025", 3), ("AI 4267", "Fall 2029", 3)]))
)
@pytest.mark.parametrize("retained", ["CS 4267", "AI 4267"])
def test_authorized_duplicate_pair_cannot_supply_six_prerequisite_hours(courses, retained):
    duplicate = (retained, "CS 4267" if retained.startswith("AI") else "AI 4267")
    check(request(courses, 6), True)
    check(request(courses, 3, duplicate), True)
    check(request(courses, 4, duplicate), False)
    check(request(courses, 6, duplicate), False)


@pytest.mark.parametrize("kept,other,hours", [("CS 4400", "CS 4267", 1), ("CS 4267", "CS 4400", 3)])
def test_the_explicit_credit_decision_controls_which_amount_survives(kept, other, hours):
    courses = [("CS 4400", "Fall 2024", 1), ("CS 4267", "Fall 2025", 3)]
    check(request(courses, hours, (kept, other)), True)
    check(request(courses, hours + 1, (kept, other)), False)


@pytest.mark.parametrize("codes", list(permutations(["IET 3407", "ISYE 3407", "ENGR 3407"])))
def test_overlapping_exclusions_can_keep_both_compatible_predecessors(codes):
    courses = [(c, "Fall 2026" if c == "ENGR 3407" else "Fall 2022", 3) for c in codes]
    check(request(courses, 6), True)
    check(request(courses, 7), False)


@pytest.mark.parametrize("minimum", [3, 4, 5, 6, 7])
def test_variable_course_uses_the_smallest_sufficient_value_and_all_named_sources(minimum):
    req = request([("CS 3503", None, 3), ("CS 4400", None, 0)], minimum, terms=2)
    req.record.approvals.append(approved("permission", ["CS 4400"]))
    result = solve_plan(req, repairs=False)
    if minimum > 6:
        assert not result.validated and result.status in {"infeasible", "incomplete"}
        return
    assert result.validated and result.status == "optimal"
    assert [(p.attempt.course, p.attempt.credits) for p in result.assignments] == [
        ("CS 4400", max(1, minimum - 3)),
        (TARGET, 3),
    ]
    assert not check_plan(req, result.model_dump(mode="json"))
    assert {m.course for m in result.assignments[1].enrollment.matches} == {"CS 3503", "CS 4400"}
