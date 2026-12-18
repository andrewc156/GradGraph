"""A lower bound for the full search, with no anonymous hours in returned plans."""

from collections import defaultdict
from dataclasses import dataclass, replace

from ortools.sat.python import cp_model

from .catalog import upper_cs
from .directory import directed_study
from .domain import Domain
from .enrollment import PAIRS
from .offerings import forecast_terms
from .scenario import PlanRequest


@dataclass
class Bound:
    hours: list[int | cp_model.LinearExpr]
    uncertain: list[cp_model.IntVar]
    used: cp_model.IntVar


@dataclass
class Electives:
    forecast: dict[int, set[str]]

    def bound(self, model: cp_model.CpModel, request: PlanRequest, end: int) -> Bound:
        """Relax course identities, permission and timing. Keep credit sizes and caps."""
        prefs = request.settings
        loads, uncertain = [], []
        for t, term in enumerate(prefs.calendar):
            hours = []
            if t < end and term not in prefs.strict_terms:
                for size, listed in self.forecast.items():
                    if term not in listed and not prefs.allow_unknown:
                        continue
                    count = model.new_int_var(0, 30 // size, "possible_electives")
                    hours.append(size * count)
                    if term not in listed:
                        uncertain.append(count)
            loads.append(sum(hours))
        used = model.new_bool_var("uses_elective_bound")
        model.add(sum(loads) > 0).only_enforce_if(used)
        model.add(sum(loads) == 0).only_enforce_if(~used)
        return Bound(loads, uncertain, used)


def project(req: PlanRequest, data: Domain) -> tuple[Domain, Electives | None]:
    """Keep every named use and its transitive prerequisite alternatives.

    Only the remaining open electives can enter the optimistic bound. Retaining
    a few ordinary courses of each size helps realize the bound directly.
    """
    record, prefs = req.record, req.settings
    keep = {
        *PAIRS,
        *prefs.requested,
        *prefs.pins,
        *prefs.grades,
        *prefs.excluded,
        *prefs.section_locks,
        *(row.course for row in record.attempts),
        *(row.course for row in prefs.assume_offered),
        *(row.course for row in prefs.forbidden),
    }
    for decision in record.approvals:
        keep.update(decision.courses)
        keep.update(decision.substitutes_for)
    if req.snapshot:
        for section in req.snapshot.sections:
            keep.add(section.course)
            keep.update(section.links)
    for rule in data.degree.requirements(record.branch):
        keep.update(rule.candidates)

    needs = defaultdict(set)
    ordinary = defaultdict(list)
    calendar = set(prefs.calendar)
    for option in data.options:
        code = option.code
        entry = option.entry
        if option.fixed or upper_cs(code) or directed_study(option.row):
            keep.add(code)
        rule = entry.enrollment_rule
        needs[code].update(leaf.course for leaf in rule.leaves() if leaf.course)
        if (
            code not in keep
            and entry.coverage == "current"
            and not entry.permission
            and not entry.gpa
            and rule.operator == "all_of"
            and not rule.children
        ):
            listed = forecast_terms(code) & calendar
            ordinary[option.row.credits, option.row.level >= 3000].append((-len(listed), code))
    for choices in ordinary.values():
        keep.update(code for _, code in sorted(choices)[:5])
    pending = list(keep)
    while pending:
        code = pending.pop()
        for other in needs.get(code, ()):
            if other not in keep:
                pending.append(other)
                keep.add(other)

    named = []
    forecast = defaultdict(set)
    for option in data.options:
        if option.code in keep:
            named.append(option)
        else:
            forecast[option.row.credits].update(forecast_terms(option.code))
    if not forecast:
        return data, None
    return replace(data, options=named), Electives(dict(sorted(forecast.items())))
