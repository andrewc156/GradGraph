"""Credit identities and scoped substitutions shared by audit and enrollment."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product

from .audit_types import AuditRequest, Progress, Substitution
from .catalog import Edition, Rule
from .directory import business_only, credit_issue, published_hours, stem_exclusion
from .records import POINTS, Approval, Attempt


def progression_approval(
    rule: Rule, decisions: Sequence[Approval], year: str, term: str
) -> int | None:
    """The published B remains on the rule even when a decision allows C."""
    if rule.operator != "course" or rule.grade != "B":
        return None
    for number, decision in enumerate(decisions, 1):
        if (
            decision.kind == "progression"
            and rule.courses[0] in decision.courses
            and (not decision.rule or decision.rule == rule.id)
            and decision.active(term, year)
        ):
            return number
    return None


@dataclass(frozen=True)
class Credit:
    code: str
    parts: tuple[tuple[Attempt, int], ...]
    inputs: tuple[Attempt, ...]
    authorization: str | None = None
    substitution: Substitution | None = None
    scope: str = ""
    required_major: bool = False

    @property
    def route(self):
        return self.substitution.key if self.substitution else None

    @property
    def identity(self):
        return self.code if self.substitution else self.inputs[0].key

    @property
    def hours(self):
        return sum(amount for _, amount in self.parts)

    def topic_approval(self, rule: Rule, request: AuditRequest) -> int | None:
        if self.code not in rule.topic_for:
            return None
        for number, decision in enumerate(request.approvals, 1):
            if (
                decision.kind == "topic"
                and decision.rule == rule.id
                and decision.courses == [self.code]
                and decision.active(request.as_of, request.year)
                and all(r.topic.casefold() == decision.topic.casefold() for r in self.inputs)
            ):
                return number
        return None

    def eligible(self, rule: Rule, request: AuditRequest) -> bool:
        if rule.min_cs and self.required_major:
            return False
        if self.scope and self.scope != rule.id:
            return False
        if not rule.accepts(self.code):
            return False
        if rule.operator == "course" and self.hours < rule.hours:
            return False
        if rule.count and self.hours != 3:
            return False
        if rule.operator == "any_of" and self.hours < rule.hours:
            return False
        minimum = rule.grade
        if progression_approval(rule, request.approvals, request.year, request.as_of):
            minimum = "C"
        if self.code in rule.topic_for and self.topic_approval(rule, request) is None:
            return False
        return self.meets_grade(minimum)

    def meets_grade(self, minimum: str) -> bool:
        return all(
            row.earned and (minimum == "D" or row.grade_strength >= POINTS[minimum])
            for row in self.inputs
        )

    def carries(self, rule: Rule) -> bool:
        return self.code in rule.courses and self.meets_grade(rule.grade)


def credit_options(rows: list[Attempt], edition: Edition, request: AuditRequest):
    reserved = {
        code
        for rule in edition.rules
        if rule.group == "major" and rule.operator == "course"
        for code in rule.courses
    }
    sources = defaultdict(list)
    for row in rows:
        hours = published_hours(row, edition)
        if hours is not None and row.credits not in hours:
            continue
        # A documented substitution can recognize an unlisted input for its
        # exact target. It does not make the same input a general elective.
        sources[row.course].append(row)
        if (
            business_only(row)
            or stem_exclusion(row.course, row.term)
            or (hours is None and not (row.credit_confirmed and row.evidence))
        ):
            continue
        yield Credit(
            row.course, ((row, row.credits),), (row,), required_major=row.course in reserved
        )
    for number, ex in enumerate(request.approvals, 1):
        if (
            ex.kind != "degree"
            or not ex.active(request.as_of, request.year)
            or not ex.compatible_levels
        ):
            continue
        if not set(ex.substitutes_for) <= edition.courses.keys():
            continue
        matches = [
            [
                row
                for row in sources[c]
                if not ex.topic or ex.topic.casefold() == row.topic.casefold()
            ]
            for c in ex.courses
        ]
        if not all(matches):
            continue
        combinations = 1
        for group in matches:
            combinations *= len(group)
        if combinations > 400:
            raise ValueError("Narrow this substitution to a specific topic")
        for combination in product(*matches):
            total = sum(row.credits for row in combination)
            need = sum(edition.courses[code].credits for code in ex.substitutes_for)
            if need > min(total, ex.credits if ex.credits is not None else total):
                continue
            substitution = Substitution(approval=number, attempt_ids=[r.id for r in combination])
            available = [[row, row.credits] for row in combination]
            for code in ex.substitutes_for:
                left = edition.courses[code].credits
                parts = []
                while left:
                    item = available[0]
                    take = min(left, item[1])
                    parts.append((item[0], take))
                    left -= take
                    item[1] -= take
                    if not item[1]:
                        available.pop(0)
                yield Credit(
                    code,
                    tuple(parts),
                    combination,
                    ex.evidence,
                    substitution,
                    ex.rule,
                    code in reserved,
                )


def reserved_inputs(progress: list[Progress]) -> set[str]:
    return {
        source
        for item in progress
        for allocation in item.evidence
        if allocation.substitution
        for source in allocation.input_ids
    }


def unsupported_hours(
    rows: list[Attempt], degree: Edition, progress: list[Progress]
) -> dict[str, str]:
    substitutions = reserved_inputs(progress)
    return {
        row.id: message
        for row in rows
        if row.id not in substitutions and (message := credit_issue(row, degree))
    }


def waiver_approval(request: AuditRequest, rule: Rule) -> int | None:
    for number, ex in enumerate(request.approvals, 1):
        if ex.kind == "waiver" and ex.rule == rule.id and ex.active(request.as_of, request.year):
            return number
    return None


def requirements(request: AuditRequest, edition: Edition) -> list[Rule]:
    rules = edition.requirements(request.branch)
    # Every waived hour has the same eligibility as an open elective. A separate
    # bucket per waiver would force an unnecessary split of ordinary courses.
    waived = {r.id: r.hours for r in rules if waiver_approval(request, r)}
    if not waived:
        return rules
    free = next(r for r in rules if r.id == "free")
    if free.id in waived:
        minimum = free.model_copy(
            update={
                "id": "minimum.total",
                "title": "Hours toward 120 after waivers",
                "hours": sum(waived.values()),
                "waiver_hours": waived,
                "locator": "Program total / 120 hours",
            }
        )
        return [*rules, minimum]
    flexible = free.model_copy(
        update={
            "title": "Free electives and replacement hours",
            "hours": free.hours + sum(waived.values()),
            "waiver_hours": waived,
        }
    )
    return [flexible if rule.id == free.id else rule for rule in rules]
