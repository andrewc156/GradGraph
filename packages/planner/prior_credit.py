"""Prior credit for registration, with marginal support for necessary extra courses."""

from collections import defaultdict
from dataclasses import dataclass

from ortools.sat.python import cp_model

from .domain import Domain
from .enrollment import Predicate, registration_credit
from .records import term_number


@dataclass
class Balance:
    low: int
    high: int
    total: int | cp_model.IntVar
    gains: dict[str, int]


class PriorCredit:
    def __init__(self, model: cp_model.CpModel, data: Domain, placements: dict, terms: list[str]):
        self.model = model
        self.data = data
        self.placements = placements
        self.terms = terms
        self.snapshots: dict[tuple[int, bool], Balance] = {}
        self.conditions = defaultdict(list)

    def prior(self, key, t):
        # Each slot has at most one placement.
        return sum(x for i, x in self.placements[key].items() if i < t)

    def count(self, t: int, institutional: bool) -> Balance:
        key = (t, institutional)
        if key not in self.snapshots:
            self.snapshots[key] = self._count(t, institutional)
        return self.snapshots[key]

    def _count(self, t, institutional):
        data = self.data
        prior = {data.identity(r): r for r in data.earned}
        for option in data.options:
            row = option.row
            if option.fixed and row.earned and term_number(row.term) < term_number(self.terms[t]):
                key = data.identity(row)
                if key not in prior or data.rank(row) > data.rank(prior[key]):
                    prior[key] = row

        def hours(row):
            if not row or (institutional and not row.instruction):
                return 0
            return row.credits if registration_credit(row) else 0

        # Only one new slot can earn credit for each identity. Its net gain
        # replaces prior credit, which may be external or a different amount.
        baseline = sum(hours(r) for r in prior.values())
        low = high = baseline
        gains = {}
        for option in data.options:
            row = option.row
            if option.fixed or not row.earned or not any(i < t for i in self.placements[row.id]):
                continue
            previous = prior.get(data.identity(row))
            if previous and data.rank(previous) > data.rank(row):
                continue
            gain = hours(row) - hours(previous)
            if gain:
                gains[row.id] = gain
                low += min(0, gain)
                high += max(0, gain)
        if not gains:
            return Balance(low, high, baseline, gains)
        total = self.model.new_int_var(max(low, 0), high, "earned_before")
        self.model.add(total == baseline + sum(n * self.prior(i, t) for i, n in gains.items()))
        return Balance(low, high, total, gains)

    def require(self, t: int, node: Predicate, active: cp_model.IntVar):
        self.conditions[t, node.operator == "standing", node.hours].append(active)

    def support(self):
        """A course can justify an extra slot only if removing that slot breaks its test."""
        # Equal gains have the same effect on a threshold. Share that comparison
        # between courses, then check each actual placement against the latest
        # term where the credit is necessary. These edges strictly advance time,
        # so they cannot create a cycle with earlier or simultaneous prerequisites.
        possible = defaultdict(list)
        for (t, institutional, minimum), targets in self.conditions.items():
            balance = self.count(t, institutional)
            if balance.low >= minimum:
                continue
            if balance.high < minimum:
                self.model.add(sum(targets) == 0)
                continue
            for active in targets:
                self.model.add(balance.total >= minimum).only_enforce_if(active)
            by_gain = {}
            for source, gain in balance.gains.items():
                if gain <= 0:
                    continue
                if gain not in by_gain:
                    needed = self.model.new_bool_var("marginal_credit")
                    self.model.add(needed <= sum(targets))
                    self.model.add(balance.total < minimum + gain).only_enforce_if(needed)
                    by_gain[gain] = needed
                possible[source].append((t, by_gain[gain]))

        latest = {}
        for source, choices in possible.items():
            key = tuple(bit.index for t, bit in choices)
            if key not in latest:
                last = self.model.new_int_var(0, len(self.terms) - 1, "credit_deadline")
                self.model.add_max_equality(last, [t * bit for t, bit in choices])
                latest[key] = last
            used = self.model.new_bool_var("prior_credit_needed")
            when = sum(i * x for i, x in self.placements[source].items())
            self.model.add(when < latest[key]).only_enforce_if(used)
            yield source, used
