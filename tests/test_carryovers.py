"""Carry only a real, qualifying surplus from an approved component."""

import pytest

from fixtures.transcripts import CASES, passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def progress(view, key):
    return next(p for p in view.progress if p.rule.id == key)


@pytest.mark.parametrize("year", CASES)
@pytest.mark.parametrize("reverse", [False, True])
def test_only_the_hour_used_in_the_major_or_field_needs_its_grade_floor(year, reverse):
    req = passing_record(year)
    for row in req.attempts:
        if row.course in ("BIOL 1107", "BIOL 1107L"):
            row.grade = "D"
    if reverse:
        req.attempts.reverse()
    view = allocate(req)
    assert view.complete and view.validated
    science = progress(view, "core.science")
    assert science.applied == 7 and science.state == "met"
    carry = progress(view, "carry.science")
    assert [(a.course, a.hours) for a in carry.evidence] == [("BIOL 1108L", 1)]


@pytest.mark.parametrize("year", CASES)
def test_no_qualifying_lab_surplus_does_not_take_away_the_passing_core(year):
    req = passing_record(year)
    for row in req.attempts:
        if row.course in {"BIOL 1107L", "BIOL 1108L"}:
            row.grade = "D"
    view = allocate(req)
    assert view.validated and not view.complete and view.applied == 119
    science = progress(view, "core.science")
    assert science.applied == 7 and science.state == "met"
    assert not progress(view, "carry.science").applied
    assert sum(u.hours for u in view.unused) == 1


@pytest.mark.parametrize("code", ["MATH 1190", "BIOL 1108L"])
def test_an_accepted_non_letter_has_no_automatic_c_minimum(code):
    req = passing_record("2026-2027")
    if code.endswith("L"):
        next(a for a in req.attempts if a.course == "BIOL 1107L").grade = "D"
    row = next(a for a in req.attempts if a.course == code)
    row.grade = "K"
    row.origin = "exam"
    row.accepted = True
    view = allocate(req)
    assert view.validated and not view.complete and view.remaining == 1
    row.approved, row.evidence = True, "Approval covers the receiving grade minimum"
    assert allocate(req).complete


def test_combined_lab_science_can_provide_the_qualifying_fourth_hour():
    req = passing_record("2026-2027")
    req.attempts = [a for a in req.attempts if not a.course.startswith("BIOL 1108")]
    req.attempts.insert(
        0, Attempt(id="k", course="GEOG 1112K", credits=4, term="Fall 2026", grade="C")
    )
    next(a for a in req.attempts if a.course == "BIOL 1107L").grade = "D"
    view = allocate(req)
    assert view.validated and view.complete
    assert progress(view, "carry.science").evidence[0].course == "GEOG 1112K"


def test_changing_the_source_to_a_lecture_still_balances_but_fails_replay():
    req = passing_record("2026-2027")
    view = allocate(req)
    science = progress(view, "core.science")
    carry = progress(view, "carry.science").evidence[0]
    lecture = next(a for a in science.evidence if a.course == "BIOL 1107")
    science.evidence.append(
        carry.model_copy(update={"rule_id": science.rule.id, "authorization": None})
    )
    lecture.hours -= 1
    carry.attempt_id, carry.course, carry.applied_as = (
        lecture.attempt_id,
        lecture.course,
        lecture.course,
    )
    assert check_audit(req, view.model_dump(mode="json"))


@pytest.mark.parametrize("missing", [set(), {"MATH 1190"}, {"BIOL 1108L"}])
def test_solve_only_repeats_a_component_when_the_carried_hour_would_be_missing(missing):
    record = passing_record("2026-2027")
    for row in record.attempts:
        if row.course in missing | {"BIOL 1107L"}:
            row.grade = "D"
    request = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3})
    plan = solve_plan(request, repairs=False)
    assert plan.status == "optimal" and plan.validated
    assert sum(plan.loads.values()) == sum(
        a.credits for a in record.attempts if a.course in missing
    )
    assert {p.attempt.course for p in plan.assignments} == missing
    assert any("carryover" in note for note in plan.assumptions)
    assert any("carryover" in note for note in allocate(record).review)
