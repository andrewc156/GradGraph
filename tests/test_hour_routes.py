"""Complete placement enumeration for total-credit and standing prerequisites."""

from dataclasses import replace
from itertools import product

import pytest
from ortools.sat.python import cp_model

from packages.planner.domain import domain
from packages.planner.enrollment import Predicate
from packages.planner.predicates import EnrollmentModel
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest

# First two courses are required. An optional course needs a demonstrable
# effect on a later registration. ENGL 1101 repeats accepted transfer credit.
CODES = ["HIST 3304", "IT 4493", "ENGL 1101", "HIST 2111", "MATH 1190"]
TERMS = range(3)


def enumerate_placements(rules, grade):
    def allowed(times):
        for i, (basis, minimum) in enumerate(rules):
            earlier = {j for j, t in enumerate(times) if 0 <= t < times[i]}
            total = 3  # resident ENGL 1102
            if basis == "earned" or (2 in earlier and grade in {"B", "A"}):
                total += 3
            if 3 in earlier:
                total += 3
            if 4 in earlier:
                total += 4
            if 1 - i in earlier:
                total += 3
            if total < minimum:
                return False
        return True

    return {
        t
        for t in product(TERMS, TERMS, *([range(-1, 3)] * 3))
        if allowed(t)
        and all(not allowed(t[:i] + (-1,) + t[i + 1 :]) for i in range(2, len(t)) if t[i] >= 0)
    }


def solve_placements(rules, grade):
    base = [
        Attempt(
            id="external",
            course="ENGL 1101",
            term="Fall 2026",
            origin="transfer",
            grade="B",
            accepted=True,
            credits=3,
        ),
        Attempt(id="resident", course="ENGL 1102", term="Spring 2027", grade="A", credits=3),
    ]
    req = PlanRequest(
        record={"attempts": base, "as_of": "Spring 2027"},
        settings={
            "start": "Fall 2027",
            "terms": 3,
            "requested": ["ENGL 1101"],
            "grades": {"ENGL 1101": grade},
        },
    )
    data = domain(req)
    by_code = {o.code: o for o in data.options}
    options = []
    for i, code in enumerate(CODES):
        option = by_code[code]
        rule = (
            Predicate(operator=rules[i][0], hours=rules[i][1])
            if i < 2
            else Predicate(operator="all_of")
        )
        options.append(replace(option, entry=option.entry.model_copy(update={"rule": rule})))
    model = cp_model.CpModel()
    placements = {opt.row.id: {t: model.new_bool_var(opt.code) for t in TERMS} for opt in options}
    enrollment = EnrollmentModel(model, req, replace(data, options=options), placements)
    for i, (key, row) in enumerate(placements.items()):
        if i < 2:
            model.add_exactly_one(row.values())
        else:
            model.add_at_most_one(row.values())
            model.add(sum(row.values()) <= sum(enrollment.support[key]))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    found = set()
    while (status := solver.solve(model)) == cp_model.OPTIMAL:
        schedule = tuple(
            next((t for t, bit in row.items() if solver.value(bit)), -1)
            for row in placements.values()
        )
        assert schedule not in found
        found.add(schedule)
        model.add_bool_or(
            [
                bit if not solver.value(bit) else ~bit
                for row in placements.values()
                for bit in row.values()
            ]
        )
    assert status == cp_model.INFEASIBLE
    return found


@pytest.mark.parametrize("grade", ["A", "B", "C", "F"])
@pytest.mark.parametrize(
    "rules",
    [
        (("earned", 6), ("standing", 3)),
        (("earned", 9), ("standing", 9)),
        (("standing", 8), ("earned", 13)),
        (("earned", 10), ("earned", 10)),
        (("standing", 10), ("standing", 11)),
        (("earned", 14), ("standing", 14)),
    ],
)
def test_every_legal_placement_and_only_those_placements(rules, grade):
    expected = enumerate_placements(rules, grade)
    actual = solve_placements(rules, grade)
    assert actual == expected
