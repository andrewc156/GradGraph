"""Bounded lexicographic search. A witness at a mathematical lower bound is optimal."""

from dataclasses import dataclass, field
from time import perf_counter

from ortools.sat.python import cp_model

from .credit_bound import minimum_workload, tighten_exact_hours
from .model import PlanningModel
from .outcome import ObjectiveResult, Status
from .scenario import credit_limit


@dataclass
class Search:
    status: Status
    solver: cp_model.CpSolver | None = None
    stages: list[ObjectiveResult] = field(default_factory=list)
    unfinished_bound: float | None = None
    named: cp_model.CpSolver | None = None

    @property
    def vector(self) -> tuple[int, ...]:
        return tuple(stage.value for stage in self.stages)


def _solver(seed: int, seconds: float) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    solver.parameters.max_time_in_seconds = seconds
    return solver


def _floor(instance: PlanningModel) -> dict[str, int]:
    prefs = instance.request.settings
    due = prefs.calendar.index(prefs.deadline) + 1 if prefs.deadline else prefs.terms
    capacity = [credit_limit(instance.request, term) for term in prefs.calendar[:due]]
    fixed = [
        (prefs.calendar.index(o.row.term) + 1, o.row.credits)
        for o in instance.data.options
        if o.fixed
    ]
    minimum = minimum_workload(instance)
    first = next((i for i in range(due + 1) if sum(capacity[:i]) >= minimum), due + 1)
    first = max(
        [first, *[i for i, _ in fixed], *[prefs.calendar.index(t) + 1 for t in prefs.pins.values()]]
    )
    bound = due if prefs.objective == "balanced" else first
    peak = next((n for n in range(31) if sum(min(c, n) for c in capacity[:bound]) >= minimum), 31)
    bounds = {"finish": first, "enrolled_hours": minimum, "peak": peak}
    if prefs.objective == "trips" and not instance.request.snapshot:
        bounds["untimed_hours"] = minimum
    return bounds


def _seed(instance: PlanningModel, floors: dict[str, int], seconds: float) -> Search:
    """Try the arithmetic bounds for the leading goals, allowing uncertain courses."""
    prefs = instance.request.settings
    if prefs.fixed or prefs.flexible or instance.request.snapshot or seconds < 0.1:
        return Search("timeout")
    probe = instance.model.clone()
    if instance.bound:
        probe.add(instance.bound.used == 0)
    objectives = instance.objectives
    prefix = []
    for name, expr in objectives.items():
        if name == "uncertain_courses":
            break
        lower = floors.get(name, 0)
        probe.add(expr == lower)
        prefix.append(ObjectiveResult(metric=name, value=lower, bound=lower, proven=True))
    tighten_exact_hours(probe, instance, floors["enrolled_hours"])
    # Each repeat contributes to a term load of at most 30. One fewer
    # uncertain course must outweigh every possible change in repeated hours.
    probe.minimize(
        cp_model.LinearExpr.weighted_sum(
            [objectives["uncertain_courses"], objectives["repeated_hours"]],
            [30 * prefs.terms + 1, 1],
        )
    )
    trial = _solver(prefs.seed, min(1.4, seconds / 2))
    if trial.solve(probe) not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return Search("timeout")
    # Only values at arithmetic lower bounds transfer from a restricted
    # search. Leave both tie breaks to the unrestricted proof.
    for stage in prefix:
        instance.model.add(objectives[stage.metric] == stage.value)
    tighten_exact_hours(instance.model, instance, floors["enrolled_hours"])
    return Search("feasible", trial, prefix, named=trial if instance.bound else None)


def _bound(name: str, floors: dict[str, int], instance: PlanningModel, witness) -> int:
    if name != "peak":
        return floors.get(name, 0)
    # When a previous stage has given us a plan, finish and hours are
    # already fixed. A later finish can invalidate the trial's peak bound.
    finish = witness.value(instance.finish)
    hours = witness.value(instance.objectives["enrolled_hours"])
    return (hours + finish - 1) // finish if finish else 0


