import pytest
from pydantic import ValidationError

from packages.planner.gpa import GpaRequest, GpaResult, compute_gpa
from packages.planner.records import Attempt


def attempt(id, grade, term="Fall 2025", course="CS 3305", credits=3, **kwargs):
    return Attempt(id=id, course=course, grade=grade, term=term, credits=credits, **kwargs)


def test_repeat_arithmetic_and_json_round_trip():
    rows = [
        attempt("new", "A", "Spring 2026"),
        attempt("old", "C"),
        attempt("other", "B", course="CS 3503"),
    ]
    result = compute_gpa(GpaRequest(attempts=rows))
    assert GpaResult.model_validate_json(result.model_dump_json()) == result
    g = result.posted
    assert g.institutional.model_dump() == {
        "quality_points": 21,
        "hours": 6,
        "gpa": 3.5,
        "display": "3.50",
    }
    assert g.cumulative.model_dump() == {
        "quality_points": 27,
        "hours": 9,
        "gpa": 3,
        "display": "3.00",
    }
    assert g.terms["Fall 2025"].display == "3.00"
    assert g.earned_hours == g.qualifying_hours == 6
    assert [line.earned_hours for line in g.ledger] == [3, 0, 3]
    assert "new" in g.ledger[1].reason
    assert result.projected is result.all_a is None


def test_exact_ratio_truncation_and_zero_denominator():
    rows = [attempt("one", "B", credits=2), attempt("two", "C", course="CS 3503", credits=1)]
    g = compute_gpa(GpaRequest(attempts=rows)).posted
    assert g.institutional.quality_points == 8
    assert g.institutional.gpa == 2.66
    assert g.cumulative.display == "2.66"
    empty = compute_gpa(GpaRequest()).posted
    assert empty.institutional.gpa is empty.cumulative.display is None


@pytest.mark.parametrize(
    "grade", ["W", "WM", "W#", "V", "I", "IP", "NR", "U", "K", "S", "T", "EX", "P"]
)
def test_no_gpa_hours(grade):
    g = compute_gpa(GpaRequest(attempts=[attempt("x", grade)])).posted
    assert g.institutional.hours == g.cumulative.hours == 0
    assert g.earned_hours == (3 if grade in {"K", "S", "T", "EX", "P"} else 0)
    assert g.qualifying_hours == (3 if grade in {"S", "P"} else 0)


def test_latest_tie_and_lower_repeat_review():
    rows = [attempt("1", "B"), attempt("2", "B", "Spring 2026")]
    tied = compute_gpa(GpaRequest(attempts=rows)).posted
    assert tied.terms["Fall 2025"].hours == 0
    assert tied.terms["Spring 2026"].hours == 3
    assert tied.cumulative.hours == 6
    assert not tied.ambiguities
    lower = compute_gpa(GpaRequest(attempts=rows + [attempt("3", "F", "Fall 2026")])).posted
    assert lower.ambiguities and lower.institutional.display == "3.00"
    assert lower.cumulative.display == "2.00"


def test_external_repeat_waits_for_ksu_enrollment_and_never_adds_points():
    rows = [
        attempt("here", "D"),
        attempt("away", "B", "Spring 2026", origin="transfer", accepted=True),
        attempt("exam", "K", "Summer 2026", course="HIST 2111"),
        attempt("back", None, "Fall 2026", course="CS 3503", status="in_progress"),
    ]
    before = compute_gpa(GpaRequest(attempts=rows, as_of="Summer 2026")).posted
    assert before.institutional.hours == 3 and before.ambiguities
    assert before.qualifying_hours == 3
    after = compute_gpa(GpaRequest(attempts=rows, as_of="Fall 2026")).posted
    assert after.institutional.hours == after.qualifying_hours == 0
    assert after.cumulative.quality_points == 3
    assert after.terms["Fall 2025"].gpa is None
    assert "away" in after.ledger[0].reason
    rows[3] = rows[3].model_copy(update={"status": "planned"})
    assert compute_gpa(GpaRequest(attempts=rows)).posted.institutional.hours == 3


