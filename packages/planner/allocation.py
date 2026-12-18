"""One credit-allocation model for posted records and optional future courses."""

from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from .audit_types import Allocation, AuditRequest, Progress
from .catalog import Edition, Rule, upper_cs
from .credits import Credit, credit_options, progression_approval, requirements, waiver_approval
from .directed import limit_directed
from .directory import directed_study
from .records import Attempt


@dataclass
class Choice:
    credit: Credit
    take: cp_model.IntVar
    directed: int = 0


@dataclass
class Match:
    rule: Rule
    choices: list[Choice]
    hours: cp_model.IntVar
    satisfied: cp_model.IntVar
    exempt: bool
    pooled: cp_model.IntVar | int = 0


def _match(
    model: cp_model.CpModel,
    req: AuditRequest,
    rule: Rule,
    choices: list[Choice],
    donor: Match | None,
    pool: bool,
) -> Match:
    used = model.new_int_var(0, rule.hours, rule.id + ".applied")
    met = model.new_bool_var(rule.id + ".met")
    if waiver_approval(req, rule):
        model.add(used == 0)
        model.add(met == 1)
        return Match(rule, [], used, met, True)
    if donor:
        donor_hours = sum(x.credit.hours * x.take for x in donor.choices)
        model.add(met == used)
        model.add(donor_hours >= donor.rule.hours + 1).only_enforce_if(met)
        model.add(met <= donor.satisfied)
        model.add(met <= sum(c.take for c in donor.choices if c.credit.carries(rule)))
        return Match(rule, [], used, met, False)

    pooled = (
        model.new_int_var(0, rule.hours, "possible_free_credit")
        if pool and rule.group == "free"
        else 0
    )
    amount = sum(c.credit.hours * c.take for c in choices) + pooled
    count = sum(c.take for c in choices)
    limited = rule.group == "free" and any(c.directed for c in choices)
    if not limited:
        model.add_min_equality(used, [rule.hours, amount])
    model.add(used == rule.hours).only_enforce_if(met)
    if rule.operator in {"course", "any_of"}:
        model.add(count <= 1)
    if rule.operator == "credits_from" and not limited:
        by_hours = defaultdict(list)
        for choice in choices:
            by_hours[choice.credit.hours].append(choice.take)
        for hours, flags in by_hours.items():
            picked = model.new_bool_var("selected_amount")
            model.add_max_equality(picked, flags)
            model.add(amount < rule.hours + hours).only_enforce_if(picked)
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
        if rule.lab_route:
            # Keep the catalog's two lists separate. Materializing every triple
            # of additional labs would produce thousands of equivalent choices.
            for first in rule.lab_route.four_hour:
                labs = set(rule.lab_route.one_hour) - set(first)
                if not by_code.keys() & labs:
                    continue
                selector = model.new_bool_var(rule.id + ".additional_labs")
                selectors.append((selector, labs | set(first)))
                extra = sum(v for code in sorted(labs) for v in by_code.get(code, []))
                model.add(extra <= 3).only_enforce_if(selector)
                model.add(count == len(first) + 3).only_enforce_if([selector, met])
        model.add(sum(s for s, _ in selectors) <= 1)
        for code, variables in by_code.items():
            model.add(sum(variables) <= sum(s for s, bundle in selectors if code in bundle))
    return Match(rule, choices, used, met, False, pooled)


