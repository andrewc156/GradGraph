"""A yearly catalog window and a registration interruption use different clocks."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.graduation import REGISTRATION, graduation_checks
from packages.planner.history import Timeline, eligibility
from packages.planner.records import Attempt, Record
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def credit(code, term, **values):
    return Attempt(
        id=code.replace(" ", ""), course=code, term=term, credits=3, **{"grade": "A", **values}
    )


def returns(*rows, cutoff="Fall 2031"):
    return [
        c
        for c in graduation_checks(Record(attempts=list(rows)), {}, cutoff)
        if c.id == "registration_gap"
    ]


def test_check_for_readmission_when_academic_years_are_continuous_but_enrollment_was_interrupted():
    spring = credit("ENGL 1101", "Spring 2025")
    summer = credit("ENGL 1102", "Summer 2026")
    timeline = Timeline(complete=True, attended=[spring.term, summer.term])
    labels = {e.year: e.label for e in eligibility("2024-2025", timeline, summer.term)}
    assert labels["2024-2025"] == "Current record"
    assert labels["2025-2026"] == "Potentially eligible"
    (flag,) = returns(spring, summer)
    assert flag.state == "review" and flag.source == REGISTRATION
    assert all(word in flag.detail for word in ("Spring 2025", "Summer 2026", "3", "§2.2", "§5.4"))
    assert not returns(spring, summer, cutoff="Spring 2026")


@pytest.mark.parametrize(
    "gap",
    [
        {"origin": "exam", "accepted": True},
        {"origin": "transfer", "accepted": True},
        {"grade": "K"},
        {"grade": "T"},
        {"grade": "EX"},
        {"grade": "NA"},
    ],
)
def test_nonattendance_cannot_bridge_three_empty_terms(gap):
    left = credit("ENGL 1101", "Fall 2024")
    right = credit("ENGL 1102", "Spring 2026")
    middle = credit("POLS 1101", "Summer 2025", **gap)
    assert len(returns(left, middle, right)) == 1
    assert not returns(left, credit("POLS 1101", "Summer 2025"), right)


def test_two_skipped_terms_under_the_maximum_gap_do_not_trigger_readmission():
    assert not returns(credit("ENGL 1101", "Fall 2024"), credit("ENGL 1102", "Fall 2025"))


def test_planning_across_a_long_gap_keeps_a_conditional_schedule_and_asks_for_review():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "CS 4850"]
    req = PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 6, "pins": {"CS 4850": "Fall 2031"}}
    )
    result = solve_plan(req, repairs=False)
    assert result.validated and result.finish == "Fall 2031"
    flag = next(c for c in result.checks if c.id == "registration_gap")
    assert "Fall 2031" in flag.detail and "readmission" in flag.detail.lower()
    assert flag.detail in result.assumptions