def test_unconfirmed_transfer_does_not_replace_and_distinct_topics_count():
    rows = [
        attempt("local", "C"),
        attempt("away", "A", "Spring 2026", origin="transfer"),
        *[
            attempt(
                topic,
                "B",
                "Fall 2024",
                "AMST 4490",
                topic=topic,
                repeatable=True,
                evidence="Approved different topics",
            )
            for topic in ("Logic", "Theory")
        ],
    ]
    g = compute_gpa(GpaRequest(attempts=rows)).posted
    assert g.ambiguities and g.earned_hours == g.institutional.hours == 9
    assert g.cumulative.quality_points == 24


def test_projection_recalculates_repeat_and_target_from_exact_points():
    rows = [attempt("first", "C"), attempt("other", "B", course="CS 3503")]
    future = [attempt("again", "B", "Fall 2026", status="planned")]
    result = compute_gpa(
        GpaRequest(attempts=rows, projected=future, target=3.5, as_of="Spring 2026")
    )
    assert result.posted.institutional.display == "2.50"
    assert result.projected.institutional.display == "3.00"
    assert result.all_a.institutional.display == "3.50"
    assert result.all_a.cumulative.display == "3.00"
    assert result.needed_average == 4
    assert result.needed_cumulative_average == 5.5
    assert future[0].status == "planned" and future[0].grade == "B"


def test_only_selected_courses_and_ineligible_grades():
    rows = [attempt("past", "B", credits=2), attempt("other", "C", course="CS 3503", credits=1)]
    future = [
        attempt("next", "D", "Fall 2026", "CS 3502", 2),
        attempt("unknown", None, "Fall 2026", "CS 3410", 1, status="planned"),
        attempt("su", "S", "Fall 2026", "CS 4491"),
    ]
    result = compute_gpa(GpaRequest(attempts=rows, projected=future, target=3.0))
    assert result.recheck_attempt_ids == ["next"]
    assert result.projected.institutional.hours == 5
    assert result.all_a.institutional.hours == 6
    assert result.needed_average == 10 / 3
    assert result.notes


def test_invalid_scenarios():
    row = attempt("first", "B")
    with pytest.raises(ValidationError):
        GpaRequest(attempts=[row], projected=[row])
    with pytest.raises(ValidationError):
        GpaRequest(target=4.1)


def test_pending_repeat_preserves_posted_grade_and_marks_uncertainty():
    rows = [attempt("first", "C"), attempt("pending", "A", "Spring 2026", status="in_progress")]
    g = compute_gpa(GpaRequest(attempts=rows)).posted
    assert g.ambiguities
    assert g.institutional.display == "2.00" and g.cumulative.hours == 3
    assert not g.ledger[1].institutional and not g.ledger[1].earned_hours


def test_external_projection_activates_at_projected_return():
    rows = [
        attempt("local", "F"),
        attempt("away", "A", "Summer 2026", origin="transfer", accepted=True),
    ]
    returning = attempt("new", "B", "Spring 2027", "CS 3503", status="planned")
    result = compute_gpa(GpaRequest(attempts=rows, projected=[returning], target=4))
    assert result.posted.institutional.gpa == 0
    assert result.projected.institutional.gpa == 3
    assert result.projected.cumulative.gpa == 1.5
    assert result.needed_average == 4
    assert result.needed_cumulative_average == 8


def test_external_repeat_cannot_remove_a_later_ksu_grade():
    rows = [
        attempt("old", "C"),
        attempt("away", "A", "Spring 2026", origin="transfer", accepted=True),
        attempt("later", "D", "Fall 2026"),
    ]
    result = compute_gpa(GpaRequest(attempts=rows)).posted
    assert result.institutional.display == "1.00"
    assert result.cumulative.display == "1.50"
    assert result.earned_hours == 3


def test_mutually_exclusive_physics_earns_credit_only_once_without_adjusting_gpa():
    rows = [
        attempt("first", "B", course="PHYS 1111"),
        attempt("lab", "A", course="PHYS 1111L", credits=1),
        attempt("other", "A", course="PHYS 2211"),
        attempt("otherlab", "B", course="PHYS 2211L", credits=1),
    ]
    result = compute_gpa(GpaRequest(attempts=rows)).posted
    assert result.earned_hours == result.qualifying_hours == 4
    assert [line.earned_hours for line in result.ledger] == [0, 0, 3, 1]
    assert result.cumulative.hours == result.institutional.hours == 8
    assert result.ambiguities
