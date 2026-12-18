"""Screen catalog choices under graduation §5.4 and compare degree requirements."""

import re
from collections import Counter
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StrictBool

from .catalog import PATHS, YEARS, Branch, Course, Edition, Rule, excluded_credit
from .records import Model, Term, UniqueMap, academic_year, normalize_term, term_number


def _year(start: int) -> str:
    return f"{start}-{start + 1}"


def _check_year(value: str) -> str:
    if not re.fullmatch(r"(19|20)[0-9]{2}-[0-9]{4}", value) or value != _year(int(value[:4])):
        raise ValueError("Enter an academic year such as 2024-2025")
    return value


AcademicYear = Annotated[str, AfterValidator(_check_year)]
Period = AcademicYear | Term
Label = Literal["Current record", "Potentially eligible", "Needs confirmation", "Hypothetical only"]


class Timeline(Model):
    """Complete means all KSU attendance and latest program events through as_of are known."""

    attended: list[Period] = Field(default_factory=list, max_length=600)
    complete: StrictBool = False
    major_change: Period | None = None
    readmission: Period | None = None
    reinstatement: Period | None = None
    exceptions: UniqueMap[AcademicYear, Annotated[str, Field(max_length=300)]] = Field(
        default_factory=dict
    )
    terminated: StrictBool | None = False


class Eligibility(Model):
    year: str
    label: Label
    reasons: list[str]


def _start(period: Period) -> int:
    return int(period[:4]) if "-" in period else academic_year(period)


def eligibility(record_year: str, timeline: Timeline, as_of: str) -> list[Eligibility]:
    if record_year not in YEARS:
        raise ValueError("Unknown catalog on record")
    as_of = normalize_term(as_of)
    cutoff = term_number(as_of)
    current = academic_year(as_of)

    def effective(period: Period) -> bool:
        return _start(period) <= current if "-" in period else term_number(period) <= cutoff

    attended = {_start(p) for p in timeline.attended if effective(p)}
    events = {
        "major change": timeline.major_change,
        "readmission": timeline.readmission,
        "reinstatement": timeline.reinstatement,
    }
    bounds = {event: _start(p) for event, p in events.items() if p and effective(p)}
    first = min(attended, default=current)
    gap = next((y for y in range(current - 1, first, -1) if y not in attended), None)
    review = []
    if not timeline.complete:
        review.append(
            "Confirm the full attendance history and any changes of major or return dates."
        )
    elif attended and current not in attended:
        review.append(f"Confirm enrollment in {_year(current)} to establish continuity.")
    if timeline.terminated is None:
        review.append("Confirm whether the degree program is active.")

    results = []
    for year in YEARS:
        start = _start(year)
        reasons = []
        if timeline.terminated:
            reasons.append("A catalog for a terminated degree program cannot be elected.")
        if start > current:
            reasons.append(f"This catalog was not yet in effect in {as_of}.")
        for event, bound in bounds.items():
            if start < bound:
                reasons.append(f"This catalog predates the {event} in {_year(bound)}.")
        if timeline.complete:
            if not attended:
                reasons.append(f"No KSU attendance reported through {as_of}.")
            elif start < first:
                reasons.append(f"First reported KSU attendance was in {_year(first)}.")
            elif gap and start <= gap:
                reasons.append(f"No attendance in {_year(gap)} broke continuous enrollment.")

        label: Label = "Hypothetical only" if reasons else "Potentially eligible"
        if year in timeline.exceptions:
            evidence = timeline.exceptions[year] or "No documentation supplied"
            reasons.append(f"Confirm the scope of the catalog exception. {evidence}")
            if not timeline.terminated and start <= current:
                label = "Needs confirmation"
        if label == "Potentially eligible":
            if review:
                label = "Needs confirmation"
            elif start == current:
                reasons.append(f"KSU attendance reported in {year}.")
            else:
                reasons.append(f"Continuous KSU attendance from {year} through {_year(current)}.")
        if year == record_year:
            label = "Current record"
            reasons.insert(0, "Catalog on record. Confirm any conflicts with advising.")
        results.append(Eligibility(year=year, label=label, reasons=reasons + review))
    return results


Kind = Literal[
    "framework",
    "group",
    "pathway",
    "progression",
    "exclusions",
    "course",
    "rule",
    "candidates",
    "sequence",
    "prefix",
    "title",
]


class Change(Model):
    """For a set change, before lists removals and after lists additions."""

    kind: Kind
    subject: str
    before: str | None
    after: str | None
    branch: Branch | None = None
    rule_id: str | None = None


class Difference(Model):
    before: str
    after: str
    changes: list[Change]


def _course(course: Course | None) -> str | None:
    if course is None:
        return None
    credits = "1 credit" if course.credits == 1 else f"{course.credits} credits"
    parts = [course.title, credits]
    if course.variable:
        parts.append("variable credits " + ", ".join(map(str, sorted(course.variable))))
    if course.permission:
        parts.append("permission required")
    if course.repeatable:
        parts.append("repeatable")
    return " · ".join(parts)


