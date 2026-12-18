"""Compare CP GPA eligibility with explicit, time-ordered quality points."""

from dataclasses import replace
from itertools import product

import pytest
from ortools.sat.python import cp_model

from packages.planner.domain import domain
from packages.planner.enrollment import enrollment_check
from packages.planner.prior_gpa import add_prior_gpa
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest

TERMS = ("Fall 2030", "Spring 2031", "Summer 2031")
SEMINAR = "CS 4493"
COURSES = (SEMINAR, "ENGL 1102", "POLS 1101", "HIST 2112")
POINTS = {"A": 4, "B": 3, "C": 2, "D": 1, "F": 0}


def row(key, code, grade, term="Fall 2029", **kw):
    return Attempt(id=key, course=code, grade=grade, term=term, credits=3, **kw)


def request(basis, retry, extra):
    external = {"accepted": True, "origin": "transfer"}
    grades = [
        row("a", "ENGL 1101", "A"),
        row("b", "ENGL 1102", "C"),
        row("c", "HIST 2111", "F"),
        row("d", "PSYC 1101", "D"),
        row("e", "HIST 2111", "A", "Spring 2030", **external),
        row("f", "PSYC 1101", "A", TERMS[0], status="in_progress", **external),
    ]
    for code in ("HIST 1111", "HIST 1112", "SOCI 1101")[:extra]:
        grades.append(row(code.replace(" ", ""), code, "A"))
    decision = Approval(
        kind="permission",
        courses=[SEMINAR],
        gpa_basis=basis,
        evidence="Synthetic department clearance",
        status="documented",
    )
    return PlanRequest(
        record={"attempts": grades, "approvals": [decision], "as_of": "Spring 2030"},
        settings={
            "start": TERMS[0],
            "terms": 3,
            "requested": [*COURSES],
            "grades": {"ENGL 1102": retry, "POLS 1101": "A", "HIST 2112": "B"},
        },
    )


def qualifies(places, basis, retry, extra):
    term = places[0]
    earlier = {i for i, t in enumerate(places) if 0 <= t < term}
    # All three credits. The F drops after any new KSU enrollment. The D
    # drops only after a new KSU enrollment strictly after the second transfer.
    cumulative = [4, 2, 0, 1] + [4] * extra
    institutional = [4, max(2, POINTS[retry]) if 1 in earlier else 2] + [4] * extra
    if not earlier:
        institutional.append(0)
    if not any(places[i] > 0 for i in earlier):
        institutional.append(1)
    for i in earlier:
        value = (None, POINTS[retry], 4, 3)[i]
        cumulative.append(value)
        if i != 1:
            institutional.append(value)
    return (basis == "cumulative" or sum(institutional) >= 3 * len(institutional)) and (
        basis == "institutional" or sum(cumulative) >= 3 * len(cumulative)
    )


@pytest.mark.parametrize("basis", ["institutional", "cumulative", None])
@pytest.mark.parametrize("retry", ["A", "B", "C", "F"])
@pytest.mark.parametrize("extra", [0, 3])
def test_two_external_repeats_change_on_distinct_enrollment_dates(basis, retry, extra):
    req = request(basis, retry, extra)
    data = domain(req)
    generated = {o.code: o for o in data.options if o.code in COURSES and not o.fixed}
    fixed = [o for o in data.options if o.fixed]
    assert len(fixed) == 1 and fixed[0].row.id == "f"
    chosen = [generated[c] for c in COURSES]
    data = replace(data, options=[*fixed, *chosen])
    model = cp_model.CpModel()
    placements = {}
    for i, o in enumerate(chosen):
        bits = {t: model.new_bool_var(o.row.id) for t in range(3)}
        placements[o.row.id] = bits
        if i == 0:
            model.add_exactly_one(bits.values())
        else:
            model.add_at_most_one(bits.values())
    add_prior_gpa(model, req, data, placements)

    schedules = set()

    class Collect(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(self):
            schedules.add(
                tuple(
                    next((t for t, x in bits.items() if self.value(x)), -1)
                    for bits in placements.values()
                )
            )

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.enumerate_all_solutions = True
    assert solver.solve(model, Collect()) in {cp_model.OPTIMAL, cp_model.INFEASIBLE}

    for schedule in product(range(3), *([range(-1, 3)] * 3)):
        before = [
            *data.earlier,
            fixed[0].row,
            *(
                opt.row.model_copy(update={"term": TERMS[i]})
                for i, opt in zip(schedule, chosen, strict=True)
                if i >= 0
            ),
        ]
        eligible = qualifies(schedule, basis, retry, extra)
        checked = enrollment_check(SEMINAR, TERMS[schedule[0]], before, req.record.approvals)
        assert checked.qualified == eligible, (schedule, checked)
        assert (schedule in schedules) == eligible, schedule
