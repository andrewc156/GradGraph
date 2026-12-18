"""Academic suitability comes from the degree and registration books, not the forecast row set."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT, YEARS, catalog
from packages.planner.domain import domain
from packages.planner.enrollment import rulebook
from packages.planner.offerings import forecast_courses
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TERM = "Fall 2030"


def one_elective(code, *, missing="CS 4422", with_section=True, **settings):
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != missing]
    return PlanRequest(
        record=record,
        settings={"start": TERM, "terms": 1, **settings},
        snapshot={
            "source": "Synthetic elective schedule",
            "synthetic": True,
            "snapshot_date": "2026-12-17",
            "sections": [
                {
                    "term": TERM,
                    "course": code,
                    "crn": "A",
                    "status": "open",
                    "delivery": "asynchronous",
                }
            ],
        }
        if with_section
        else None,
    )


@pytest.mark.parametrize("code", ["CS 4512", "CS 4514"])
def test_unpinned_elective_in_the_schedule_is_available_even_without_a_forecast_row(code):
    assert code not in forecast_courses()
    req = one_elective(code, strict_terms=[TERM])
    result = solve_plan(req, repairs=False)
    assert result.validated and result.finish == TERM, (result.status, result.conflicts)
    assert not check_plan(req, result.model_dump(mode="json"))
    (item,) = result.assignments
    assert (item.attempt.course, item.crn, item.offering.state) == (code, "A", "scheduled")
    assert "electives.general" in item.requirements


def test_explicitly_assuming_an_unlisted_elective_does_not_require_pinning_it():
    code = "CS 4514"
    req = one_elective(
        code,
        with_section=False,
        allow_unknown=False,
        assume_offered=[{"course": code, "term": TERM}],
    )
    result = solve_plan(req, repairs=False)
    assert result.validated and result.finish == TERM, (result.status, result.conflicts)
    assert not check_plan(req, result.model_dump(mode="json"))
    (item,) = result.assignments
    assert (item.attempt.course, item.crn, item.offering.state) == (code, None, "assumed")
    assert not result.complete_weeks


@pytest.mark.parametrize("year", YEARS)
def test_eligible_courses_and_all_reviewed_prerequisite_alternatives_stay_in_scope(year):
    request = PlanRequest(record={"year": year, "as_of": "Fall 2026", "attempts": []})
    choices = domain(request)
    options = {o.code for o in choices.options}
    required = {p.course for o in choices.options for p in o.entry.rule.leaves() if p.course}
    assert required <= options
    rules = catalog(year).requirements("general")
    selectable = {
        c
        for c, entry in rulebook().courses.items()
        if entry.coverage == "current" and any(r.accepts(c) for r in rules)
    }
    assert selectable <= options


@pytest.mark.parametrize(
    "code,missing",
    [
        ("SWE 3623", "PSYC 1101"),
        ("IT 4423", "PSYC 1101"),
        ("HIST 3378", "PSYC 1101"),
        ("CGDD 2012", "ARCH 1000"),
    ],
)
def test_a_single_scheduled_open_elective_can_finish_the_degree_without_a_request(code, missing):
    request = one_elective(code, missing=missing, strict_terms=[TERM])
    plan = solve_plan(request, repairs=False)
    assert plan.validated and plan.finish == TERM, (plan.status, plan.conflicts)
    (item,) = plan.assignments
    assert item.attempt.course == code and item.requirements == ["free"]
    assert item.enrollment.qualified and item.enrollment.coverage == "current"
    assert not check_plan(request, plan.model_dump(mode="json"))


@pytest.mark.parametrize("code", ["SWE 3623", "IT 4423", "HIST 3378", "CGDD 4242"])
def test_upper_division_free_elective_cannot_supply_required_cs_credit(code):
    request = one_elective(code, strict_terms=[TERM])
    plan = solve_plan(request, repairs=False)
    assert not plan.validated and not plan.assignments and plan.finish is None
    assert plan.status in {"incomplete", "infeasible"}
