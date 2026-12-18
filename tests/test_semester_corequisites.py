"""An explicit semester corequisite is stricter than a previously passed component."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check, rulebook
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def attempt(code, term="Fall 2026", hours=None):
    return Attempt(
        id=code.replace(" ", ""),
        course=code,
        credits=hours or rulebook().courses[code].credits,
        term=term,
        grade="B",
    )


def pairing(code, status="documented"):
    return Approval(kind="pairing", courses=[code], status=status, evidence="Synthetic approval")


@pytest.mark.parametrize("term", ["Spring 2027", "Summer 2027", "Fall 2030"])
def test_semester_timing_appears_separately_from_the_archive(term):
    lecture = rulebook().courses["ECET 2300"]
    assert "ECET 2300L" not in lecture.rule.describe()
    rows = [attempt("MATH 2202"), attempt("ECET 2111")]
    old = enrollment_check(lecture.code, term, rows + [attempt("ECET 2300L")], [])
    assert not old.qualified
    assert old.unmet == ["Enroll in ECET 2300L in the same term"]
    assert any("Owl Express" in note for note in old.notes)
    expected = "Summer 2027" if term == "Fall 2030" else term
    assert rulebook().semester_source(lecture.code, expected) in old.supplemental
    new = enrollment_check(lecture.code, term, rows + [attempt("ECET 2300L", term)], [])
    assert new.qualified
    assert [(m.course, m.timing) for m in new.matches if m.term == term] == [
        ("ECET 2300L", "same_term")
    ]


def test_a_lab_clearance_cannot_replace_the_lecture_prerequisites_or_authorize_another_course():
    rows = [attempt("MATH 2202"), attempt("ECET 2111")]
    for approval in [pairing("ECET 2111"), pairing("ECET 2300", "pending")]:
        assert not enrollment_check("ECET 2300", "Spring 2027", rows, [approval]).qualified
    override = [pairing("ECET 2300")]
    assert not enrollment_check("ECET 2300", "Spring 2027", rows[1:], override).qualified
    result = enrollment_check("ECET 2300", "Spring 2027", rows, override)
    assert result.qualified
    assert result.clearances == [1]


def test_combined_physics_requires_confirmation_separately_from_the_ecet_lab():
    rows = [attempt(code) for code in ("ECET 1101", "ECET 1101L", "MATH 2202")]
    rows.append(attempt("ECET 2111L", "Spring 2027"))
    extra = enrollment_check(
        "ECET 2111", "Spring 2027", rows + [attempt("PHYS 2212K", hours=4)], []
    )
    assert not extra.qualified
    assert any("PHYS 2212K" in note for note in extra.notes)
    split = enrollment_check(
        "ECET 2111", "Spring 2027", rows + [attempt("PHYS 2212"), attempt("PHYS 2212L")], []
    )
    assert split.qualified
    assert not any("2212K" in note for note in split.notes)


def request_for(course, *posted, approvals=()):
    record = passing_record(CURRENT)
    record.attempts.extend(attempt(code, "Fall 2029") for code in posted)
    record.approvals.extend(approvals)
    return PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 2, "requested": [course]}
    )


@pytest.mark.parametrize(
    "course,companion,earlier",
    [
        ("ECET 2300", "ECET 2300L", ["ECET 2111"]),
        ("ECET 2300", "ECET 2300L", ["ECET 2111", "ECET 2300L"]),
        ("PHYS 2211L", "PHYS 2211", ["PHYS 2211"]),
    ],
)
def test_mandatory_companion_is_scheduled_even_after_a_previous_pass(course, companion, earlier):
    req = request_for(course, *earlier)
    result = solve_plan(req, repairs=False)
    assert result.validated, (result.status, result.diagnostic)
    assert {(a.attempt.course, a.attempt.term) for a in result.assignments} == {
        (course, "Fall 2030"),
        (companion, "Fall 2030"),
    }
    assert not check_plan(req, result.model_dump(mode="json"))


def test_documented_pairing_exception_does_not_cause_an_unnecessary_retake():
    req = request_for("ECET 2300", "ECET 2111", "ECET 2300L", approvals=[pairing("ECET 2300")])
    result = solve_plan(req, repairs=False)
    assert result.validated, (result.status, result.diagnostic)
    assert [a.attempt.course for a in result.assignments] == ["ECET 2300"]
    assert result.assignments[0].enrollment.clearances == [1]
    assert not check_plan(req, result.model_dump(mode="json"))
