"""A time limit in a later optimization stage cannot discard a better plan already found."""

from dataclasses import replace
from time import perf_counter

from ortools.sat.python import cp_model

from fixtures.transcripts import passing_record
from packages.planner import optimize
from packages.planner.catalog import CURRENT
from packages.planner.domain import domain
from packages.planner.model import PlanningModel
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import _read


def test_a_later_incumbent_cannot_increase_unverified_course_count(monkeypatch):
    record = passing_record(CURRENT)
    record.attempts = [row for row in record.attempts if row.course != "PSYC 1101"]
    record.allocation_pins = {"ARCH1000": "free"}
    request = PlanRequest(
        record=record,
        settings={"start": "Fall 2030", "terms": 1, "cap": 3},
        snapshot={"sections": [], "source": "Synthetic", "snapshot_date": "2026-12-17"},
    )
    pool = domain(request)
    options = [o for o in pool.options if o.code in {"HIST 3378", "CSE 1101", "CSE 1101L"}]
    plan = PlanningModel(request, replace(pool, options=options))
    assert len(options) == 3
    # Both choices are legal. Stop the last stage after CP-SAT finds the
    # suggested two-course option, before it discovers the one-course plan.
    native = optimize._solver
    search_log = []

    def run(seed, remaining):
        solver = native(seed, remaining)
        solver.parameters.cp_model_presolve = False
        solver.parameters.linearization_level = 0
        solve = solver.solve

        def stage(model):
            target = set(model.proto.objective.vars)
            final = target == {x.index for x in plan.sections.uncertain}
            model.clear_hints()
            for o in options:
                flag = plan.selected[o.row.id]
                model.add_hint(
                    flag, int(o.code.startswith("CSE") if final else o.code == "HIST 3378")
                )
            solver.parameters.stop_after_first_solution = final
            status = solve(model)
            search_log.append(
                (
                    status,
                    solver.value(plan.objectives["uncertain_courses"]),
                    solver.best_objective_bound,
                )
            )
            return status

        solver.solve = stage
        return solver

    monkeypatch.setattr(optimize, "_solver", run)
    result = optimize.optimize(plan, perf_counter() + 3)
    assert search_log[-1][0:2] == (cp_model.FEASIBLE, 2)
    assert search_log[:-1] and all(n == 1 for _, n, _ in search_log[:-1])
    assert result.status == "feasible"
    witness = _read(plan, result)
    assert not check_plan(request, witness.model_dump(mode="json"))
    assert [a.attempt.course for a in witness.assignments] == ["HIST 3378"]
    assert witness.objectives[-2].value == 1
    assert witness.objectives[-2].bound == search_log[-1][2]