class AllocationModel:
    def __init__(
        self,
        model: cp_model.CpModel,
        req: AuditRequest,
        edition: Edition,
        rows: list[Attempt],
        optional: dict[str, cp_model.IntVar] | None = None,
        require_all: bool = False,
        bound=None,
    ):
        self.request = req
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
        self.major = {}
        self.resident_parts = {}
        self.available_hours = sum(row.credits for row in rows)
        self.directed = {row.id for row in rows if directed_study(row)}
        study_hours = [
            sum(n for row, n in credit.parts if row.id in self.directed) for credit in options
        ]
        for rule in sorted(self.rules, key=lambda r: r.donor is not None):
            choices = []
            resident = []
            if not rule.donor and not waiver_approval(req, rule):
                for i, credit in enumerate(options):
                    if not credit.eligible(rule, req):
                        continue
                    take = model.new_bool_var(f"{rule.id}_{i}")
                    choices.append(Choice(credit, take, study_hours[i]))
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
                            resident.append((row.id, hours * take))
            if resident:
                credited = model.new_int_var(0, rule.hours, rule.id + ".resident")
                model.add_min_equality(credited, [rule.hours, sum(h for _, h in resident)])
                self.major[rule.id] = credited
                self.resident_parts[rule.id] = resident
            donor = self.matches[rule.donor] if rule.donor else None
            match = _match(model, req, rule, choices, donor, bound is not None)
            self.matches[rule.id] = match
            if require_all:
                model.add(match.satisfied == 1)

        if bound is not None:
            model.add(sum(m.pooled for m in self.matches.values()) <= sum(bound.hours))
        limit_directed(model, self.matches, self.directed)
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

    def major_without(self, model: cp_model.CpModel, attempt: str):
        """Reapply each bucket cap before deciding if a resident repeat is necessary."""
        total = 0
        for rid, credited in self.major.items():
            parts = self.resident_parts[rid]
            if not any(key == attempt for key, _ in parts):
                total += credited
                continue
            cap = self.matches[rid].rule.hours
            other = model.new_int_var(0, cap, rid + ".other_residence")
            model.add_min_equality(other, [cap, sum(h for key, h in parts if key != attempt)])
            total += other
        return total

    def maximize(self, model: cp_model.CpModel):
        total = (self.applied * (len(self.rules) + 1) + self.met) * 121 + self.specific
        earned = model.new_int_var(0, 21, "major.residence")
        model.add_min_equality(earned, [21, sum(self.major.values())])
        # Protect a required course or one-course choice before using it
        # in a wider pool, such as science labs or major electives.
        required = sum(
            m.hours for m in self.matches.values() if m.rule.operator in {"course", "any_of"}
        )
        # Each multiplier exceeds the entire range of the less important objective.
        coverage = (total * 22 + earned) * 121 + required
        model.maximize(coverage * (self.available_hours + 1) - self.raw)

    def read(self, solver: cp_model.CpSolver) -> list[Progress]:
        ledger = defaultdict(list)
        carry = {
            r.donor: r for r in self.rules if r.donor and solver.value(self.matches[r.id].hours)
        }
        for rid, match in self.matches.items():
            room = solver.value(match.hours)
            choices = [c.credit for c in match.choices if solver.value(c.take)]
            receiving = carry.get(rid)
            source = None
            if receiving:
                source = max((c for c in choices if c.carries(receiving)), key=lambda c: c.code)
            if match.rule.operator == "sequence":
                # Leave every one-hour lab visible when the eighth hour goes unused.
                choices.sort(key=lambda c: c.hours)
            parts = [(c, row, hours) for c in choices for row, hours in c.parts]
            if self.directed:
                parts.sort(key=lambda item: item[1].id in self.directed)
            if match.rule.group in {"major", "electives"}:
                parts.sort(
                    key=lambda item: item[1].instruction and item[1].level >= 3000, reverse=True
                )
            for credit, row, amount in parts:
                base = {
                    "attempt_id": row.id,
                    "course": row.course,
                    "applied_as": credit.code,
                    "substitution": credit.substitution,
                    "topic_approval": credit.topic_approval(match.rule, self.request),
                }
                if credit is source and row is credit.parts[-1][0]:
                    ledger[receiving.id].append(
                        Allocation(
                            **base,
                            rule_id=receiving.id,
                            hours=1,
                            reason=f"One surplus credit from {rid}",
                            authorization=receiving.source_id,
                        )
                    )
                    amount -= 1
                take = min(room, amount)
                if take:
                    ledger[rid].append(
                        Allocation(
                            **base,
                            rule_id=rid,
                            hours=take,
                            reason=match.rule.title,
                            authorization=credit.authorization,
                        )
                    )
                    room -= take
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
                    waiver_approval=waiver_approval(self.request, rule),
                    progression_approval=None
                    if match.exempt
                    else progression_approval(
                        rule, self.request.approvals, self.request.year, self.request.as_of
                    ),
                )
            )
        return progress
