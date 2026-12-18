"""Lower bounds from disjoint degree credits, commitments and residency."""

from ortools.sat.python import cp_model

from .allocation import Match
from .model import PlanningModel


def _smallest(match: Match, donor: bool) -> int:
    """Minimum raw hours before capping credit at the rule's applied hours."""
    rule = match.rule
    floor = rule.hours + int(donor)
    if rule.operator in {"course", "any_of"}:
        sizes = (c.credit.hours for c in match.choices if c.credit.hours >= floor)
        return min(sizes, default=floor)
    if rule.operator == "sequence" and rule.lab_route is None:
        # A selector requires each listed course exactly once. Two four-hour
        # labs still require eight even if the surplus carryover is waived.
        least = {}
        for c in match.choices:
            item = c.credit
            least[item.code] = min(least.get(item.code, item.hours), item.hours)
        bundles = (
            sum(least[code] for code in bundle)
            for bundle in rule.bundles
            if all(code in least for code in bundle)
        )
        return max(floor, min(bundles, default=floor))
    return floor


def _required(instance: PlanningModel) -> dict[str, int]:
    matches = instance.allocation.matches
    donors = {m.rule.donor for m in matches.values() if not m.exempt}
    return {
        key: _smallest(m, key in donors)
        for key, m in matches.items()
        if not m.exempt and not m.rule.donor
    }


def minimum_workload(instance: PlanningModel) -> int:
    """Commitments consume load once. Only their surviving credit reduces the deficit."""
    fixed = sum(o.row.credits for o in instance.data.options if o.fixed)
    baseline = {r.id: r for r in instance.data.baseline().values()}
    allocation = instance.allocation
    required = _required(instance)
    usable = set()
    deficits = 0
    for key, minimum in required.items():
        # Optimistically allow the same past course in each individual rule.
        # In the combined bound, still count each input only once.
        prior = {
            row.id
            for c in allocation.matches[key].choices
            for row, _ in c.credit.parts
            if row.id in baseline
        }
        deficits += max(0, minimum - sum(baseline[key].credits for key in prior))
        usable.update(prior)
    major = {key for parts in allocation.resident_parts.values() for key, _ in parts}
    return fixed + max(
        deficits,
        sum(required.values()) - sum(baseline[key].credits for key in usable),
        120 - sum(row.credits for row in baseline.values()),
        39 - sum(row.credits for row in baseline.values() if row.level >= 3000),
        30 - sum(row.credits for row in baseline.values() if row.instruction),
        21 - sum(baseline[key].credits for key in major & baseline.keys()),
    )


def tighten_exact_hours(model: cp_model.CpModel, instance: PlanningModel, enrolled_hours: int):
    """Only after fixing the load. Equality forces every available credit into a rule."""
    fixed = {o.row.id: o.row.credits for o in instance.data.options if o.fixed}
    prior = sum(row.credits for row in instance.data.baseline().values())
    required = _required(instance)
    if prior + enrolled_hours - sum(fixed.values()) != sum(required.values()):
        return
    allocation = instance.allocation
    for key, minimum in required.items():
        match = allocation.matches[key]
        hours = sum(choice.credit.hours * choice.take for choice in match.choices)
        model.add(hours + match.pooled == minimum)
    if instance.bound:
        model.add(sum(m.pooled for m in allocation.matches.values()) == sum(instance.bound.hours))
    for key, selected in instance.selected.items():
        # A commitment can consume workload without giving degree credit.
        # A substitution can split an input among several requirements.
        if key not in fixed:
            model.add(selected <= sum(allocation.consumed[key]))
