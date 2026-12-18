"""A decision can take effect after classes end. Waiting must not require extra hours."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TERMS = ["Fall 2030", "Spring 2031", "Summer 2031", "Fall 2031"]


def substitution(start: str, **prefs):
    record = passing_record("2026-2027")
    record.attempts = [r for r in record.attempts if r.course != "CS 4850"]
    record.attempts.append(
        Attempt(
            id="sub",
            course="CS 3999",
            credits=3,
            term="Fall 2029",
            grade="B",
            credit_confirmed=True,
            evidence="Synthetic credit confirmation",
        )
    )
    record.approvals = [
        Approval(
            kind="degree",
            courses=["CS 3999"],
            substitutes_for=["CS 4850"],
            start=start,
            status="documented",
            evidence="Synthetic decision",
        )
    ]
    return PlanRequest(record=record, settings={"start": TERMS[0], "terms": 4, **prefs})


def checked(req):
    result = solve_plan(req, repairs=False)
    assert result.status == "optimal" and result.validated, result.conflicts
    assert not check_plan(req, result.model_dump(mode="json"))
    return result


@pytest.mark.parametrize("objective", ["earliest", "balanced", "trips"])
@pytest.mark.parametrize("start", TERMS)
def test_documented_decision_can_finish_a_plan_without_filler(start, objective):
    req = substitution(
        start,
        objective=objective,
        deadline=TERMS[-1],
        excluded=["CS 4850"],
        minimum=12,
        summer=False,
    )
    plan = checked(req)
    assert not plan.assignments and sum(plan.loads.values()) == 0
    assert plan.finish == start and plan.finish_index == TERMS.index(start)
    assert plan.audit.applied == plan.audit.earned == 120
    assert any("decision" in text.lower() and start in text for text in plan.assumptions)
    costs = {o.metric: o.value for o in plan.objectives}
    assert costs["finish"] == TERMS.index(start) + 1
    assert costs["enrolled_hours"] == costs["peak"] == 0


@pytest.mark.parametrize(
    "objective,expected", [("earliest", TERMS[0]), ("balanced", TERMS[2]), ("trips", TERMS[2])]
)
def test_enroll_earlier_or_wait_for_the_substitution_within_the_deadline(objective, expected):
    plan = checked(substitution(TERMS[2], objective=objective, deadline=TERMS[3]))
    assert plan.finish == expected
    assert [a.attempt.course for a in plan.assignments] == (
        ["CS 4850"] if expected == TERMS[0] else []
    )


def test_an_approval_and_the_last_enrollment_can_fall_in_different_terms():
    req = substitution(TERMS[1], pins={"CS 4504": TERMS[0]}, excluded=["CS 4850"])
    req.record.attempts = [a for a in req.record.attempts if a.course != "CS 4504"]
    plan = checked(req)
    assert [(a.attempt.course, a.attempt.term) for a in plan.assignments] == [("CS 4504", TERMS[0])]
    assert plan.finish == TERMS[1]
    payload = plan.model_dump(mode="json")
    for index in [0, 2]:
        payload.update(finish=TERMS[index], finish_index=index)
        next(o for o in payload["objectives"] if o["metric"] == "finish").update(
            value=index + 1, bound=index + 1
        )
        assert check_plan(req, payload)


def test_no_wait_past_deadline_or_for_a_pending_or_out_of_scope_decision():
    req = substitution(TERMS[2], deadline=TERMS[1], excluded=["CS 4850"])
    assert solve_plan(req, repairs=False).status == "infeasible"
    req.settings.deadline = TERMS[3]
    for changes in [
        {"status": "pending"},
        {"status": "hypothetical"},
        {"catalog_year": "2025-2026"},
    ]:
        updated = req.model_copy(deep=True)
        updated.record.approvals[0] = updated.record.approvals[0].model_copy(update=changes)
        assert solve_plan(updated, repairs=False).status == "infeasible"


def test_later_audit_date_cannot_activate_a_substitution_beyond_the_planning_horizon():
    req = substitution("Fall 2035")
    req.record.as_of = "Fall 2035"
    plan = checked(req)
    assert plan.finish == TERMS[0]
    assert [a.attempt.course for a in plan.assignments] == ["CS 4850"]
    assert any("audit" in a.lower() and "2035" in a for a in plan.assumptions)
    assert req.record.as_of == "Fall 2035"


def test_decision_effective_before_the_horizon_counts_in_the_first_modeled_term():
    req = substitution("Summer 2030", blocked=TERMS)
    assert checked(req).finish == TERMS[0]
    req.record.as_of = "Summer 2030"
    assert checked(req).finish is None


def test_later_irrelevant_decision_cannot_extend_a_finish_even_after_adjusting_objective():
    req = substitution(TERMS[0], excluded=["CS 4850"])
    req.record.approvals.append(
        Approval(
            kind="degree",
            courses=["MATH 1112"],
            substitutes_for=["MATH 1113"],
            start=TERMS[2],
            status="documented",
            evidence="Unrelated ruling",
        )
    )
    plan = checked(req)
    assert plan.finish == TERMS[0]
    altered = plan.model_dump(mode="json")
    altered.update(finish=TERMS[2], finish_index=2)
    next(o for o in altered["objectives"] if o["metric"] == "finish").update(value=3, bound=3)
    assert "Unexplained wait for a degree decision" in check_plan(req, altered)
