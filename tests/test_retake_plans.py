"""Changes in a committed grade affect the next attempt, never the posted ledger."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.alternatives import plan_delta
from packages.planner.explain import ExplainRequest, explain
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

COURSE = "CS 4850"
FIRST = "Fall 2030"
NEXT = "Spring 2031"


def scenario(grade="F", status="in_progress", **settings):
    record = passing_record("2026-2027")
    row = next(r for r in record.attempts if r.course == COURSE)
    row.term = FIRST
    row.status = status
    row.grade = grade
    return PlanRequest(record=record, settings={"start": FIRST, "terms": 3, **settings})


def checked(req):
    result = solve_plan(req, repairs=False)
    assert result.validated, (result.status, result.conflicts, result.diagnostic)
    assert not check_plan(req, result.model_dump(mode="json"))
    return result


@pytest.mark.parametrize("grade", ["F", "D"])
@pytest.mark.parametrize("status", ["planned", "in_progress"])
def test_projected_failure_leaves_room_for_a_passing_retake(grade, status):
    req = scenario(grade, status)
    plan = checked(req)
    assert plan.finish == NEXT
    assert plan.audit.earned == plan.audit.applied == 120
    first, again = plan.assignments
    assert first.attempt.course == again.attempt.course == COURSE
    assert first.attempt.status == status
    assert first.attempt.grade == grade and again.attempt.grade == "B"
    assert not first.requirements and again.requirements == ["major.CS4850"]
    assert "Repeat" in again.reason
    projection = compute_gpa(GpaRequest(projected=[first.attempt, again.attempt])).projected
    assert projection.institutional.hours == projection.earned_hours == 3
    assert projection.cumulative.hours == 6


def test_override_applies_to_commitment_and_default_to_conditional_retake():
    req = scenario("B", grades={COURSE: "F"})
    req.settings.grade = "A"
    plan = checked(req)
    assert [(x.attempt.term, x.attempt.grade) for x in plan.assignments] == [
        (FIRST, "F"),
        (NEXT, "A"),
    ]
    assert any("retake" in line for line in plan.assumptions)
    assert next(a for a in req.record.attempts if a.course == COURSE).grade == "B"


def test_retake_must_be_later_and_respect_permission():
    req = scenario()
    req.record.attempts.append(
        Attempt(id="old", course=COURSE, term="Spring 2030", grade="W", credits=3)
    )
    assert solve_plan(req, repairs=False).status == "infeasible"
    req.record.approvals.append(
        Approval(
            kind="repeat",
            courses=[COURSE],
            start=NEXT,
            until=NEXT,
            status="documented",
            evidence="Department chair",
        )
    )
    plan = checked(req)
    assert plan.finish == NEXT
    raw = plan.model_dump(mode="json")
    raw["assignments"][1]["attempt"]["grade"] = "A"
    assert check_plan(req, raw)


def test_an_unused_later_repeat_cannot_be_added_for_a_pass():
    plan = checked(scenario("C"))
    assert len(plan.assignments) == 1 and plan.finish == FIRST


def test_compare_and_delay_address_the_later_attempt_without_erasing_the_first():
    req = scenario()
    failed = checked(req)
    delta = plan_delta(checked(scenario("C")), failed, FIRST)
    assert sum(c.hours_change for c in delta.changes) == delta.credits == 3
    report = explain(ExplainRequest(scenario=req, course=COURSE, action="delay"))
    assert report.proposed == NEXT
    assert report.result.finish == "Summer 2031"
    assert report.result.assignments[0].attempt.term == FIRST


def test_disabled_summers_preserve_only_a_current_commitment():
    req = scenario("B", summer=False)
    req.settings.start = "Summer 2030"
    next(a for a in req.record.attempts if a.course == COURSE).term = "Summer 2030"
    req.record.attempts = [a for a in req.record.attempts if a.course != "CS 4306"]
    plan = checked(PlanRequest.model_validate_json(req.model_dump_json()))
    assert plan.loads["Summer 2030"] == 3 and plan.loads[FIRST] == 3
    assert plan.finish == FIRST
    assert any("summer" in line.lower() for line in plan.assumptions)
