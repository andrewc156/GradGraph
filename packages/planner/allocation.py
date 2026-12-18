"""One credit-allocation model for posted records and optional future courses."""

from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from .audit_types import Allocation, AuditRequest, Progress
from .catalog import Edition, Rule, upper_cs
from .credits import Credit, credit_options, requirements, waived
from .records import POINTS, Attempt


@dataclass
class Choice:
    credit: Credit
    take: cp_model.IntVar


@dataclass
class Match:
    rule: Rule
    choices: list[Choice]
    hours: cp_model.IntVar
    satisfied: cp_model.IntVar
    exempt: bool


def _match(
    model: cp_model.CpModel,
    req: AuditRequest,
    rule: Rule,
    choices: list[Choice],
    donor: Match | None,
) -> Match:
    used = model.new_int_var(0, rule.hours, rule.id + ".applied")
    met = model.new_bool_var(rule.id + ".met")
    if waived(req, rule):
        model.add(used == 0)
        model.add(met == 1)
        return Match(rule, [], used, met, True)
    if donor:
        donor_hours = sum(x.credit.hours * x.take for x in donor.choices)
        model.add(met == used)
        model.add(donor_hours >= donor.rule.hours + 1).only_enforce_if(met)
        model.add(met <= donor.satisfied)
        for option in donor.choices:
            if any(POINTS.get(row.grade, 2) < POINTS[rule.grade] for row, _ in option.credit.parts):
                model.add(option.take + met <= 1)
        return Match(rule, [], used, met, False)

    amount = sum(c.credit.hours * c.take for c in choices)
    count = sum(c.take for c in choices)
    model.add_min_equality(used, [rule.hours, amount])
    model.add(used == rule.hours).only_enforce_if(met)
    if rule.operator in {"course", "any_of"}:
        model.add(count <= 1)
    if rule.operator == "credits_from":
        for choice in choices:
            model.add(amount - choice.credit.hours < rule.hours).only_enforce_if(choice.take)
    if rule.count:
        model.add(count <= rule.count)
        model.add(count == rule.count).only_enforce_if(met)
    if rule.min_cs:
        cs = sum(c.credit.hours * c.take for c in choices if upper_cs(c.credit.code))
        model.add(cs >= rule.min_cs).only_enforce_if(met)
        if rule.max_other is not None:
            model.add(amount - cs <= rule.max_other)
    if rule.operator == "sequence":
        by_code = defaultdict(list)
        for c in choices:
            by_code[c.credit.code].append(c.take)
        selectors = []
        for i, bundle in enumerate(rule.bundles):
            if not by_code.keys() & set(bundle):
                continue
            selector = model.new_bool_var(f"{rule.id}.option{i}")
            selectors.append((selector, bundle))
            model.add(count == len(bundle)).only_enforce_if([selector, met])
        model.add(sum(s for s, _ in selectors) <= 1)
        for code, variables in by_code.items():
            model.add(sum(variables) <= sum(s for s, bundle in selectors if code in bundle))
    return Match(rule, choices, used, met, False)


