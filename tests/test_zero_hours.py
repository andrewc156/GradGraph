"""A zero-hour enrollment can establish attendance without contributing credit."""

from itertools import permutations

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT, YEARS
from packages.planner.directory import course_directory
from packages.planner.enrollment import meets_grade, registration_credit
from packages.planner.gpa import GpaRequest, compute_gpa, posted_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def row(course, amount, **changes):
    return Attempt.model_validate(
        {
            "id": "x",
            "course": course,
            "term": "Fall 2026",
            "credits": amount,
            "grade": "A",
            **changes,
        }
    )


@pytest.mark.parametrize("year", (*YEARS[1:9], CURRENT))
def test_all_exact_noncredit_and_optional_zero_entries_retain_attendance_only(year):
    index = course_directory(year)
    for code, entry in index.entries.items():
        if 0 not in entry.hours:
            continue
        item = row(code, 0, term="Fall " + year[:4])
        assert item.shows_enrollment and not item.earned and not item.gpa_bearing
        assert not meets_grade(item, "C") and not registration_credit(item)
        if entry.hours == [0]:
            wrong = row(code, 2, term=item.term)
            assert not wrong.earned and not wrong.gpa_bearing
        else:
            paid = row(code, max(entry.hours), term=item.term)
            assert paid.earned and paid.gpa_bearing


@pytest.mark.parametrize(("code", "hours"), [("ENGR 3398", 12), ("BUSA 3150", 3), ("HON 1000", 1)])
@pytest.mark.parametrize("origin", ["KSU", "transfer"])
def test_a_reported_or_confirmed_amount_cannot_turn_noncredit_work_into_an_award(
    code, hours, origin
):
    claimed = row(
        code,
        hours,
        credit_confirmed=True,
        evidence="Synthetic evaluation",
        origin=origin,
        accepted=True,
    )
    req = AuditRequest(attempts=[claimed])
    result = audit(req)
    view = result.posted
    assert view.earned == view.applied == view.attempted == view.resident == 0
    assert result.credit_sources[claimed.id].hours == [0]
    assert any("zero" in s.lower() for s in view.review)
    assert view.validated and not check_audit(req, view.model_dump(mode="json"))
    ledger = posted_gpa([claimed])
    assert ledger.earned_hours == ledger.qualifying_hours == 0
    assert ledger.institutional.hours == ledger.cumulative.hours == 0
    assert ledger.ledger[0].credits == hours and "zero" in ledger.ledger[0].reason.lower()


@pytest.mark.parametrize("code", ["MATH 1113", "ENGL 1101", "CS 3305", "XTRA 3000"])
def test_ordinary_missing_or_invalid_credit_never_becomes_zero(code):
    with pytest.raises(ValidationError):
        row(code, 0)
    audit_only = row(code, 0, grade="V")
    assert not audit_only.earned and audit_only.shows_enrollment


def test_zero_as_an_election_is_distinct_from_retaking_for_credit():
    credited = row("IS 3397", 3, grade="C")
    ungraded = row("IS 3397", 0, id="other", term="Spring 2027")
    for order in permutations([credited, ungraded]):
        result = posted_gpa(list(order))
        assert result.institutional.display == result.cumulative.display == "2.00"
        assert result.earned_hours == result.qualifying_hours == 3
        assert result.terms["Spring 2027"].display is None
    projection = compute_gpa(
        GpaRequest(
            attempts=[credited, ungraded],
            projected=[row("IS 3397", 3, term="Summer 2027", id="again", grade="B")],
            target=3,
        )
    )
    assert projection.projected.institutional.display == "3.00"
    assert projection.all_a.institutional.display == "4.00"
    assert projection.repeat_range.graded_hours == 3 and projection.repeat_range.minimum_points == 9


def test_zero_credit_enrollment_can_mark_a_return_without_doing_gpa_work():
    old = row("CS 3305", 3, grade="C", term="Fall 2024")
    newer = row("CS 3305", 3, origin="transfer", accepted=True, id="newer", term="Fall 2025")
    returned = row("ENGR 3398", 0, id="returned", grade="V")
    record = posted_gpa([old, newer, returned])
    assert record.institutional.hours == 0 and record.cumulative.display == "2.00"
    assert record.earned_hours == 3 and record.qualifying_hours == 0


def test_zero_option_respects_academic_year_and_missing_editions():
    assert not row("ENGR 3398", 5, term="Summer 2025").earned
    assert not row("ENGR 3398", 5, term="Fall 2030").earned
    with pytest.raises(ValidationError):
        row("ENGR 3398", 0, term="Summer 2019")
    with pytest.raises(ValidationError):
        row("XTRA 3000", 0, grade="I")


def test_zero_hour_commitment_does_not_disappear_or_invalidate_the_model():
    entry = row("ENGR 3398", 0, term="Spring 2027", grade=None, status="in_progress")
    request = PlanRequest(record=AuditRequest(attempts=[entry]))
    result = solve_plan(request, repairs=False)
    assert result.status == "incomplete" and not result.assignments
    assert any("zero" in s.lower() and "ENGR 3398" in s for s in result.conflicts)


def test_losing_two_elective_hours_keeps_graduation_open_and_solver_replaces_them():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "ARCH 1000"]
    record.attempts.append(row("ENGR 3398", 12, credit_confirmed=True, evidence="Synthetic"))
    result = audit(record)
    assert result.posted.earned == result.posted.applied == result.posted.resident == 118
    assert not result.posted.complete
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {"Fall 2030": 2}
    assert check_plan(req, plan.model_dump(mode="json")) == []
