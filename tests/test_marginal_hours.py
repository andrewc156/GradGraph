"""Compare every selected subset with arithmetic, including equally sized courses."""

from dataclasses import replace
from itertools import combinations

import pytest
from ortools.sat.python import cp_model

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.catalog import CURRENT
from packages.planner.domain import domain
from packages.planner.model import PlanningModel
from packages.planner.scenario import PlanRequest

HOURS = {
    "CSE 1101": 2,
    "CSE 1101L": 1,
    "CGDD 2012": 2,
    "HIST 3377": 3,
    "HIST 3378": 3,
    "STAT 1401": 3,
}


def subsets(courses):
    for n in range(len(courses) + 1):
        yield from map(frozenset, combinations(courses, n))


def witnesses(record):
    request = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    data = domain(request)
    choices = [o for o in data.options if o.code in HOURS]
    assert {o.code: o.row.credits for o in choices} == HOURS
    plan = PlanningModel(request, replace(data, options=choices))
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    result = set()
    flags = {o.code: plan.selected[o.row.id] for o in choices}
    while (status := solver.solve(plan.model)) == cp_model.OPTIMAL:
        selected = frozenset(c for c, bit in flags.items() if solver.value(bit))
        result.add(selected)
        plan.model.add_bool_or([~bit if c in selected else bit for c, bit in flags.items()])
    assert status == cp_model.INFEASIBLE
    return result


def expected(need):
    valid = {s for s in subsets(HOURS) if sum(HOURS[c] for c in s) >= need}
    return {s for s in valid if all(s - {code} not in valid for code in s)}


def pin_record(record):
    view = allocate(record)
    record.allocation_pins = {
        a.attempt_id: item.rule.id
        for item in view.progress
        if not item.rule.donor
        for a in item.evidence
    }
    return view


@pytest.mark.parametrize("need", range(10))
def test_every_minimal_choice_of_extra_courses_for_university_residence(need):
    record = passing_record(CURRENT)
    major = {"CS 3305", "CS 3502", "CS 3503", "CS 3410", "CS 4306", "CS 4504", "CS 4850"}
    additional = {"ENGL 1101": 3, "ENGL 1102": 3, "CSE 3801": 2, "BIOL 1107L": 1}
    local = next(
        group for group in subsets(additional) if sum(additional[c] for c in group) == 9 - need
    )
    for row in record.attempts:
        if row.course not in major | local:
            row.origin, row.accepted = "transfer", True
    view = pin_record(record)
    assert view.complete and view.resident == 30 - need
    assert witnesses(record) == expected(need)


@pytest.mark.parametrize(
    "missing,need", [({"ARCH 1000"}, 2), ({"PSYC 1101"}, 3), ({"ARCH 1000", "PSYC 1101"}, 5)]
)
def test_every_minimal_free_elective_combination(missing, need):
    record = passing_record(CURRENT)
    # Fix all other degree slots before removing one or both free electives.
    record.allocation_pins = {"ARCH1000": "free", "PSYC1101": "free"}
    assert pin_record(record).complete
    record.attempts = [row for row in record.attempts if row.course not in missing]
    for code in missing:
        del record.allocation_pins[code.replace(" ", "")]
    assert witnesses(record) == expected(need)
