"""An import's row order and IDs cannot decide whether an external repeat was later."""

from itertools import permutations, product

import pytest

from packages.planner.gpa import GpaRequest, compute_gpa, posted_gpa
from packages.planner.records import Attempt


def repeat(key, grade, term="Spring 2027", hours=3, **kw):
    return Attempt(id=key, course="CS 4400", grade=grade, term=term, credits=hours, **kw)


def other(grade):
    return Attempt(id="other", course="MATH 1190", term="Fall 2027", credits=4, grade=grade)


@pytest.mark.parametrize("local,external", [("x", "y"), ("y", "x")])
def test_external_repeat_only_excludes_from_earlier_terms(local, external):
    old = repeat("old", "C", "Fall 2026")
    home = repeat(local, "D")
    away = repeat(external, "A", origin="transfer", accepted=True)
    for order in permutations([old, home, away, other("B")]):
        value = posted_gpa(list(order))
        assert value.institutional.display == "2.14"
        assert value.cumulative.display == "2.10"
        assert value.terms["Fall 2026"].display is None
        assert value.terms["Spring 2027"].display == "1.00"
        assert value.qualifying_hours == 7
        assert any("same term" in note and "transfer" in note for note in value.ambiguities)

    # A same-term KSU attempt is not the semester after the external repeat.
    before = posted_gpa([old, home, away])
    assert before.institutional.display == "2.00"
    assert any("next KSU enrollment" in note for note in before.ambiguities)


@pytest.mark.parametrize("local,external", [("x", "y"), ("y", "x")])
def test_external_repeat_never_erases_a_simultaneous_variable_grade(local, external):
    past = [repeat("old", "C", "Fall 2026")]
    future = [
        repeat(local, "D"),
        repeat(external, "A", origin="transfer", accepted=True),
        other("B"),
    ]
    value = compute_gpa(GpaRequest(attempts=past, projected=future, target=2.4))
    assert value.projected.institutional.display == "2.14"
    assert value.institutional_target.attainable_points == 17
    # All 25 choices keep the KSU repeat and the subsequent enrollment.
    assert value.repeat_range is None


@pytest.mark.parametrize("short,long", [("a", "z"), ("z", "a")])
def test_same_term_variable_credit_tie_is_a_reviewable_estimate(short, long):
    rows = [repeat(short, "A", hours=1), repeat(long, "A"), other("F")]
    for order in permutations(rows):
        value = posted_gpa(list(order))
        assert value.institutional.display == "0.80"
        assert value.cumulative.display == "2.00"
        assert value.qualifying_hours == value.earned_hours == 1
        assert any("smaller" in note and "same term" in note for note in value.ambiguities)
    eligible = [
        first + 3 * second
        for first, second in product(range(5), repeat=2)
        if (first * 100 // 5 if first >= second else second * 300 // 7) >= 170
    ]
    value = compute_gpa(GpaRequest(attempts=rows[2:], projected=rows[:2], target=1.7))
    assert value.all_a.institutional.display == "0.80"
    assert value.repeat_range.highest == "1.71"
    assert value.repeat_range.minimum_points == min(eligible)
