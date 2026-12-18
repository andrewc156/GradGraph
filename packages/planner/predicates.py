"""Reified enrollment rules and counterfactual reasons for prerequisite-only courses."""

from collections import defaultdict
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from .domain import Domain, Option
from .enrollment import (
    PAIRS,
    Predicate,
    enrolled_together,
    meets_grade,
    permitted,
    prerequisite_routes,
    registration_credit,
)
from .records import term_number
from .scenario import PlanRequest

type Truth = int | cp_model.IntVar


@dataclass
class Condition:
    valid: Truth
    # Only attempts capable of changing this condition have a different expression here.
    without: dict[str, Truth] = field(default_factory=dict)


class EnrollmentModel:
    def __init__(
        self, model: cp_model.CpModel, request: PlanRequest, data: Domain, placements: dict
    ):
        self.model = model
        self.request = request
        self.data = data
        self.placements = placements
        self.terms = request.settings.calendar
        self.by_code = defaultdict(list)
        self.support = defaultdict(list)
        self.gates = {}
        self.hour_checks: dict[tuple[int, int, bool], Condition] = {}
        self.prior = defaultdict(list)
        for row in data.earlier:
            self.prior[row.course].append(row)
        for option in data.options:
            self.by_code[option.code].append(option)

        # A chain must lead to a degree slot or another independent reason. In particular
        # two optional simultaneous corequisites cannot be one another's only reason.
        self.rank = {
            o.row.id: model.new_int_var(0, len(data.options), "rank") for o in data.options
        }
        for option in data.options:
            target = option.row.id
            for t, active in placements[target].items():
                condition = self.compile(option, t, option.entry.rule)
                model.add(active <= condition.valid)
                for source, without in condition.without.items():
                    if isinstance(without, int) and without:
                        continue
                    required = model.new_bool_var("needed_predecessor")
                    model.add(required <= active)
                    model.add(required + without <= 1)
                    model.add(self.rank[source] > self.rank[target]).only_enforce_if(required)
                    self.support[source].append(required)

    def gate(self, values, *, any_of: bool) -> Truth:
        decisive = int(any_of)
        variables = {}
        for v in values:
            if isinstance(v, int):
                if v == decisive:
                    return decisive
            else:
                variables[v.index] = v
        if not variables:
            return 1 - decisive
        if len(variables) == 1:
            return next(iter(variables.values()))
        key = any_of, tuple(sorted(variables))
        if key not in self.gates:
            value = self.model.new_bool_var("any" if any_of else "all")
            aggregate = self.model.add_max_equality if any_of else self.model.add_min_equality
            aggregate(value, list(variables.values()))
            self.gates[key] = value
        return self.gates[key]

    def group(self, children: list[Condition], *, any_of=False) -> Condition:
        def evaluate(omit=None):
            return self.gate((c.without.get(omit, c.valid) for c in children), any_of=any_of)

        ids = {attempt for c in children for attempt in c.without}
        return Condition(evaluate(), {i: evaluate(i) for i in sorted(ids)})

    def threshold(self, groups, minimum: int) -> Condition:
        # Count each credit identity at most once for a multi-course approval.
        def reaches(omit=None):
            total = 0
            for choices in groups:
                amounts = [credits * flag for key, credits, flag in choices if key != omit]
                if len(amounts) > 1:
                    maximum = self.model.new_int_var(0, 18, "matched_hours")
                    self.model.add_max_equality(maximum, amounts)
                    total += maximum
                elif amounts:
                    total += amounts[0]
            if isinstance(total, int):
                return int(total >= minimum)
            flag = self.model.new_bool_var("threshold")
            self.model.add(total >= minimum).only_enforce_if(flag)
            self.model.add(total < minimum).only_enforce_if(~flag)
            return flag

        ids = {key for choices in groups for key, _, _ in choices if key}
        return Condition(reaches(), {i: reaches(i) for i in sorted(ids)})

    def available(self, other: Option, t: int, timing: str) -> Truth:
        return self.gate(
            (
                x
                for i, x in self.placements[other.row.id].items()
                if (i < t and timing != "same_term") or (i == t and timing != "prior")
            ),
            any_of=True,
        )

    def earned_before(self, t: int, hours: int, institutional: bool) -> Condition:
        # Count earned hours only once, before the target term. The degree model
        # excludes conflicting credit groups and allows one new slot per identity.
        data = self.data
        prior = {data.identity(r): r for r in data.earned}
        for other in self.data.options:
            row = other.row
            if (
                other.fixed
                and row.earned
                and term_number(row.term) < term_number(self.terms[t])
                and (
                    data.identity(row) not in prior
                    or data.rank(row) > data.rank(prior[data.identity(row)])
                )
            ):
                prior[data.identity(row)] = row

        def eligible_hours(row):
            if not row or (institutional and not row.instruction):
                return 0
            return row.credits if registration_credit(row) else 0

        baseline = sum(eligible_hours(r) for r in prior.values())
        gains = {}
        low = high = baseline
        for other in self.data.options:
            row = other.row
            if other.fixed or not row.earned:
                continue
            previous = prior.get(data.identity(row))
            if previous and data.rank(previous) > data.rank(row):
                continue
            gain = eligible_hours(row) - eligible_hours(previous)
            if gain:
                available = self.available(other, t, "prior")
                if isinstance(available, int) and not available:
                    continue
                gains[row.id] = gain * available
                low += min(0, gain)
                high += max(0, gain)
        if low >= hours or high < hours:
            return Condition(int(low >= hours))

        # Reuse the total so removing one predecessor takes a single difference.
        total = self.model.new_int_var(0, high, "earned_before")
        self.model.add(total == baseline + sum(gains.values()))

        def reaches(value):
            eligible = self.model.new_bool_var("standing")
            self.model.add(value >= hours).only_enforce_if(eligible)
            self.model.add(value < hours).only_enforce_if(~eligible)
            return eligible

        return Condition(reaches(total), {i: reaches(total - delta) for i, delta in gains.items()})

    def compile(self, option: Option, t: int, node: Predicate) -> Condition:
        entry = option.entry
        term = self.terms[t]
        approvals = self.request.record.approvals
        if node.operator in {"all_of", "any_of"}:
            return self.group(
                [self.compile(option, t, c) for c in node.children],
                any_of=node.operator == "any_of",
            )
        if node.operator == "permission":
            return Condition(
                int(
                    permitted(
                        approvals,
                        "permission",
                        option.code,
                        term,
                        option.row.topic,
                        entry.id,
                        specific=entry.topic_specific,
                    )
                )
            )
        if node.operator in {"standing", "earned"}:
            key = (t, node.hours, node.operator == "standing")
            if key not in self.hour_checks:
                self.hour_checks[key] = self.earned_before(*key)
            return self.hour_checks[key]
        if node.course == PAIRS.get(option.code) and permitted(
            approvals, "pairing", option.code, term, option.row.topic, entry.id
        ):
            return Condition(1)

        alternatives = []
        for route, ex in prerequisite_routes(node, entry, term, approvals):

            def qualifies(row, ex=ex):
                return meets_grade(row, node.minimum_grade, substituted=ex is not None) and (
                    not ex or not ex.topic or ex.topic.casefold() == row.topic.casefold()
                )

            parts = []
            groups = []
            for code in route:
                past = max(
                    (
                        a.credits
                        for a in self.prior[code]
                        if node.operator != "same_term" and qualifies(a)
                    ),
                    default=0,
                )
                if past and not (ex and ex.credits):
                    parts.append(Condition(1))
                    continue
                choices = [("", past, 1)] if past else []
                for other in self.by_code[code]:
                    row = other.row
                    if row.id == option.row.id:
                        continue
                    prior = node.operator != "same_term" and qualifies(row)
                    same = (
                        node.operator != "prior"
                        and enrolled_together(row)
                        and registration_credit(row, substituted=ex is not None)
                        and (not ex or not ex.topic or ex.topic.casefold() == row.topic.casefold())
                    )
                    if prior or same:
                        timing = (
                            "prior_or_same" if prior and same else "prior" if prior else "same_term"
                        )
                        choices.append((row.id, row.credits, self.available(other, t, timing)))
                groups.append(choices)
                parts.append(
                    self.group(
                        [Condition(flag, {key: 0} if key else {}) for key, _, flag in choices],
                        any_of=True,
                    )
                )
            if ex and ex.credits:
                parts.append(self.threshold(groups, ex.credits))
            alternatives.append(self.group(parts))
        return self.group(alternatives, any_of=True)