class AllocationModel:
    def __init__(
        self,
        model: cp_model.CpModel,
        req: AuditRequest,
        edition: Edition,
        rows: list[Attempt],
        optional: dict[str, cp_model.IntVar] | None = None,
        require_all: bool = False,
    ):
        self.rules = requirements(req, edition)
        self.matches: dict[str, Match] = {}
        optional = optional or {}
        options = list(credit_options(rows, edition, req))
        uses = defaultdict(list)
        sources = defaultdict(lambda: defaultdict(list))
        by_code = defaultdict(list)
        pins = defaultdict(list)
        self.consumed = defaultdict(list)
        self.selected = []
        self.major = []
        self.available_hours = sum(row.credits for row in rows)
        for rule in sorted(self.rules, key=lambda r: r.donor is not None):
            choices = []
            resident = []
            if not rule.donor and not waived(req, rule):
                for i, credit in enumerate(options):
                    if not credit.eligible(rule, req):
                        continue
                    take = model.new_bool_var(f"{rule.id}_{i}")
                    choices.append(Choice(credit, take))
                    uses[i].append(take)
                    by_code[credit.identity].append(take)
                    self.selected.append(credit.hours * take)
                    for row in credit.inputs:
                        self.consumed[row.id].append(take)
                        sources[row.key][credit.route].append(take)
                        if row.id in optional:
                            model.add(take <= optional[row.id])
                        if req.allocation_pins.get(row.id) == rule.id:
                            pins[row.id].append(take)
                    for row, hours in credit.parts:
                        if (
                            row.level >= 3000
                            and row.instruction
                            and rule.group in {"major", "electives"}
                        ):
                            resident.append(hours * take)
            if resident:
                credited = model.new_int_var(0, rule.hours, rule.id + ".resident")
                model.add_min_equality(credited, [rule.hours, sum(resident)])
                self.major.append(credited)
            donor = self.matches[rule.donor] if rule.donor else None
            match = _match(model, req, rule, choices, donor)
            self.matches[rule.id] = match
            if require_all:
                model.add(match.satisfied == 1)

        for variables in uses.values():
            model.add_at_most_one(variables)
        for variables in by_code.values():
            model.add_at_most_one(variables)
        for left, right in edition.exclusions:
            model.add_at_most_one(by_code[left] + by_code[right])
        for key, routes in sources.items():
            if len(routes) <= 1:
                continue
            active = []
            for route, variables in routes.items():
                flag = model.new_bool_var(f"route_{key}_{route}")
                model.add_max_equality(flag, variables)
                active.append(flag)
            model.add_at_most_one(active)
        for item in req.allocation_pins:
            model.add(sum(pins[item]) >= 1)
        self.applied = sum(m.hours for m in self.matches.values())
        self.met = sum(m.satisfied for m in self.matches.values())
        self.specific = sum(m.hours for m in self.matches.values() if m.rule.group != "free")
        self.raw = sum(self.selected)

    def maximize(self, model: cp_model.CpModel):
        total = (self.applied * (len(self.rules) + 1) + self.met) * 121 + self.specific
        earned = model.new_int_var(0, 21, "major.residence")
        model.add_min_equality(earned, [21, sum(self.major)])
        # Each multiplier exceeds the entire range of the less important objective.
        model.maximize((total * 22 + earned) * (self.available_hours + 1) - self.raw)

    def read(self, solver: cp_model.CpSolver) -> list[Progress]:
        ledger = defaultdict(list)
        carry = {
            r.donor: r for r in self.rules if r.donor and solver.value(self.matches[r.id].hours)
        }
        for rid, match in self.matches.items():
            room = solver.value(match.hours)
            choices = match.choices
            if match.rule.group in {"major", "electives"}:
                choices = sorted(
                    choices,
                    key=lambda choice: all(
                        row.instruction and row.level >= 3000 for row, _ in choice.credit.parts
                    ),
                    reverse=True,
                )
            for option in choices:
                if not solver.value(option.take):
                    continue
                for row, amount in option.credit.parts:
                    take = min(room, amount)
                    base = {
                        "attempt_id": row.id,
                        "course": row.course,
                        "applied_as": option.credit.code,
                        "substitution": option.credit.substitution,
                    }
                    if take:
                        ledger[rid].append(
                            Allocation(
                                **base,
                                rule_id=rid,
                                hours=take,
                                reason=match.rule.title,
                                authorization=option.credit.authorization,
                            )
                        )
                        room -= take
                    if take < amount and rid in carry:
                        receiving = carry.pop(rid)
                        ledger[receiving.id].append(
                            Allocation(
                                **base,
                                rule_id=receiving.id,
                                hours=1,
                                reason=f"One surplus credit from {rid}",
                                authorization=receiving.source_id,
                            )
                        )
        progress = []
        for rule in self.rules:
            match = self.matches[rule.id]
            applied = solver.value(match.hours)
            met = bool(solver.value(match.satisfied))
            progress.append(
                Progress(
                    rule=rule,
                    state="waived" if match.exempt else "met" if met else "unmet",
                    applied=applied,
                    missing=0 if match.exempt else rule.hours - applied,
                    evidence=ledger[rule.id],
                    issues=[],
                )
            )
        return progress
