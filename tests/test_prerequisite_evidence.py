"""Verify the specific course attempt, term and rule used by each successful predicate."""

import json
from pathlib import Path

import pytest

from fixtures.transcripts import passing_record
from packages.planner.enrollment import enrollment_check
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def row(code, grade="B", term="Spring 2026", id=None, **kwargs):
    return Attempt(
        id=id or code.replace(" ", ""),
        course=code,
        credits=kwargs.pop("credits", 1 if code.endswith("L") else 3),
        grade=grade,
        term=term,
        **kwargs,
    )


def decision(kind, course, **kwargs):
    return Approval(
        kind=kind, courses=[course], status="documented", evidence="Private decision text", **kwargs
    )


@pytest.mark.parametrize("reverse", [True, False])
def test_a_failed_attempt_cannot_appear_as_the_qualifying_prerequisite(reverse):
    attempts = [
        row("CS 3305", grade="F", id="failed"),
        row("CS 3305", grade="A", term="Fall 2026", id="passed"),
        row("CS 3503"),
        row("CS 3502", term="Spring 2027"),
    ]
    result = enrollment_check("CS 4504", "Spring 2027", attempts[::-1] if reverse else attempts, [])
    assert result.qualified
    assert [(m.attempt_id, m.required, m.timing, m.minimum_grade) for m in result.matches] == [
        ("passed", "CS 3305", "prior", "C"),
        ("CS3503", "CS 3503", "prior", "C"),
        ("CS3502", "CS 3502", "prior_or_same", "C"),
    ]
    assert not result.clearances
    assert "failed" not in result.model_dump_json()


def test_a_substitute_retains_the_original_grade_timing_and_decision_number():
    rows = [row("CS 3901"), row("CS 3902"), row("CS 3503")]
    approval = decision(
        "prerequisite", "CS 3901", substitutes_for=["CS 3305"], rule="CS 3502", credits=6
    )
    approval.courses.append("CS 3902")
    res = enrollment_check(
        "CS 3502", "Spring 2027", rows, [decision("repeat", "CS 3502"), approval]
    )
    assert res.qualified
    assert [
        (m.attempt_id, m.course, m.approval) for m in res.matches if m.required == "CS 3305"
    ] == [("CS3901", "CS 3901", 2), ("CS3902", "CS 3902", 2)]
    assert all(m.timing == "prior" and m.minimum_grade == "C" for m in res.matches)
    assert "Private decision text" not in res.model_dump_json()


def test_alternative_branch_records_only_the_qualifying_minimum():
    rows = [row("CPE 3000", term="Fall 2026", credits=4), row("CSE 1322"), row("MATH 2345")]
    res = enrollment_check("CS 3305", "Spring 2027", rows, [])
    assert res.qualified
    assert {(m.course, m.minimum_grade) for m in res.matches} == {
        ("CPE 3000", "B"),
        ("MATH 2345", "C"),
    }


def test_earlier_qualifying_credit_wins_over_a_later_repeat_in_the_evidence():
    rows = [
        row("CS 3305", id="original"),
        row("CS 3503"),
        row("CS 3305", "A", "Fall 2026", id="repeat"),
    ]
    for attempts in (rows, rows[::-1]):
        res = enrollment_check("CS 3502", "Spring 2027", attempts, [])
        assert res.qualified
        assert [m.attempt_id for m in res.matches if m.course == "CS 3305"] == ["original"]


def test_permission_and_pairing_trace_only_the_decisions_actually_used():
    approvals = [decision("permission", "CSE 1321"), decision("pairing", "CSE 1321")]
    result = enrollment_check("CSE 1321", "Spring 2027", [], approvals)
    assert result.qualified and result.clearances == [2] and not result.matches
    assert "Private" not in result.model_dump_json()
    direct = enrollment_check("CSE 1321", "Spring 2027", [row("CSE 1321L")], approvals)
    assert direct.qualified and direct.used == ["CSE 1321L"] and not direct.clearances
    approved = enrollment_check(
        "MATH 1190", "Spring 2027", [], [decision("permission", "MATH 1190")]
    )
    assert approved.qualified and approved.clearances == [1]
    assert ". or " not in approved.condition and ".." not in approved.condition


def test_requesting_a_repeat_does_not_claim_it_unlocked_a_course_already_available():
    record = passing_record("2026-2027")
    record.attempts = [r for r in record.attempts if r.course != "CS 3502"]
    req = PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 2, "requested": ["CS 3305"]}
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.finish == "Fall 2030"
    repeat, course = plan.assignments
    assert course.enrollment.matches[0].attempt_id == "CS3305"
    assert "Used for" not in repeat.reason and "Requested" in repeat.reason


def test_mutating_an_attempt_reference_in_a_valid_plan_fails_replay():
    req = PlanRequest.model_validate(json.loads(Path("fixtures/degree.json").read_text()))
    req.record.attempts.insert(0, row("CSE 1322", "F", "Fall 2022", id="failed"))
    plan = solve_plan(req, repairs=False)
    assert plan.validated
    item = next(p for p in plan.assignments if p.attempt.course == "CS 3305")
    route = next(m for m in item.enrollment.matches if m.course == "CSE 1322")
    assert route.attempt_id == "b3"
    route.attempt_id = "failed"
    assert "Missing or incorrect registration evidence" in check_plan(
        req, plan.model_dump(mode="json")
    )
