"""Registration policy §2.13 limits directed study used toward the degree."""

from collections import defaultdict
from typing import TYPE_CHECKING

from ortools.sat.python import cp_model

if TYPE_CHECKING:
    from .allocation import Match


def _charge(model, match: "Match", directed: set[str]):
    """Mirror the applied-hour order: resident major work, then other work.

    Within each tier ordinary credit comes first. Only the directed hours
    actually used against the requirement count against the ten-hour limit.
    """
    major = match.rule.group in {"major", "electives"}
    tiers = {True: ([], []), False: ([], [])}
    for choice in match.choices:
        for row, amount in choice.credit.parts:
            resident = major and row.instruction and row.level >= 3000
            tiers[resident][int(row.id in directed)].append(amount * choice.take)
    if not isinstance(match.pooled, int):
        tiers[False][0].append(match.pooled)
    remaining = match.hours
    charge = []
    for ordinary, special in tiers.values():
        if not special and not ordinary:
            continue
        after = model.new_int_var(0, match.rule.hours, "after_ordinary")
        model.add_max_equality(after, [0, remaining - sum(ordinary)])
        if special:
            charged = model.new_int_var(0, match.rule.hours, "directed_study")
            model.add_min_equality(charged, [after, sum(special)])
            charge.append(charged)
            remaining = after - charged
        else:
            remaining = after
    return sum(charge)


def _limit_free(model, match: "Match", course_hours, budget):
    """Unused excess stays on the transcript. No directed credit can move to a second slot."""
    normal = sum((c.credit.hours - n) * c.take for c, n in course_hours) + match.pooled
    special = sum(n * c.take for c, n in course_hours)
    model.add_min_equality(match.hours, [match.rule.hours, normal + special, normal + budget])
    # Removing any chosen course must reduce the credited total. A four-hour
    # directed study can contribute three, leaving room for two ordinary hours.
    # Equal amounts of ordinary and directed credit have identical effects.
    by_hours = defaultdict(list)
    for choice, n in course_hours:
        by_hours[choice.credit.hours - n, n].append(choice.take)
    without = {}
    for (ordinary, n), flags in by_hours.items():
        if n not in without:
            available = model.new_int_var(-n, 3, "available_directed_credit")
            model.add_min_equality(available, [budget, special - n])
            without[n] = available
        picked = model.new_bool_var("selected_free_amount")
        model.add_max_equality(picked, flags)
        model.add(normal + without[n] < match.hours + ordinary).only_enforce_if(picked)


def limit_directed(model: cp_model.CpModel, matches: dict[str, "Match"], directed: set[str]):
    if not directed:
        return
    charged = {}
    free = {}
    for key, match in matches.items():
        if not any(c.directed for c in match.choices):
            continue
        charged[key] = _charge(model, match, directed)
        if match.rule.group == "free":
            free[key] = charged[key]
    if not charged:
        return
    total = sum(charged.values())
    model.add(total <= 10)
    if not free:
        return
    elective = sum(free.values())
    model.add(elective <= 3)
    for key, used in free.items():
        budget = model.new_int_var(0, 3, "directed_free_limit")
        model.add_min_equality(budget, [3 - elective + used, 10 - total + used])
        match = matches[key]
        _limit_free(model, match, [(c, c.directed) for c in match.choices], budget)
