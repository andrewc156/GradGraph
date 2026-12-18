"""Section 2.8 distinguishes enrollment together from completing a prior course."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def attempt(code, grade, term="Fall 2026"):
    return Attempt(
        id=code.replace(" ", ""),
        course=code,
        credits=1 if code.endswith("L") else 3,
        term=term,
        grade=grade,
        status="completed" if grade is not None else "in_progress",
    )


@pytest.mark.parametrize("grade", ["D", "F", "IP", "I", "NR", None])
@pytest.mark.parametrize("target,code", [("CSE 1321", "CSE 1321L"), ("PHYS 2211L", "PHYS 2211")])
def test_same_term_enrollment_can_be_real_even_if_the_final_grade_will_not_qualify(
    grade, target, code
):
    row = attempt(code, grade)
    now = enrollment_check(target, row.term, [row], [])
    assert now.qualified
    assert now.matches[0].grade == grade
    assert "enroll" in now.condition.lower()
    assert any("2.8" in src.locator for src in now.supplemental)
    later = enrollment_check(target, "Spring 2027", [row], [])
    assert not later.qualified


@pytest.mark.parametrize("grade", ["W", "W#", "WM", "WF", "NA", "V", "T", "EX", "K"])
def test_withdrawal_audit_and_unenrolled_credit_are_not_same_term_enrollment(grade):
    row = attempt("CSE 1321L", grade)
    assert not enrollment_check("CSE 1321", row.term, [row], []).qualified


def test_transferred_work_is_prior_credit_and_not_a_same_term_ksu_registration():
    row = attempt("CSE 1321L", "B")
    row.origin, row.accepted = "transfer", True
    assert not enrollment_check("CSE 1321", row.term, [row], []).qualified
    assert enrollment_check("CSE 1321", "Spring 2027", [row], []).qualified


@pytest.mark.parametrize("failed", ["CSE 1321", "CSE 1321L", "CSE 1322", "CSE 1322L", "CS 3502"])
@pytest.mark.parametrize("grade", ["D", "F"])
def test_retake_preserves_the_passed_half_of_a_concurrent_enrollment(failed, grade):
    record = passing_record(CURRENT)
    lecture = failed.removesuffix("L")
    pair = {lecture, "CS 4504" if failed == "CS 3502" else lecture + "L"}
    (other,) = pair - {failed}
    for row in record.attempts:
        if row.course in pair:
            row.term = "Fall 2030"
            row.status = "in_progress"
            row.grade = grade if row.course == failed else "B"
    request = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3})
    result = solve_plan(request, repairs=False)
    assert result.status == "optimal" and result.validated, (result.status, result.diagnostic)
    assert result.finish == "Spring 2031"
    assert [p.attempt.course for p in result.assignments if p.attempt.term == result.finish] == [
        failed
    ]
    companion = next(p for p in result.assignments if p.attempt.course == other)
    match = next(m for m in companion.enrollment.matches if m.course == failed)
    assert match.term == "Fall 2030" and match.grade == grade
    assert not check_plan(request, result.model_dump(mode="json"))
    match.grade = "A"
    assert check_plan(request, result.model_dump(mode="json"))
    request.settings.terms = 1
    assert not solve_plan(request, repairs=False).validated


def test_strict_predecessor_and_degree_credit_still_require_a_passing_attempt():
    rows = [attempt("SWE 3313", "C"), attempt("CS 3502", "F")]
    assert not enrollment_check("CS 4850", "Fall 2026", rows, []).qualified
    assert not enrollment_check("CS 4850", "Spring 2027", rows, []).qualified
    record = passing_record(CURRENT)
    next(r for r in record.attempts if r.course == "CS 3502").grade = "F"
    assert not allocate(record).complete
