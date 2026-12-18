from itertools import permutations

import pytest

from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.graduation import graduation_checks
from packages.planner.planning_data import attempts_so_far
from packages.planner.records import Attempt, Record


def attempt(key, code, term, grade, **kwargs):
    return Attempt(id=key, course=code, term=term, grade=grade, credits=3, **kwargs)


prior = attempt("local", "CS 3305", "Fall 2025", "D")
external = attempt("away", "CS 3305", "Spring 2026", "B", origin="transfer", accepted=True)
never = attempt("no", "HIST 2111", "Summer 2026", "NA")


@pytest.mark.parametrize("rows", list(permutations([prior, external, never])))
def test_never_attended_by_itself_keeps_external_exclusion_pending(rows):
    result = compute_gpa(GpaRequest(attempts=rows))
    posted = result.posted
    assert posted.terms[prior.term].display == "1.00"
    assert posted.institutional.display == posted.cumulative.display == "1.00"
    assert posted.institutional.hours == posted.qualifying_hours == 3
    assert posted.earned_hours == 3
    assert any("next KSU enrollment" in msg for msg in posted.ambiguities)
    assert any("NA" in msg and "enrollment" in msg for msg in posted.ambiguities)


@pytest.mark.parametrize("grade", ["W", "V", "A", "F", "I", "S", "NR"])
def test_other_enrollment_in_the_same_term_activates_external_exclusion(grade):
    enrolled = attempt("here", "POLS 1101", never.term, grade)
    snapshot = compute_gpa(GpaRequest(attempts=[prior, external, enrolled, never])).posted
    assert snapshot.terms[prior.term].hours == 0
    assert snapshot.cumulative.hours == (6 if grade in {"A", "F"} else 3)
    assert not any("next KSU enrollment" in msg for msg in snapshot.ambiguities)


def test_projected_return_does_not_rewrite_posted_history():
    later = attempt("back", "CS 3503", "Fall 2026", "B", status="planned")
    result = compute_gpa(GpaRequest(attempts=[prior, external, never], projected=[later], target=3))
    assert result.posted.institutional.display == "1.00"
    assert result.projected.institutional.display == "3.00"
    assert result.projected.cumulative.display == "2.00"
    assert result.needed_average == 3
    assert result.needed_cumulative_average == 5
    assert result.cumulative_target.attainable_points is None


def test_pending_na_counts_conservatively_for_repeat_permission_but_no_hours():
    course = never.course
    failed = attempt("failed", course, "Fall 2025", "F")
    third = attempt("third", course, "Fall 2026", None, status="planned")
    record = Record(attempts=[failed, never, third])
    assert attempts_so_far([failed, never], course) == 2
    checks = {c.id: c for c in graduation_checks(record, {}, never.term)}
    assert checks["repeat_permission"].state == "review"
    assert "NA" in checks["repeat_permission"].detail
    assert "enrollment" in checks["gpa_review"].detail
    absent = compute_gpa(GpaRequest(attempts=[never])).posted
    assert absent.institutional.hours == absent.cumulative.hours == absent.earned_hours == 0


def test_na_in_a_projection_triggers_an_eligibility_recheck():
    scenario = compute_gpa(GpaRequest(attempts=[prior, external], projected=[never]))
    assert scenario.projected.institutional.display == "1.00"
    assert scenario.recheck_attempt_ids == ["no"]
