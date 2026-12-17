"""Compare the production solver to complete enumeration, including impossible cycles."""

from dataclasses import replace
from itertools import product
from random import Random
from time import perf_counter

import pytest

from fixtures.transcripts import passing_record
from packages.planner.domain import domain
from packages.planner.enrollment import Predicate
from packages.planner.model import PlanningModel
from packages.planner.optimize import optimize
from packages.planner.scenario import PlanRequest

CODES = ("CS 3305", "CS 3502", "CS 4306", "CS 4504", "CS 4850")
# The fixture fixes the other 105 hours. These are five required three-hour courses.
TIMING = ("prior", "same_term", "prior_or_same")


def _random_rules(rng):
    def rule_for(i):
        def leaf():
            target = rng.choice([j for j in range(5) if i != j])
            return rng.choice(TIMING), target

        op = rng.randrange(6)
        if op == 0:
            return ("all_of", [])
        if op < 3:
            return leaf()
        if op == 3:
            return ("all_of", [leaf(), leaf()])
        if op == 4:
            return ("any_of", [leaf(), leaf()])
        return ("all_of", [leaf(), ("any_of", [leaf(), leaf()])])

    return [rule_for(i) for i in range(5)]


def _legal(node, terms, current):
    op, value = node
    if op == "all_of":
        return all(_legal(n, terms, current) for n in value)
    if op == "any_of":
        return any(_legal(n, terms, current) for n in value)
    if op == "same_term":
        return terms[value] == current
    if op == "prior":
        return terms[value] < current
    assert op == "prior_or_same"
    return terms[value] <= current


def _enumerate(rules, caps):
    return min(
        (
            max(t) + 1
            for t in product(range(len(caps)), repeat=len(CODES))
            if all(3 * t.count(i) <= c for i, c in enumerate(caps))
            and all(_legal(rule, t, t[i]) for i, rule in enumerate(rules))
        ),
        default=None,
    )


def _compile(node):
    op, value = node
    if op in TIMING:
        return Predicate(operator=op, course=CODES[value])
    return Predicate(operator=op, children=[_compile(n) for n in value])


@pytest.fixture(scope="module")
def tiny():
    record = passing_record("2026-2027")
    record.attempts = [a for a in record.attempts if a.course not in CODES]
    assert sum(a.credits for a in record.attempts) == 105
    base = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3})
    pool = domain(base)
    five = {o.code: o for o in pool.options if o.code in CODES}
    return base, pool, five


def _production(tiny, rules, caps):
    req, pool, entries = tiny
    prefs = req.settings.model_copy(
        update={"caps": dict(zip(req.settings.calendar, caps, strict=True))}
    )
    scenario = req.model_copy(update={"settings": prefs})
    choices = [
        replace(
            entries[code], entry=entries[code].entry.model_copy(update={"rule": _compile(rule)})
        )
        for code, rule in zip(CODES, rules, strict=True)
    ]
    model = PlanningModel(scenario, replace(pool, options=choices))
    result = optimize(model, perf_counter() + 2)
    assert result.status in {"infeasible", "optimal"}
    if not result.solver:
        return None
    return result.solver.value(model.finish)


def test_randomized_curricula_and_monotonicity(tiny):
    rng = Random(77791)
    feasible = impossible = 0
    for _ in range(100):
        rules = _random_rules(rng)
        caps = [rng.choice([0, 3, 6, 9, 12]) for _ in range(3)]
        expected = _enumerate(rules, caps)
        actual = _production(tiny, rules, caps)
        assert actual == expected, (rules, caps)
        feasible += actual is not None
        impossible += actual is None
        relaxed = caps[:]
        index = rng.choice([0, 1])
        relaxed[index] += 3
        better = _production(tiny, rules, relaxed)
        assert better == _enumerate(rules, relaxed)
        if actual:
            assert better and better <= actual
    assert feasible >= 10 and impossible >= 10


@pytest.mark.parametrize(
    "relation,expected", [("prior", None), ("prior_or_same", 1), ("same_term", 1)]
)
def test_mandatory_cycle(tiny, relation, expected):
    rules = [(relation, 1), ("same_term", 0)] + [("all_of", [])] * 3
    assert _production(tiny, rules, [15, 0, 0]) == expected