def _rule(rule: Rule | None) -> str | None:
    if rule is None:
        return None
    operator = {
        "any_of": "choose one",
        "course": "required course",
        "sequence": "sequence",
        "credits_from": "credits from eligible courses",
        "carryover": "carryover",
    }[rule.operator]
    hours = "1 hour" if rule.hours == 1 else f"{rule.hours} hours"
    parts = [rule.title, rule.group, operator, hours, f"minimum grade {rule.grade}"]
    if rule.donor:
        parts.append(f"from {rule.donor}")
    if rule.min_cs:
        parts.append(f"at least {rule.min_cs} upper-level CS hours")
    if rule.max_other is not None:
        parts.append(f"at most {rule.max_other} other hours")
    if rule.count is not None:
        parts.append(f"{rule.count} courses")
    if rule.lab_route:
        parts.append(
            "one four-hour lab plus three additional hours from "
            + ", ".join(sorted(rule.lab_route.one_hour))
        )
    if rule.topic_for:
        parts.append("pathway topic required for " + ", ".join(sorted(rule.topic_for)))
    if rule.guidance:
        options = [" + ".join(group) for group in rule.guidance.groups]
        parts.append(f"BSCS recommends {rule.guidance.choose} from " + ", ".join(options))
    return " · ".join(parts)


def _groups(rules: list[Rule]) -> Counter[str]:
    hours = Counter()
    for rule in rules:
        hours[rule.group] += rule.hours
    return hours


def _combinations(options: list[list[str]]) -> set[str]:
    return {" + ".join(sorted(option)) for option in options}


def _prefix_leads(old: set[str], new: set[str]) -> set[tuple[str, str]]:
    added = new - old
    return {
        (left, right)
        for left in old - new
        for right in added
        if left.split()[1] == right.split()[1]
    }


def difference(before: Edition, after: Edition) -> Difference:
    """Compare catalog rules, independent of source IDs, student approvals and registration."""
    changes = []

    def add(
        kind: Kind,
        subject: str,
        old: str | None,
        new: str | None,
        branch: Branch | None = None,
        rule_id: str | None = None,
    ) -> None:
        if old != new:
            changes.append(
                Change(
                    kind=kind,
                    subject=subject,
                    before=old,
                    after=new,
                    branch=branch,
                    rule_id=rule_id,
                )
            )

    def changed_options(
        kind: Kind,
        subject: str,
        old: set[str],
        new: set[str],
        branch: Branch | None = None,
        rule_id: str | None = None,
    ) -> None:
        add(
            kind,
            subject,
            ", ".join(sorted(old - new)) or None,
            ", ".join(sorted(new - old)) or None,
            branch,
            rule_id,
        )

    frameworks = {"areas_a_to_e": "Areas A through E", "core_impacts": "Core IMPACTS"}
    add("framework", "General education", frameworks[before.framework], frameworks[after.framework])
    changed_options(
        "progression", "B progression requirement", set(before.progression), set(after.progression)
    )
    changed_options(
        "exclusions",
        "Cannot count together",
        _combinations(before.exclusions),
        _combinations(after.exclusions),
    )

    removed = before.courses.keys() - after.courses.keys()
    added = after.courses.keys() - before.courses.keys()
    leads = _prefix_leads(set(before.courses), set(after.courses))
    leads.update(
        (left, right)
        for left in removed
        for right in added
        if before.courses[left].title.casefold() == after.courses[right].title.casefold()
    )
    for code in sorted(before.courses.keys() | after.courses.keys()):
        add("course", code, _course(before.courses.get(code)), _course(after.courses.get(code)))

    for branch in [None, *sorted(before.pathways.keys() | after.pathways.keys())]:
        if branch is None:
            left, right = before.rules, after.rules
        else:
            left, right = before.pathways.get(branch, []), after.pathways.get(branch, [])
            add(
                "pathway",
                PATHS[branch],
                "Available" if branch in before.pathways else None,
                "Available" if branch in after.pathways else None,
                branch,
            )
        old_hours, new_hours = _groups(left), _groups(right)
        for group in sorted(old_hours.keys() | new_hours.keys()):
            add(
                "group",
                group.title() + " hours",
                str(old_hours[group]),
                str(new_hours[group]),
                branch,
            )

        leads.update(
            _prefix_leads(
                {code for rule in left for code in rule.candidates},
                {code for rule in right for code in rule.candidates},
            )
        )
        old_rules, new_rules = {r.id: r for r in left}, {r.id: r for r in right}
        for key in sorted(old_rules.keys() | new_rules.keys()):
            old, new = old_rules.get(key), new_rules.get(key)
            title = new.title if new else old.title
            add("rule", title, _rule(old), _rule(new), branch, key)
            previous = old.candidates if old else set()
            current = new.candidates if new else set()
            leads.update(_prefix_leads(previous, current))
            changed_options("candidates", title, previous, current, branch, key)
            changed_options(
                "sequence",
                title,
                _combinations(old.bundles) if old else set(),
                _combinations(new.bundles) if new else set(),
                branch,
                key,
            )

    for left_code, right_code in sorted(leads):
        old_title = before.courses[left_code].title
        new_title = after.courses[right_code].title
        same_number = left_code.split()[1] == right_code.split()[1]
        if old_title.casefold() == new_title.casefold():
            subject = f"{old_title} · Same title" + (" and number" if same_number else "")
        else:
            subject = f"{old_title} / {new_title} · Shared number only"
        if any(excluded_credit(edition, left_code, {right_code}) for edition in (before, after)):
            subject += ". Credit counts once. Check the requirement in each edition."
        else:
            subject += ". Equivalence unconfirmed."
        add("prefix" if same_number else "title", subject, left_code, right_code)
    return Difference(before=before.year, after=after.year, changes=changes)
