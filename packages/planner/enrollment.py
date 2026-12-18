"""Registration evidence is effective at enrollment, independent of the degree edition."""

import hashlib
import json
from functools import lru_cache
from typing import Literal, Self

import networkx as nx
from pydantic import Field, model_validator

from .catalog import CURRENT, DATA, Course, Source, catalog
from .gpa import posted_gpa
from .records import POINTS, Approval, Attempt, CourseCode, Identifier, Model, Term, term_number

Timing = Literal["prior", "prior_or_same", "same_term"]
GradeFloor = Literal["A", "B", "C", "D"]
PAIR_COURSES = ("CSE 1321", "CSE 1322")
PAIRS = {
    a: b
    for lecture in PAIR_COURSES
    for a, b in ((lecture, lecture + "L"), (lecture + "L", lecture))
}


class Predicate(Model):
    operator: Literal[
        "all_of", "any_of", "prior", "prior_or_same", "same_term", "permission", "standing"
    ]
    children: list["Predicate"] = Field(default_factory=list)
    course: CourseCode | None = None
    minimum_grade: GradeFloor = "C"
    hours: int | None = Field(default=None, ge=1, le=150)
    note: str = ""

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.operator in {"all_of", "any_of"}:
            if self.operator == "any_of" and not self.children:
                raise ValueError("An alternative must contain a predicate")
            if self.course or self.hours:
                raise ValueError("Use child predicates for courses and thresholds")
        elif self.children:
            raise ValueError("Only logical groups can have children")
        elif self.operator == "permission":
            if not self.note or self.course or self.hours:
                raise ValueError("Specify the decision required")
        elif self.operator == "standing":
            if not self.hours or self.course:
                raise ValueError("Specify an earned-hour threshold")
        elif not self.course or self.hours:
            raise ValueError("Specify a course for the enrollment rule")
        return self

    def leaves(self):
        if self.operator in ("all_of", "any_of"):
            for child in self.children:
                yield from child.leaves()
        else:
            yield self

    def describe(self) -> str:
        if self.operator == "permission":
            return self.note
        if self.operator == "standing":
            return f"At least {self.hours} earned institutional hours before this term"
        if self.course:
            when = {
                "prior": "before",
                "prior_or_same": "before or with",
                "same_term": "in the same term as",
            }
            return (
                f"{self.course} ({self.minimum_grade} or better) {when[self.operator]} this course"
            )
        if not self.children:
            return "No listed course prerequisites"
        joiner = " or " if self.operator == "any_of" else " and "
        return joiner.join(
            f"({child.describe()})" if len(child.children) > 1 else child.describe()
            for child in self.children
        )


class Registration(Course):
    id: Identifier
    rule: Predicate
    source_id: Identifier
    locator: str
    supplemental: list[Identifier] = Field(default_factory=list)
    coverage: Literal["current", "prior_edition", "unconfirmed"]
    note: str = ""
    topic_specific: bool = False


class Rulebook(Model):
    version: str
    edition: str
    courses: dict[CourseCode, Registration]
    sources: dict[Identifier, Source]

    def source_for(self, entry: Registration) -> Source | None:
        source = self.sources.get(entry.source_id)
        if source is None or source.format != "PDF":
            return source
        page = entry.locator.rsplit(" / PDF p. ", 1)[-1]
        link = source.url + "#page=" + page if page.isdecimal() else source.url
        return source.model_copy(update={"url": link, "locator": entry.locator})

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        ids = set()
        if self.edition != CURRENT:
            raise ValueError("Expected the active registration rule set")
        for code, entry in self.courses.items():
            if code != entry.code or entry.id in ids or entry.source_id not in self.sources:
                raise ValueError("Invalid registration entry or source")
            if set(entry.supplemental) - self.sources.keys():
                raise ValueError("Missing supplemental registration source")
            source = self.sources[entry.source_id]
            if entry.coverage == "current" and (
                source.edition != self.edition or source.review_state != "checked"
            ):
                raise ValueError("A current rule requires evidence from its own edition")
            ids.add(entry.id)
        return self


def registration_version(data: dict) -> str:
    return hashlib.sha256(
        json.dumps({k: v for k, v in data.items() if k != "version"}, sort_keys=True).encode()
    ).hexdigest()[:16]


@lru_cache(maxsize=1)
def rulebook() -> Rulebook:
    data = json.loads((DATA / "sources" / "registration.json").read_text())
    if data.get("version") != registration_version(data):
        raise ValueError("Registration facts changed without a new revision")
    return Rulebook.model_validate(data)


def strict_cycles(entries: dict[str, Registration]) -> list[list[str]]:
    """Only mandatory arcs belong here. Alternatives with escape routes stay in the solve."""

    def required(node):
        if node.course:
            return {node.course: node.operator == "prior"}
        if not node.children:
            return {}
        branches = [required(c) for c in node.children]
        if node.operator == "any_of":
            return {
                c: all(b[c] for b in branches)
                for c in set.intersection(*(set(b) for b in branches))
            }
        return {
            c: any(b.get(c, False) for b in branches)
            for c in set.union(*(set(b) for b in branches))
        }

    graph = nx.DiGraph()
    for code, entry in entries.items():
        for prereq, strict in required(entry.rule).items():
            graph.add_edge(prereq, code, strict=strict)
    return [
        sorted(group)
        for group in nx.strongly_connected_components(graph)
        if any(
            a in group and b in group and data["strict"] for a, b, data in graph.edges(data=True)
        )
    ]


