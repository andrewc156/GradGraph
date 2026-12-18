"""The Registrar applies a completed C or better before duplicate exam credit."""

from itertools import permutations

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.gpa import posted_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def exam(key="exam", credit=3, term="Fall 2026", approved="A", course="MATH 1113"):
    return Attempt(
        id=key,
        course=course,
        term=term,
        grade="K",
        credits=credit,
        origin="exam",
        accepted=True,
        approved=approved,
        evidence="Synthetic exam evaluation" if approved else "",
    )


@pytest.mark.parametrize("course_grade", ["A", "B", "C"])
@pytest.mark.parametrize("exam_term", ["Fall 2025", "Fall 2026", "Fall 2027"])
@pytest.mark.parametrize("origin", ["KSU", "transfer"])
def test_a_completed_course_with_at_least_c_wins_before_any_exam_override(
    course_grade, exam_term, origin
):
    completed = Attempt(
        id="taken",
        course="MATH 1113",
        grade=course_grade,
        credits=3,
        term="Fall 2026",
        origin=origin,
        accepted=True,
    )
    for order in permutations([completed, exam(term=exam_term)]):
        gpa = posted_gpa(list(order))
        assert gpa.earned_hours == 3
        assert {l.attempt_id for l in gpa.ledger if l.earned_hours} == {"taken"}
        assert sum(l.instruction_hours for l in gpa.ledger) == (3 if origin == "KSU" else 0)
        assert gpa.cumulative.hours == gpa.institutional.hours == (3 if origin == "KSU" else 0)
        assert any(
            "course" in l.reason and "exam" in l.reason
            for l in gpa.ledger
            if l.attempt_id == "exam"
        )


@pytest.mark.parametrize("approved", [True, False, "A"])
def test_duplicate_exam_awards_keep_the_larger_amount_once(approved):
    high = exam("high", 3, "Fall 2025", approved=approved)
    low = exam("low", 2, "Fall 2026")
    for order in permutations([high, low]):
        value = posted_gpa(list(order))
        assert value.earned_hours == 3
        assert {line.attempt_id for line in value.ledger if line.earned_hours} == {"high"}
        assert value.cumulative.hours == value.institutional.hours == value.qualifying_hours == 0
        assert any("largest" in l.reason for l in value.ledger if l.attempt_id == "low")


def test_an_exam_cannot_replace_a_completed_c_to_clear_the_programming_b_rule():
    record = passing_record("2025-2026")
    component = next(a for a in record.attempts if a.course == "CSE 1321")
    component.grade = "C"
    record.attempts.append(exam(course=component.course))
    result = audit(record)
    assert result.posted.earned == 120 and result.posted.resident == 120
    assert result.posted.validated and not result.posted.complete
    assert any(p.rule.courses == ["CSE 1321"] and p.state != "met" for p in result.posted.progress)


def test_same_term_exam_tie_does_not_report_the_smaller_award():
    value = posted_gpa([exam("big", 3), exam("small", 2)])
    assert value.earned_hours == 3 and not any("smaller" in note for note in value.ambiguities)


@pytest.mark.parametrize("grade", ["V", "WF", "F"])
def test_a_prior_failure_or_audit_requires_review_before_relying_on_an_exam(grade):
    course = Attempt(id="old", course="MATH 1113", term="Summer 2026", grade=grade, credits=3)
    result = posted_gpa([course, exam()])
    assert any("6.7.2" in note and "exam" in note for note in result.ambiguities)
    assert result.earned_hours == 3
    assert result.cumulative.hours == (0 if grade == "V" else 3)


def test_ksu_k_credit_and_exam_awards_have_the_same_precedence_over_course_credit():
    posted = Attempt(id="taken", course="MATH 1113", grade="C", term="Fall 2026", credits=3)
    k = exam().model_copy(update={"origin": "KSU"})
    result = posted_gpa([posted, k])
    assert result.ledger[0].instruction_hours == 3 and not result.ledger[1].earned_hours


def test_residence_plan_can_use_a_c_even_when_exam_approval_reached_a_higher_grade():
    record = passing_record("2026-2027")
    local = 0
    for course in record.attempts:
        if course.level >= 3000:
            if local < 6 and course.credits == 3 and course.course != "CS 4850":
                local += 1
                continue
            course.origin = "exam"
            course.accepted = True
            course.grade = "K"
            course.approved = "A"
            course.evidence = "Synthetic exam credit"
    assert local == 6
    before = audit(record)
    assert before.posted.complete
    assert next(c for c in before.checks if c.id == "major_residence").detail.startswith("18 ")
    req = PlanRequest(
        record=record,
        settings={
            "start": "Fall 2030",
            "terms": 1,
            "cap": 3,
            "grade": "C",
            "requested": ["CS 4850"],
        },
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated, (plan.status, plan.diagnostic)
    assert not check_plan(req, plan.model_dump(mode="json"))
    assert plan.audit.earned == 120
    assert [a.attempt.course for a in plan.assignments] == ["CS 4850"]
    assert next(c for c in plan.checks if c.id == "major_residence").detail.startswith("21 ")
