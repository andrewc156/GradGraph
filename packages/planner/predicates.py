"""Compile enrollment proofs for each candidate at its actual term."""

from collections import defaultdict

from ortools.sat.python import cp_model

from .domain import Domain, Option
from .enrollment import PAIRS, Predicate, meets_grade, permitted, prerequisite_routes
from .records import term_number
from .scenario import PlanRequest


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
        self.prior_hours = {}
        for option in data.options:
            self.by_code[option.code].append(option)
        for option in data.options:
            for t, x in placements[option.row.id].items():
                self.require(option, t, x, option.entry.rule)

    def standing(self, t: int):
        if t not in self.prior_hours:
            seen = {a.key for a in self.data.earned}
            total = sum(
                r.credits
                for r in self.data.earned
                if r.resident and r.grade not in {"K", "T", "EX"}
            )
            for option in self.data.options:
                if option.row.key not in seen and option.row.earned and option.row.resident:
                    total += sum(
                        x * option.row.credits
                        for i, x in self.placements[option.row.id].items()
                        if i < t
                    )
            self.prior_hours[t] = total
        return self.prior_hours[t]

    def require(self, option: Option, t: int, active, node: Predicate):
        entry = option.entry
        term = self.terms[t]
        approvals = self.request.record.approvals
        if node.operator == "all_of":
            for c in node.children:
                self.require(option, t, active, c)
            return
        if node.operator == "any_of":
            flags = [self.model.new_bool_var("route") for _ in node.children]
            self.model.add(sum(flags) == active)
            for child, flag in zip(node.children, flags, strict=True):
                self.require(option, t, flag, child)
            return
        if node.operator == "permission":
            if not permitted(
                approvals, "permission", option.code, term, option.row.topic, entry.id
            ):
                self.model.add(active == 0)
            return
        if node.operator == "standing":
            self.model.add(self.standing(t) >= node.hours).only_enforce_if(active)
            return
        if node.course == PAIRS.get(option.code) and permitted(
            approvals, "pairing", option.code, term, option.row.topic, entry.id
        ):
            return
        routes = list(prerequisite_routes(node, entry, term, approvals))
        flags = (
            [active]
            if len(routes) == 1
            else [self.model.new_bool_var("approved_route") for _ in routes]
        )
        if len(routes) > 1:
            self.model.add(sum(flags) == active)
        for (route, ex), flag in zip(routes, flags, strict=True):
            hours = 0
            for code in route:

                def qualifies(row, code=code, ex=ex):
                    return (
                        row.course == code
                        and meets_grade(row, node.minimum_grade)
                        and (not ex or not ex.topic or ex.topic.casefold() == row.topic.casefold())
                    )

                previous = [
                    r.credits
                    for r in self.data.earlier
                    if node.operator != "same_term"
                    and qualifies(r)
                    and term_number(r.term) < term_number(term)
                ]
                if previous:
                    hours += max(previous)
                    continue
                choices = []
                for other in self.by_code[code]:
                    if other.row.id == option.row.id or not qualifies(other.row):
                        continue
                    available = [
                        v
                        for i, v in self.placements[other.row.id].items()
                        if (i < t and node.operator != "same_term")
                        or (i == t and node.operator != "prior")
                    ]
                    if available:
                        self.support[other.row.id].append(flag)
                        choices.extend(available)
                        hours += sum(available) * other.row.credits
                self.model.add(sum(choices) >= flag)
            if ex and ex.credits:
                self.model.add(hours >= ex.credits).only_enforce_if(flag)