def permitted(
    approvals: list[Approval],
    kind: str,
    code: str,
    term: str,
    topic: str = "",
    rule: str = "",
    *,
    specific: bool = False,
) -> bool:
    return any(
        ex.kind == kind
        and code in ex.courses
        and ex.active(term)
        and (not specific or bool(ex.topic.strip()))
        and (not ex.topic or ex.topic.casefold() == topic.casefold())
        and (not ex.rule or ex.rule == rule)
        for ex in approvals
    )


def prerequisite_routes(leaf: Predicate, entry: Registration, term: str, approvals: list[Approval]):
    if not leaf.course:
        return
    yield [leaf.course], None
    for ex in approvals:
        if (
            ex.kind == "prerequisite"
            and leaf.course in ex.substitutes_for
            and ex.active(term)
            and (not ex.rule or ex.rule in (entry.id, entry.code))
        ):
            yield ex.courses, ex


def meets_grade(row: Attempt, minimum: GradeFloor) -> bool:
    return row.earned and (
        POINTS.get(row.grade, -1) >= POINTS[minimum]
        or (row.grade in {"K", "T", "EX", "S", "P"} and row.approved)
    )


def advising_caution(code: str) -> bool:
    return code in catalog(CURRENT).cautions


class Evidence(Model):
    rule_id: str
    course: CourseCode
    term: Term
    qualified: bool
    coverage: Literal["current", "prior_edition", "unconfirmed"]
    condition: str
    unmet: list[str]
    used: list[CourseCode]
    notes: list[str]
    advising_caution: bool = False
    source: Source | None
    supplemental: list[Source] = Field(default_factory=list)


def enrollment_check(
    course: str,
    term: str,
    rows: list[Attempt],
    approvals: list[Approval],
    entry: Registration | None = None,
    topic: str = "",
) -> Evidence:
    """Replay one course from posted or explicitly projected attempts, without CP-SAT."""
    entry = entry or rulebook().courses.get(course)
    if entry is None:
        return Evidence(
            rule_id="unconfirmed",
            course=course,
            term=term,
            qualified=False,
            coverage="unconfirmed",
            condition="Registration details unavailable",
            unmet=["Confirm the current course and eligibility with KSU."],
            used=[],
            notes=[],
            source=None,
        )
    when = term_number(term)
    before = [r for r in rows if r.earned and term_number(r.term) < when]
    same = [r for r in rows if r.earned and r.course != course and term_number(r.term) == when]
    notes = [entry.note] if entry.note else []
    if entry.coverage != "current":
        notes.append("Check current registration rules. This course has partial evidence.")
    if when > term_number("Summer 2027"):
        notes.append("Assumes the 2026–27 registration rules continue.")

    def check(node: Predicate) -> tuple[list[str], list[str]]:
        if node.operator == "permission":
            ok = permitted(
                approvals,
                "permission",
                course,
                term,
                topic,
                entry.id,
                specific=entry.topic_specific,
            )
            return ([] if ok else [node.note]), []
        if node.operator == "standing":
            snapshot = posted_gpa(before, approvals=approvals)
            earned = sum(line.instruction_hours for line in snapshot.ledger)
            if snapshot.ambiguities or any(row.renewal for row in before):
                notes.append(
                    f"Using {earned} earned KSU instruction hours. Confirm your classification "
                    "after repeats, exclusions or Academic Renewal with the Registrar."
                )
            return ([] if earned >= node.hours else [f"{node.describe()} ({earned} counted)"]), []
        if node.course:
            if node.course == PAIRS.get(course) and permitted(
                approvals, "pairing", course, term, topic, entry.id
            ):
                return [], []
            pool = (
                before
                if node.operator == "prior"
                else same
                if node.operator == "same_term"
                else before + same
            )
            for route, ex in prerequisite_routes(node, entry, term, approvals):
                matched = []
                for code in route:
                    options = [
                        r
                        for r in pool
                        if r.course == code
                        and meets_grade(r, node.minimum_grade)
                        and (not ex or not ex.topic or ex.topic.casefold() == r.topic.casefold())
                    ]
                    if not options:
                        break
                    matched.append(max(options, key=lambda r: r.credits))
                else:
                    if ex and ex.credits and sum(r.credits for r in matched) < ex.credits:
                        continue
                    return [], route
            return [node.describe()], []
        outcomes = [check(child) for child in node.children]
        if node.operator == "any_of":
            for absent, used in outcomes:
                if not absent:
                    return [], used
            return [node.describe()], []
        return [x for absent, _ in outcomes for x in absent], [
            x for _, used in outcomes for x in used
        ]

    unmet, used = check(entry.rule)
    if (
        entry.permission
        and not permitted(
            approvals, "permission", course, term, topic, entry.id, specific=entry.topic_specific
        )
        and not any(p.operator == "permission" for p in entry.rule.leaves())
    ):
        unmet.append("Document department permission for " + course)
    return Evidence(
        rule_id=entry.id,
        course=course,
        term=term,
        qualified=not unmet,
        coverage=entry.coverage,
        advising_caution=advising_caution(course),
        condition=entry.rule.describe(),
        unmet=unmet,
        used=list(dict.fromkeys(used)),
        notes=notes,
        source=rulebook().source_for(entry),
        supplemental=[rulebook().sources[key] for key in entry.supplemental],
    )
