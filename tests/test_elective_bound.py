"""Compare the elective lower bound, full model and small exhaustive searches."""

from dataclasses import replace
from itertools import product
from random import Random
from time import perf_counter

import pytest

from fixtures.transcripts import passing_record
from packages.planner import solve
from packages.planner.catalog import CURRENT
from packages.planner.domain import domain
from packages.planner.elective_bound import project
from packages.planner.enrollment import GpaMinimum, Predicate
from packages.planner.model import PlanningModel
from packages.planner.optimize import optimize, realize
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest

TERMS = ["Fall 2030", "Spring 2031"]


def near_finish(*removed, **prefs):
    r = passing_record(CURRENT)
    r.attempts = [a for a in r.attempts if a.course not in removed]
    return PlanRequest(record=r, settings={"start": TERMS[0], "terms": 2, **prefs})


def keep(data, courses):
    choices = [o for o in data.options if o.code in courses]
    assert {o.code for o in choices} == set(courses)
    return replace(data, options=choices)


def projected(req, data):
    named, pool = project(req, data)
    assert pool
    model = PlanningModel(req, named, pool=pool)
    return model, optimize(model, perf_counter() + 2)


def vector(search):
    assert search.status == "optimal"
    assert all(s.proven and s.value == s.bound for s in search.stages)
    return tuple(s.value for s in search.stages)


@pytest.mark.parametrize("course", ["HIST 3378", "CGDD 4203"])
def test_unrealizable_bound_reopens_the_entire_pool(monkeypatch, course):
    req = near_finish("PSYC 1101", terms=1)
    data = keep(domain(req), [course])
    model, probe = projected(req, data)
    assert probe.status == "optimal" and probe.solver.value(model.bound.used)
    with pytest.raises(ValueError, match="named course"):
        solve._read(model, probe)
    assert not realize(model, probe, perf_counter() + 1)
    monkeypatch.setattr(solve, "POOL_THRESHOLD", 0)
    monkeypatch.setattr(solve, "domain", lambda request: data)
    plan = solve.solve_plan(req, repairs=False)
    if course == "CGDD 4203":
        assert plan.status == "infeasible" and not plan.assignments
    else:
        assert plan.validated and plan.assignments[0].attempt.course == course
        assert not check_plan(req, plan.model_dump(mode="json"))


def test_section_lock_alternatives_approved_inputs_and_prerequisites_remain_individual():
    req = near_finish(
        "PSYC 1101",
        requested=["CGDD 4203"],
        pins={"HIST 3377": TERMS[0]},
        assume_offered=[{"course": "IT 4893", "term": TERMS[1]}],
    )
    req.record.approvals.append(
        Approval(kind="permission", courses=["SWE 3623"], status="documented", evidence="Example")
    )
    req = PlanRequest.model_validate(
        req.model_dump()
        | {
            "snapshot": {
                "source": "Fixture",
                "synthetic": True,
                "snapshot_date": "2026-12-12",
                "sections": [
                    {
                        "course": "HIST 3378",
                        "crn": "A",
                        "term": TERMS[1],
                        "status": "open",
                        "delivery": "asynchronous",
                        "links": {"IT 4423": ["B"]},
                    }
                ],
            }
        }
    )
    data = domain(req)
    kept, rest = project(req, data)
    assert rest and len(kept.options) < len(data.options)
    codes = {o.code for o in kept.options} | {r.course for r in req.record.attempts}
    assert {
        "HIST 3378",
        "IT 4423",
        "HIST 3377",
        "SWE 3623",
        "IT 4893",
        "CGDD 4203",
        "CGDD 4003",
        "CGDD 3103",
        "CGDD 2014",
    } <= codes
    assert {
        leaf.course for o in kept.options for leaf in o.entry.rule.leaves() if leaf.course
    } <= codes


