"""Independent enumeration of the grades on all projected KSU attempts, including repeats."""

from fractions import Fraction
from itertools import product

import pytest

from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.records import Attempt


def course(key, code, term, credits, grade=None, **kw):
    return Attempt(
        id=key,
        course=code,
        term=term,
        credits=credits,
        grade=grade,
        status="completed" if grade else "planned",
        **kw,
    )


def test_latest_tie_can_reduce_the_number_of_high_weight_credits():
    result = compute_gpa(
        GpaRequest(
            attempts=[
                course("large", "CS 4400", "Fall 2026", 3, "A"),
                course("failed", "HIST 2111", "Fall 2026", 3, "F"),
            ],
            projected=[course("small", "CS 4400", "Spring 2027", 1, "B")],
            target=1.75,
        )
    )
    assert result.projected.institutional.display == "2.00"
    assert result.all_a.institutional.display == "1.00"
    assert result.institutional_target.attainable_points is None
    assert result.repeat_range.highest == "2.00"
    assert result.repeat_range.graded_hours == 1
    assert result.repeat_range.minimum_points == 0
    assert any("fewer hours" in line for line in result.notes)
    assert all("fall short of the institutional target" not in line for line in result.notes)


@pytest.mark.parametrize("target", [0, 1.755, 2.01, 2.35, 3, 3.25, 3.5, 3.79, 4])
@pytest.mark.parametrize("transfer", [None, "Fall 2027", "Summer 2028"])
def test_all_repeat_orders_and_two_credit_weights_match_exhaustive_search(target, transfer):
    # Two graded courses change their repeat winner. An external A after the
    # first retake removes any lower winner only after later KSU enrollment.
    past = [
        course("old", "CS 4400", "Fall 2026", 3, "B"),
        course("past", "CS 3305", "Fall 2026", 3, "C"),
        course("steady", "MATH 1190", "Fall 2026", 4, "B"),
    ]
    planned = [
        course("first", "CS 4400", "Spring 2027", 2),
        course("last", "CS 4400", "Spring 2028", 1),
        course("other", "CS 3305", "Spring 2028", 3),
        course("lab", "CSE 1322L", "Spring 2028", 1),
    ]
    if transfer:
        planned.append(
            course("away", "CS 4400", transfer, 3, "A", origin="transfer", accepted=True)
        )
    expected = []
    for first, last, other, lab in product(range(5), repeat=4):
        points = 12 + max(other, 2) * 3 + lab
        hours = 8
        score, credit = (first, 2) if first >= 3 else (3, 3)
        if last >= score or (transfer == "Fall 2027" and score < 4):
            score, credit = last, 1
        hundredths = (points + score * credit) * 100 // (hours + credit)
        cost = 2 * first + last + 3 * other + lab
        expected.append((hundredths, cost))
    goal = Fraction(str(target)) * 100
    result = compute_gpa(GpaRequest(attempts=past, projected=planned[::-1], target=target))
    bound = result.repeat_range
    assert bound.highest == f"{max(s for s, _ in expected) / 100:.2f}"
    assert bound.minimum_points == min((c for s, c in expected if s >= goal), default=None)
    assert bound.graded_hours == 7


@pytest.mark.parametrize("target", [0, 3.5, 4])
def test_a_zero_denominator_is_not_a_successful_grade_distribution(target):
    away = course("transfer", "CS 3305", "Summer 2027", 3, "A", origin="transfer", accepted=True)
    result = compute_gpa(
        GpaRequest(
            projected=[
                course("retry", "CS 3305", "Spring 2027", 3),
                away,
                course("return", "CS 4491", "Fall 2027", 1, "S"),
            ],
            target=target,
        )
    )
    # A in the first attempt is the sole case with a defined institutional GPA.
    assert result.repeat_range.highest == "4.00"
    assert result.repeat_range.minimum_points == 12
    assert result.repeat_range.graded_hours == 3


def test_no_extra_range_for_a_fixed_selection():
    r = compute_gpa(GpaRequest(projected=[course("only", "MATH 1190", "Fall 2027", 4)], target=3))
    assert r.repeat_range is None


def test_ceiling_is_available_without_a_target():
    result = compute_gpa(
        GpaRequest(
            attempts=[course("past", "HIST 2111", "Fall 2026", 3, "C")],
            projected=[course("next", "HIST 2111", "Spring 2027", 3)],
        )
    )
    assert result.repeat_range.highest == "4.00"
    assert result.repeat_range.minimum_points is None
