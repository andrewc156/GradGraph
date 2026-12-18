"""A feasible incumbent must justify courses even before the extra-hours objective runs."""

from dataclasses import replace

import pytest
from ortools.sat.python import cp_model

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.domain import domain
from packages.planner.enrollment import Predicate
from packages.planner.model import PlanningModel
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def scenario(*missing, **settings):
    record = passing_record("2026-2027")
    record.attempts = [a for a in record.attempts if a.course not in missing]
    record.allocation_pins = {"ARCH1000": "free", "PSYC1101": "free"}
    return PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3, **settings})


def force(req, keys, rules=None):
    data = domain(req)
    selected = []
    for opt in data.options:
        if opt.code not in keys:
            continue
        if rules and opt.code in rules:
            opt = replace(opt, entry=opt.entry.model_copy(update={"rule": rules[opt.code]}))
        selected.append(opt)
    assert {o.code for o in selected} == set(keys)
    plan = PlanningModel(req, replace(data, options=selected))
    for opt in selected:
        plan.model.add(plan.selected[opt.row.id] == 1)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    return solver.solve(plan.model)


def test_an_available_alternate_cannot_justify_an_extra_enrollment():
    req = scenario("CS 3305")
    assert force(req, ["CS 3305"]) == cp_model.OPTIMAL
    assert force(req, ["CS 3305", "CSE 2300"]) == cp_model.INFEASIBLE


def test_redundant_future_route_rejected_even_if_it_is_first_in_the_rule():
    req = scenario("CS 3305")
    either = Predicate(
        operator="any_of",
        children=[
            Predicate(operator="prior", course="CSE 2300"),
            Predicate(operator="prior", course="MATH 2345"),
        ],
    )
    assert force(req, ["CS 3305", "CSE 2300"], {"CS 3305": either}) == cp_model.INFEASIBLE


def test_a_genuinely_necessary_prerequisite_is_permitted_outside_the_degree():
    req = scenario("CS 3305")
    rule = Predicate(operator="prior", course="CSE 2300")
    assert force(req, ["CS 3305", "CSE 2300"], {"CS 3305": rule}) == cp_model.OPTIMAL


def test_mutual_corequisites_need_a_reason_to_start_the_pair():
    req = scenario()
    rules = {
        a: Predicate(operator="same_term", course=b)
        for a, b in (("CSE 2300", "CSE 3153"), ("CSE 3153", "CSE 2300"))
    }
    assert force(req, rules, rules) == cp_model.INFEASIBLE
    req.settings.requested = ["CSE 2300"]
    assert force(req, rules, rules) == cp_model.OPTIMAL


def test_independent_replay_rejects_an_extraneous_first_choice():
    req = scenario(pins={"CSE 2300": "Fall 2030", "IT 4823": "Spring 2031"})
    plan = solve_plan(req, repairs=False)
    assert plan.validated
    assert "CSE 2300" in plan.assignments[-1].enrollment.used
    del req.settings.pins["CSE 2300"]
    assert "Unexplained extra enrollment" in check_plan(req, plan.model_dump(mode="json"))


@pytest.mark.parametrize("prefer", ["earliest", "balanced"])
def test_waiver_with_no_credit_still_allows_earning_the_required_120_hours(prefer):
    req = scenario("CS 4850", deadline="Summer 2031", objective=prefer)
    req.record.approvals = [
        Approval(
            kind="waiver", rule="major.CS4850", status="documented", evidence="Department waiver"
        )
    ]
    req.settings.excluded = ["CS 4850"]
    # Keep all other requirements anchored to the student's posted credit.
    view = allocate(req.record)
    req.record.allocation_pins.update(
        {a.attempt_id: p.rule.id for p in view.progress if not p.rule.donor for a in p.evidence}
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated, (plan.status, plan.diagnostic)
    assert sum(plan.loads.values()) == 3
    assert plan.audit.earned == 120
    assert all(a.requirements == ["free"] for a in plan.assignments)
    free = next(p for p in plan.audit.progress if p.rule.id == "free")
    assert free.applied == 8 and free.rule.waiver_hours == {"major.CS4850": 3}


def test_extra_credits_can_be_necessary_to_reach_university_residence():
    req = scenario()
    local = {
        "CS 3305",
        "CS 3502",
        "CS 3503",
        "CS 3410",
        "CS 4306",
        "CS 4504",
        "CS 4850",
        "ENGL 1101",
        "ENGL 1102",
    }
    for a in req.record.attempts:
        if a.course not in local:
            a.origin = "transfer"
            a.accepted = True
    view = allocate(req.record)
    assert view.resident == 27 and view.complete
    req.record.allocation_pins.update(
        {a.attempt_id: p.rule.id for p in view.progress if not p.rule.donor for a in p.evidence}
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated, (plan.status, plan.diagnostic)
    assert plan.audit.resident == 30
    assert sum(plan.loads.values()) == 3
    assert all("residence" in a.reason for a in plan.assignments)
    assert not check_plan(req, plan.model_dump(mode="json"))


def test_load_minimum_requires_an_independent_reason_to_use_the_term():
    req = scenario(minimum=3)
    assert force(req, ["CSE 2300"]) == cp_model.INFEASIBLE
    req.settings.requested = ["CSE 2300"]
    assert force(req, ["CSE 2300"]) == cp_model.OPTIMAL


def test_an_approval_cannot_reuse_a_course_to_reach_the_credit_threshold():
    with pytest.raises(ValueError, match="once"):
        Approval(
            kind="prerequisite",
            courses=["CSE 2300", "cse2300"],
            credits=6,
            substitutes_for=["MATH 2345"],
            status="documented",
            evidence="Recorded decision",
        )


def test_a_legacy_code_without_current_credit_cannot_supply_its_own_reason():
    req = scenario()
    # The archived description has three hours. A current CS 3642 offering
    # cannot claim those hours on the new degree without a scoped decision.
    assert force(req, ["CS 3642"]) == cp_model.INFEASIBLE
    req.settings.requested = ["CS 3642"]
    assert force(req, ["CS 3642"]) == cp_model.OPTIMAL