@pytest.mark.parametrize("gate", ["earned", "standing", "gpa"])
def test_an_omitted_course_can_change_a_prior_threshold(monkeypatch, gate):
    req = near_finish("CS 4850", "PSYC 1101", grade="A")
    next(a for a in req.record.attempts if a.course == "BIOL 1107L").grade = "C"
    data = keep(domain(req), ["CS 4850", "HIST 3378"])
    condition = (
        {"gpa": GpaMinimum(hundredths=300, basis="institutional")}
        if gate == "gpa"
        else {"rule": Predicate(operator=gate, hours=117)}
    )
    data.options = [
        replace(o, entry=o.entry.model_copy(update=condition)) if o.code == "CS 4850" else o
        for o in data.options
    ]
    full = optimize(PlanningModel(req, data), perf_counter() + 2)
    assert vector(full)[:2] == (2, 6)
    model, probe = projected(req, data)
    assert vector(probe) <= vector(full)
    assert probe.solver.value(model.bound.used)
    monkeypatch.setattr(solve, "POOL_THRESHOLD", 0)
    instance, actual = solve._search(req, data, perf_counter() + 3)
    assert vector(actual) == vector(full)
    assert not instance.bound or not actual.solver.value(instance.bound.used)


def exhaustive(sizes, caps, minimum, objective):
    # Two unknown-offering terms and five free hours. Every listed course
    # already has its predecessors. Orders prefer less enrollment over extras.
    vectors = []
    for terms in product((-1, 0, 1), repeat=len(sizes)):
        loads = [sum(n for t, n in zip(terms, sizes, strict=True) if t == i) for i in range(2)]
        hours = sum(loads)
        if hours < 5 or any(
            v and not minimum <= v <= cap for v, cap in zip(loads, caps, strict=True)
        ):
            continue
        finish = 2 if loads[1] else 1
        peak = max(loads)
        count = sum(t != -1 for t in terms)
        metrics = (finish, hours, 0, 0, peak, 0, 0, 0, count, 0)
        if objective == "balanced":
            metrics = (peak, *metrics[:4], *metrics[5:])
        if objective == "trips":
            metrics = (hours, 0, 0, *metrics[:6], *metrics[8:])
        vectors.append(metrics)
    return min(vectors, default=None)


def test_all_objectives_tie_breakers_and_minimum_loads_against_enumeration(monkeypatch):
    rng = Random(41705)
    monkeypatch.setattr(solve, "POOL_THRESHOLD", 0)
    base = near_finish("PSYC 1101", "ARCH 1000")
    source = domain(base)
    names = ["HIST 3377", "HIST 3378", "IT 4423", "SWE 3623", "CSE 1101", "CSE 1101L", "CGDD 2012"]
    states = set()
    for case in range(16):
        codes = rng.sample(names, rng.randint(3, 6))
        data = keep(source, codes)
        caps = [rng.randint(2, 6) for _ in TERMS]
        minimum = rng.choice([0, 2, 3])
        if case == 14:
            caps, minimum = [2, 2], 0
        if case == 15:
            caps, minimum = [4, 4], 4
            codes = names[:3]
            data = keep(source, codes)
        for objective in ["earliest", "trips", "balanced"]:
            req = near_finish(
                "PSYC 1101",
                "ARCH 1000",
                caps=dict(zip(TERMS, caps, strict=True)),
                deadline=TERMS[1],
                objective=objective,
                minimum=minimum,
            )
            expected = exhaustive([o.row.credits for o in data.options], caps, minimum, objective)
            normal = optimize(PlanningModel(req, data), perf_counter() + 2)
            instance, observed = solve._search(req, data, perf_counter() + 3)
            assert normal.status == observed.status
            states.add(observed.status)
            if expected is None:
                assert observed.status == "infeasible"
            else:
                assert vector(observed) == vector(normal) == expected, (
                    codes,
                    caps,
                    minimum,
                    objective,
                )
                plan = solve._read(instance, observed)
                assert not check_plan(req, plan.model_dump(mode="json"))
    assert states == {"optimal", "infeasible"}