def optimize(instance: PlanningModel, stop: float) -> Search:
    model, prefs = instance.model, instance.request.settings
    left = stop - perf_counter()
    if left <= 0:
        return Search("timeout")
    # A conditional peak bound is valid only at the earliest possible finish, unless peak goes first.
    floors = _floor(instance)
    if floors["finish"] > prefs.terms or floors["peak"] > 30:
        return Search("infeasible")
    model.add(instance.finish >= floors["finish"])
    model.add(instance.objectives["enrolled_hours"] >= floors["enrolled_hours"])
    if prefs.objective == "balanced":
        model.add(instance.peak >= floors["peak"])
    best = _seed(instance, floors, left)
    metrics = list(instance.objectives.items())
    start = len(best.stages)
    for i, (name, expr) in enumerate(metrics[start:], start):
        if best.solver:
            lower = _bound(name, floors, instance, best.solver)
            if best.solver.value(expr) == lower:
                best.stages.append(
                    ObjectiveResult(metric=name, value=lower, bound=lower, proven=True)
                )
                model.add(expr == lower)
                continue
        if isinstance(expr, int):
            best.stages.append(ObjectiveResult(metric=name, value=expr, bound=expr, proven=True))
            continue
        left = stop - perf_counter()
        if left <= 0:
            break
        model.minimize(expr)
        solver = _solver(prefs.seed, left)
        status = solver.solve(model)
        if status == cp_model.INFEASIBLE:
            return Search("infeasible" if not best.solver else "error")
        if status == cp_model.MODEL_INVALID:
            return Search("error")
        if status == cp_model.UNKNOWN:
            best.unfinished_bound = max(0, solver.best_objective_bound)
            break
        if (
            instance.bound
            and not solver.value(instance.bound.used)
            and (best.named is None or _cost(instance, solver) < _cost(instance, best.named))
        ):
            best.named = solver
        # A new search can time out with a worse solution than the previous
        # stage. Preserve the best complete vector even when a hint is ignored.
        if best.solver is None or tuple(solver.value(x) for _, x in metrics[i:]) <= tuple(
            best.solver.value(x) for _, x in metrics[i:]
        ):
            best.solver = solver
        value = best.solver.value(expr)
        best.status = "feasible"
        best.stages.append(
            ObjectiveResult(
                metric=name,
                value=value,
                bound=solver.best_objective_bound,
                proven=status == cp_model.OPTIMAL,
            )
        )
        if status != cp_model.OPTIMAL:
            break
        model.add(expr == value)
        model.clear_hints()
        for variables in instance.placements.values():
            for x in variables.values():
                model.add_hint(x, best.solver.value(x))
    else:
        best.status = "optimal"
    if best.solver:
        for j, (name, expr) in enumerate(metrics[len(best.stages) :]):
            best.stages.append(
                ObjectiveResult(
                    metric=name,
                    value=best.solver.value(expr),
                    bound=(best.unfinished_bound or 0) if j == 0 else 0,
                    proven=False,
                )
            )
    return best


def _cost(instance, solver):
    return tuple(solver.value(expr) for expr in instance.objectives.values())


def concrete(instance: PlanningModel, search: Search, solver: cp_model.CpSolver) -> Search:
    """A bound remains valid through the first objective that misses the proved prefix."""
    matched = True
    stages = []
    for index, (name, expr) in enumerate(instance.objectives.items()):
        value = solver.value(expr)
        proof = search.stages[index] if matched and index < len(search.stages) else None
        bound = proof.bound if proof else 0
        matched = bool(proof and proof.proven and proof.value == value)
        stages.append(ObjectiveResult(metric=name, value=value, bound=bound, proven=matched))
    return Search("optimal" if matched else "feasible", solver, stages)


def realize(instance: PlanningModel, search: Search, stop: float) -> bool:
    """Require a named witness for every stage we claim to have proved."""
    if not instance.bound or search.status in {"infeasible", "error"}:
        return True
    if search.solver and not search.solver.value(instance.bound.used):
        return True
    if (
        search.named
        and search.status == "optimal"
        and _cost(instance, search.named) == search.vector
    ):
        search.solver = search.named
        return True
    if stop <= perf_counter():
        return False
    exact = instance.model.clone()
    exact.clear_objective()
    exact.clear_hints()
    exact.add(instance.bound.used == 0)
    if not search.stages:
        exact.minimize(next(iter(instance.objectives.values())))
    for stage in search.stages:
        if not stage.proven:
            exact.minimize(instance.objectives[stage.metric])
            break
        exact.add(instance.objectives[stage.metric] == stage.value)
    # Only the proven prefix constrains a time-limited incumbent. A witness
    # from this restricted model cannot certify a later stage of the full one.
    solver = _solver(instance.request.settings.seed, max(0.001, stop - perf_counter()))
    if solver.solve(exact) not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
        return False
    if search.named and _cost(instance, search.named) < _cost(instance, solver):
        solver = search.named
    witness = concrete(instance, search, solver)
    search.status, search.stages, search.solver = witness.status, witness.stages, solver
    return True


def conflict_set(instance: PlanningModel, seconds: float) -> list[str]:
    if seconds <= 0:
        return []
    diagnostic = PlanningModel(instance.request, instance.data, explain=True, pool=instance.pool)
    solver = _solver(instance.request.settings.seed, seconds)
    if solver.solve(diagnostic.model) != cp_model.INFEASIBLE:
        return []
    return [
        diagnostic.labels[i]
        for i in solver.sufficient_assumptions_for_infeasibility()
        if i in diagnostic.labels
    ]
