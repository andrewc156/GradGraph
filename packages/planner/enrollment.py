"""Registration evidence is effective at enrollment, independent of the degree edition."""

import hashlib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal, Self

import networkx as nx
from pydantic import Field, model_validator

from .advising import (
    CCSE,
    CCSE_BYPASS,
    eligible_codes,
    trigonometry_question,
)
from .catalog import CURRENT, DATA, Course, Source, policy_sources
from .directory import published_hours, stem_source
from .dual_credit import dual_credit
from .gpa import posted_gpa, unconfirmed_grades
from .records import (
    POINTS,
    Approval,
    Attempt,
    CourseCode,
    GpaBasis,
    Grade,
    Identifier,
    Model,
    Term,
    term_number,
)
from .schedule import CampusRestriction, Section
from .semester import locator, term_code

FIRST_TERM = f"Fall {CURRENT[:4]}"
LAST_TERM = f"Summer {CURRENT[-4:]}"
PAST_REGISTRATION = (
    f"Registration rules start in {FIRST_TERM}. Enter earlier work in Record "
    f"and choose {FIRST_TERM} or a later term for planning."
)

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
        "all_of",
        "any_of",
        "prior",
        "prior_or_same",
        "same_term",
        "permission",
        "standing",
        "earned",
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
        elif self.operator in {"standing", "earned"}:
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
            return self.note.rstrip(".")
        if self.operator == "earned":
            return f"At least {self.hours} earned hours before this term"
        if self.operator == "standing":
            return f"At least {self.hours} earned institutional hours before this term"
        if self.course:
            if self.operator == "same_term":
                return f"Enroll in {self.course} in the same term"
            earlier = f"{self.course} ({self.minimum_grade} or better) before this course"
            if self.operator == "prior_or_same":
                return earlier + " or enroll in both together"
            return earlier
        if not self.children:
            return "No listed course prerequisites"
        joiner = " or " if self.operator == "any_of" else " and "
        return joiner.join(
            f"({child.describe()})"
            if len(child.children) > 1 or child.operator == "prior_or_same"
            else child.describe()
            for child in self.children
        )


class GpaMinimum(Model):
    hundredths: int = Field(ge=1, le=400, strict=True)
    basis: Literal["institutional", "department"]
    good_standing: bool = False

    def describe(self) -> str:
        kind = "institutional" if self.basis == "institutional" else "department-confirmed"
        return f"Minimum {kind} GPA of {self.hundredths / 100:.2f} before this term"


class MathPlacement(Model):
    """Published thresholds for asking KSU about placement. No student scores are collected."""

    high_school_gpa: int = Field(ge=0, le=400, strict=True, description="Hundredths of a GPA point")
    act: int = Field(ge=1, le=36, strict=True)
    sat: int = Field(ge=200, le=800, strict=True)
    earlier_sat: int = Field(ge=200, le=800, strict=True)
    aleks: int | None = Field(default=None, ge=1, le=100, strict=True)

    def describe(self) -> str:
        exam = (
            f"KSU lists ALEKS {self.aleks} or higher. Check the six-month validity period with KSU."
            if self.aleks
            else "Confirm exam placement directly with eCore. The KSU ALEKS table does not name MATH 1501."
        )
        return (
            f"Under §6.10, placement can replace the prerequisite. One route requires a high school "
            f"GPA of at least {self.high_school_gpa / 100:.2f} and either ACT Math {self.act}+ or SAT Math "
            f"{self.sat}+ ({self.earlier_sat}+ before March 2016). The other uses a placement exam. "
            f"{exam} Record only a confirmed decision as Course permission for the applicable term. "
            "Placement adds no credit."
        )


class SemesterRoutes(Model):
    """Grade groups unique to one publication. Never an enrollment waiver."""

    additional: list[list[CourseCode]] = Field(min_length=1)
    additional_grade: Literal["C", "D"] = "C"
    omitted: list[list[CourseCode]] = Field(default_factory=list)
    question: str = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def groups(self) -> Self:
        seen = set()
        for floor, groups in ((self.additional_grade, self.additional), ("C", self.omitted)):
            for group in groups:
                key = floor, frozenset(group)
                if not group or len(set(group)) != len(group) or key in seen:
                    raise ValueError("List each nonempty grade group once")
                seen.add(key)
        return self

    def semester_only(self, codes: set[str]) -> bool:
        return any(set(group) <= codes for group in self.additional)

    def catalog_only(self, codes: set[str]) -> bool:
        return any(set(group) <= codes for group in self.omitted)


class Registration(Course):
    placement: MathPlacement | None = Field(default=None, exclude_if=lambda v: v is None)
    semester_routes: SemesterRoutes | None = Field(default=None, exclude_if=lambda v: v is None)
    semester_corequisite: CourseCode | None = Field(default=None, exclude_if=lambda v: v is None)
    id: Identifier
    rule: Predicate
    source_id: Identifier
    locator: str
    supplemental: list[Identifier] = Field(default_factory=list)
    coverage: Literal["current", "prior_edition", "unconfirmed"]
    note: str = ""
    campus_restriction: CampusRestriction | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    topic_specific: bool = False
    gpa: GpaMinimum | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def enrollment_rule(self) -> Predicate:
        """Keep the catalog predicate intact for source comparison."""
        if not self.semester_corequisite:
            return self.rule
        return Predicate(
            operator="all_of",
            children=[self.rule, Predicate(operator="same_term", course=self.semester_corequisite)],
        )

    def pairing_applies(self, course: str | None) -> bool:
        return bool(course and course in (PAIRS.get(self.code), self.semester_corequisite))


class Rulebook(Model):
    version: str
    edition: str
    courses: dict[CourseCode, Registration]
    sources: dict[Identifier, Source]

    def source_for(self, entry: Registration) -> Source | None:
        source = self.sources.get(entry.source_id)
        return source.located(entry.locator) if source else None

    def semester_source(self, course: str, term: str) -> Source | None:
        key, _ = locator(term_code(term), course)
        source = self.sources.get(key)
        if source and source.effective_from == source.effective_until == term:
            return source
        return None

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        ids = set()
        if self.edition != CURRENT:
            raise ValueError("Expected the active registration rule set")
        self.sources = {key: source.located() for key, source in self.sources.items()}
        for code, entry in self.courses.items():
            if code != entry.code or entry.id in ids or entry.source_id not in self.sources:
                raise ValueError("Invalid registration entry or source")
            if set(entry.supplemental) - self.sources.keys():
                raise ValueError("Missing supplemental registration source")
            if entry.semester_corequisite and (
                entry.semester_corequisite == code or entry.semester_corequisite not in self.courses
            ):
                raise ValueError("A semester corequisite needs a separate registration entry")
            source = self.sources[entry.source_id]
            entry.detail_url = self.source_for(entry).url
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
        for prereq, strict in required(entry.enrollment_rule).items():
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
    crn: str | None = None,
) -> bool:
    return any(
        ex.kind == kind
        and code in ex.courses
        and (not ex.crn or ex.crn == crn)
        and ex.active(term)
        and (not specific or bool(ex.topic.strip()))
        and (not ex.topic or ex.topic.casefold() == topic.casefold())
        and (not ex.rule or ex.rule == rule)
        for ex in approvals
    )


def topic_override(approvals: list[Approval], course: str, term: str, topic: str) -> int | None:
    """Resolve a repeat override for one additional registration in the same semester."""
    for i, decision in enumerate(approvals, 1):
        if (
            decision.kind == "repeat"
            and decision.courses == [course]
            and decision.start == term == decision.until
            and decision.topic
            and decision.topic.casefold() == topic.casefold()
            and decision.active(term)
        ):
            return i
    return None


def gpa_bases(
    entry: Registration, term: str, topic: str, decisions: list[Approval]
) -> tuple[list[GpaBasis], list[int]]:
    if not entry.gpa:
        return [], []
    if entry.gpa.basis == "institutional":
        return ["institutional"], []
    active = {
        i: ex.gpa_basis
        for i, ex in enumerate(decisions, 1)
        if ex.gpa_basis and permitted([ex], "permission", entry.code, term, topic, entry.id)
    }
    if len(set(active.values())) == 1:
        return [next(iter(active.values()))], list(active)
    return ["institutional", "cumulative"], list(active)


def section_approval(approvals: list[Approval], section: Section | None, rule: str) -> int | None:
    """A CRN-limited decision cannot authorize a registration predicate."""
    if not section or not (section.permission or section.status == "permission"):
        return None
    for number, decision in enumerate(approvals, 1):
        if permitted(
            [decision],
            "permission",
            section.course,
            section.term,
            section.topic,
            rule,
            crn=section.crn,
        ):
            return number
    return None


def campus_obstacle(restriction: CampusRestriction | None, online_learner: bool) -> str | None:
    if restriction == "main" and online_learner:
        return "excludes students with Online Learner status"
    if restriction == "online_learner" and not online_learner:
        return "requires official Online Learner status"
    return None


def section_obstacle(
    section: Section,
    approvals: list[Approval],
    rule: str,
    *,
    strict: bool,
    waitlist: bool,
    online_learner: bool = False,
    allow_unknown: bool = True,
) -> str | None:
    if reason := campus_obstacle(section.campus_restriction, online_learner):
        return reason
    if online_learner and section.requires_presence:
        return "requires an on-site visit that conflicts with Online Learner status"
    if online_learner and not allow_unknown and section.delivery == "unknown":
        return "needs confirmation of a fully online format"
    if section.status in {"full", "closed", "canceled"}:
        return f"is {section.status}"
    if section.status == "waitlisted" and not waitlist:
        return "is waitlisted and the plan excludes waitlists"
    if strict and (section.status != "open" or not section.timing_known):
        return "needs a confirmed open seat and verified timing"
    if (section.permission or section.status == "permission") and section_approval(
        approvals, section, rule
    ) is None:
        return "needs section permission"
    return None


def prerequisite_routes(
    leaf: Predicate,
    entry: Registration,
    term: str,
    approvals: list[Approval],
    notes: list[str] | None = None,
):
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
            if issue := ex.level_issue:
                if notes is not None and issue not in notes:
                    notes.append(issue)
                continue
            yield ex.courses, ex


def _credit_basis(row: Attempt, substituted: bool) -> tuple[bool, str | None]:
    """Return eligibility and the edition used if the instruction term lacks an entry."""
    if row.noncredit:
        return False, None
    amounts = published_hours(row)
    if amounts is not None:
        return row.credits in amounts, None
    if row.credit_confirmed and row.evidence:
        return True, None
    entry = rulebook().courses.get(row.course)
    if entry and entry.coverage in ("current", "prior_edition"):
        return row.credits in (entry.credits, *entry.variable), rulebook().sources[
            entry.source_id
        ].edition
    return substituted, None


def registration_credit(row: Attempt, *, substituted: bool = False) -> bool:
    return _credit_basis(row, substituted)[0]


def meets_grade(row: Attempt, minimum: GradeFloor, *, substituted: bool = False) -> bool:
    return (
        row.earned
        and row.grade_strength >= POINTS[minimum]
        and registration_credit(row, substituted=substituted)
    )


ENROLLED_GRADES = frozenset({"A", "B", "C", "D", "F", "I", "IP", "NR", "P", "S", "U", None})


def enrolled_together(row: Attempt) -> bool:
    """Section 2.8 tests same-term registration, independently of eventual credit."""
    return row.resident and not row.renewal and row.grade in ENROLLED_GRADES


def advising_caution(code: str) -> bool:
    return any(code in source.cautions for source in policy_sources())


class PrerequisiteMatch(Model):
    """One contributing attempt. A substitution can require several attempts."""

    required: CourseCode
    timing: Timing
    minimum_grade: GradeFloor
    attempt_id: Identifier
    course: CourseCode
    term: Term
    grade: Grade | None
    approval: int | None = Field(default=None, ge=1, le=100)


@dataclass
class _Proof:
    unmet: list[str] = field(default_factory=list)
    matches: list[PrerequisiteMatch] = field(default_factory=list)
    clearances: list[int] = field(default_factory=list)


class Evidence(Model):
    rule_id: str
    course: CourseCode
    term: Term
    qualified: bool | None
    coverage: Literal["current", "prior_edition", "unconfirmed"]
    condition: str
    unmet: list[str]
    used: list[CourseCode]
    matches: list[PrerequisiteMatch] = Field(default_factory=list)
    clearances: list[int] = Field(default_factory=list)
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
    *,
    standing: str | None = None,
    online_learner: bool = False,
) -> Evidence:
    """Replay one course from posted or explicitly projected attempts, without CP-SAT."""
    entry = entry or rulebook().courses.get(course)
    when = term_number(term)
    historical = when < term_number(FIRST_TERM)
    if entry is None and not historical and (source := stem_source(course, term)):
        return Evidence(
            rule_id=source.source_id,
            course=course,
            term=term,
            qualified=False,
            coverage="unconfirmed",
            condition="The catalog excludes STEM majors from this course.",
            unmet=[
                f"{course} excludes STEM majors. Ask advising to verify any exception for BSCS."
            ],
            used=[],
            notes=["Assumes the 2026–27 registration rules continue."]
            if when > term_number(LAST_TERM)
            else [],
            source=source,
        )
    if entry is None or historical:
        listing = None if historical else rulebook().semester_source(course, term)
        return Evidence(
            rule_id="unconfirmed",
            course=course,
            term=term,
            qualified=False,
            coverage="unconfirmed",
            condition="Registration details unavailable",
            unmet=[
                PAST_REGISTRATION
                if historical
                else "Confirm the current course and eligibility with KSU."
            ],
            used=[],
            notes=[listing.finding] if listing else [],
            source=None,
            supplemental=[listing] if listing else [],
        )
    before = [r for r in rows if r.earned and term_number(r.term) < when]
    same = [
        r
        for r in rows
        if r.course != course and term_number(r.term) == when and enrolled_together(r)
    ]
    notes = [entry.note] if entry.note else []
    if entry.coverage != "current":
        notes.append("Check current registration rules. This course has partial evidence.")
    if entry.coverage == "current" and when > term_number(LAST_TERM):
        notes.append("Assumes the 2026–27 registration rules continue.")

    def clearance(kind: str) -> int | None:
        for index, decision in enumerate(approvals, 1):
            if permitted(
                [decision],
                kind,
                course,
                term,
                topic,
                entry.id,
                specific=kind == "permission" and entry.topic_specific,
            ):
                return index
        return None

    def checked(row: Attempt, substituted: bool = False) -> bool:
        valid, fallback = _credit_basis(row, substituted)
        if valid and not fallback:
            return True
        message = f"Confirm the {row.credits} credits for {row.course} in {row.term}. "
        if valid:
            message += f"Registration assumes the value listed for this code in {fallback}."
        else:
            message += "They do not have matching course evidence for this registration check."
        if message not in notes:
            notes.append(message)
        return valid

    shortfalls = []

    def course_credit(node: Predicate) -> _Proof:
        pool = (
            before
            if node.operator == "prior"
            else same
            if node.operator == "same_term"
            else before + same
        )
        for route, ex in prerequisite_routes(node, entry, term, approvals, notes):
            matched = []
            for code in route:
                options = [
                    r
                    for r in pool
                    if r.course == code
                    and (r.term == term or r.grade_strength >= POINTS[node.minimum_grade])
                    and checked(r, ex is not None)
                    and (not ex or not ex.topic or ex.topic.casefold() == r.topic.casefold())
                ]
                if not options:
                    break
                # Use the first qualifying attempt, unless the decision needs
                # the larger credit value of another qualifying attempt.
                matched.append(
                    min(
                        options,
                        key=lambda r: (
                            -r.credits if ex and ex.credits else 0,
                            term_number(r.term),
                            -r.grade_strength,
                            r.id,
                        ),
                    )
                )
            else:
                if ex and ex.credits:
                    excluded, _ = dual_credit({r.course: r for r in matched}, approvals)
                    hours = sum(r.credits for r in matched if r.course not in excluded)
                    if hours < ex.credits:
                        shortfalls.append(
                            f"The substitution for {node.course} requires {ex.credits} distinct credit "
                            f"hours. The qualifying courses supply {hours} after exclusions."
                        )
                        continue
                return _Proof(
                    matches=[
                        PrerequisiteMatch(
                            required=node.course,
                            timing=node.operator,
                            minimum_grade=node.minimum_grade,
                            attempt_id=r.id,
                            course=r.course,
                            term=r.term,
                            grade=r.grade,
                            approval=approvals.index(ex) + 1 if ex else None,
                        )
                        for r in matched
                    ]
                )
        if entry.pairing_applies(node.course) and (number := clearance("pairing")):
            return _Proof(clearances=[number])
        return _Proof(unmet=[node.describe()])

    def check(node: Predicate) -> _Proof:
        if node.operator == "permission":
            number = clearance("permission")
            return _Proof(clearances=[number]) if number else _Proof(unmet=[node.note])
        if node.operator in {"standing", "earned"}:
            snapshot = posted_gpa(before, approvals=approvals)
            institutional = node.operator == "standing"
            counted = {
                line.attempt_id
                for line in snapshot.ledger
                if (line.instruction_hours if institutional else line.earned_hours)
            }
            earned = sum(row.credits for row in before if row.id in counted and checked(row))
            basis = "KSU instruction" if institutional else "total"
            notes.append(f"Counted {earned} earned {basis} hours before {term}.")
            if snapshot.ambiguities:
                notes.append(
                    "Confirm credit after repeats, exclusions or Academic Renewal with the Registrar."
                )
            return (
                _Proof()
                if earned >= node.hours
                else _Proof(unmet=[f"{node.describe()} ({earned} counted)"])
            )
        if node.course:
            return course_credit(node)
        outcomes = [check(child) for child in node.children]
        if node.operator == "any_of":
            valid = [p for p in outcomes if not p.unmet]
            if not valid:
                return _Proof(unmet=[node.describe()])
            # Prefer a shared route to a disputed one when both are available.
            if review := entry.semester_routes:
                for option in valid:
                    if not review.catalog_only(
                        {m.required for m in option.matches}
                    ) or review.semester_only({m.course for m in option.matches}):
                        return option
            return valid[0]
        return _Proof(
            unmet=[u for part in outcomes for u in part.unmet],
            matches=[m for part in outcomes for m in part.matches],
            clearances=[n for part in outcomes for n in part.clearances],
        )

    rule = entry.enrollment_rule
    proof = check(rule)
    if proof.unmet:
        notes.extend(dict.fromkeys(shortfalls))
    if entry.placement and not proof.matches:
        notes.append(entry.placement.describe())
    if entry.permission and not any(p.operator == "permission" for p in rule.leaves()):
        if number := clearance("permission"):
            proof.clearances.append(number)
        else:
            proof.unmet.append("Document department permission for " + course)
    condition = (
        f"Current registration requirements are unconfirmed for {course}."
        if entry.coverage == "unconfirmed"
        else rule.describe()
    )
    if entry.campus_restriction:
        condition += (
            ". Excludes Online Learner status"
            if entry.campus_restriction == "main"
            else ". Requires Online Learner status"
        )
        if issue := campus_obstacle(entry.campus_restriction, online_learner):
            proof.unmet.append(f"{course} {issue}.")
    if online_learner:
        notes.append(
            "Online Learner status requires a fully online section. Check campus restrictions before registration."
        )
    if entry.gpa:
        requirement = entry.gpa
        condition += ". " + requirement.describe()
        if requirement.good_standing and standing and standing != "good":
            proof.unmet.append("Good academic standing is required for this course.")
        bases, decisions = gpa_bases(entry, term, topic, approvals)
        proof.clearances.extend(decisions)
        if len(bases) == 2:
            notes.append(
                "The GPA basis is unclear. Checking both KSU GPAs until one basis is documented "
                "in a course permission."
            )
        prior = [row for row in rows if term_number(row.term) < when]
        snapshot = posted_gpa(prior, approvals=approvals)
        unknown = unconfirmed_grades(prior)
        for basis in bases:
            totals = getattr(snapshot, basis)
            minimum = f"{requirement.hundredths / 100:.2f}"
            label = f"{basis.capitalize()} GPA before {term}"
            if any(line.attempt_id in unknown and getattr(line, basis) for line in snapshot.ledger):
                proof.unmet.append(f"{label} needs verified hours to check the {minimum} minimum.")
            elif not totals.hours:
                proof.unmet.append(f"{label} is undefined. The minimum is {minimum}.")
            elif 100 * totals.quality_points < requirement.hundredths * totals.hours:
                proof.unmet.append(f"{label} is {totals.display}. The minimum is {minimum}.")
            else:
                notes.append(f"{label} is {totals.display} against a minimum of {minimum}.")
        if snapshot.ambiguities:
            notes.append("Check repeat exclusions and the GPA used for this registration with KSU.")
    book = rulebook()
    supplemental = [book.sources[key] for key in entry.supplemental]
    if (
        topic
        and sum(
            r.course == course and r.term == term and r.resident and r.repeat_credit for r in rows
        )
        > 1
    ):
        supplemental.append(book.sources["registration.duplicate"])
        if override := topic_override(approvals, course, term, topic):
            proof.clearances.append(override)
            notes.append(
                f"Department repeat override {override} covers this additional topic in {term}."
            )
    if online_learner or entry.campus_restriction:
        supplemental.append(book.sources["registration.campus"])
    if entry.semester_corequisite:
        notes.append(
            f"Owl Express lists {entry.semester_corequisite} as a same-term corequisite. "
            "The lecture catalog entry omits it. Confirm any exception for a previous lab with the department."
        )
    projected = when > term_number(LAST_TERM) and (
        entry.campus_restriction or entry.semester_corequisite
    )
    semester_term = LAST_TERM if projected else term
    if semester := book.semester_source(course, semester_term):
        supplemental.append(semester)
        if semester.review_state == "unavailable" or entry.coverage == "unconfirmed":
            notes.append(semester.finding)
    if review := entry.semester_routes:
        required = {m.required for m in proof.matches}
        actual = {m.course for m in proof.matches}
        # A scoped decision can satisfy the published requirement with the semester
        # route. An unrelated permission may still be pending, as for CS 4492.
        concurrent = {
            node.course
            for node in entry.rule.leaves()
            if node.operator in {"prior_or_same", "same_term"}
        }
        available = eligible_codes(before, review.additional_grade) | {
            r.course for r in same if r.course in concurrent
        }
        unresolved = (
            proof.unmet
            and (not (required - {entry.semester_corequisite}) or not entry.permission)
            and review.semester_only(available)
        )
        if not review.semester_only(actual) and (review.catalog_only(required) or unresolved):
            notes.append(review.question)
            if unresolved:
                referenced = {
                    code
                    for route in review.additional
                    if set(route) <= available
                    for code in route
                    if code not in book.courses
                }
                for code in sorted(referenced):
                    if detail := book.semester_source(code, term):
                        supplemental.append(detail)
    if course.split()[0] in CCSE:
        bypass = False
        if (
            course == "CSE 1322"
            and not any(m.required.startswith("MATH ") for m in proof.matches)
            and (
                question := trigonometry_question(eligible_codes(before) | {a.course for a in same})
            )
        ):
            notes.append(question)
            bypass = True
        transferred = {a.id for a in before if a.origin == "transfer"}
        if any(match.approval and match.attempt_id in transferred for match in proof.matches):
            notes.append(
                "CCSE cautions that a transfer substitution may still trigger a prerequisite error. "
                "Confirm the registration bypass with CCSE."
            )
            bypass = True
        if bypass:
            supplemental.append(book.sources[CCSE_BYPASS])
    if any(node.operator in {"prior_or_same", "same_term"} for node in rule.leaves()):
        timing = next(
            (s for s in policy_sources() if s.source_id == f"registration.{CURRENT}"), None
        )
        if timing is None:
            raise ValueError("Registration timing evidence is unavailable")
        supplemental.append(timing.citation())
    for match in proof.matches:
        if match.term == term and POINTS.get(match.grade, 0) < POINTS[match.minimum_grade]:
            notes.append(
                f"{match.course} counts as same-term enrollment only. "
                "Recheck credit and later prerequisites when its grade is final."
            )
    return Evidence(
        rule_id=entry.id,
        course=course,
        term=term,
        qualified=None if entry.coverage == "unconfirmed" and not proof.unmet else not proof.unmet,
        coverage=entry.coverage,
        advising_caution=advising_caution(course),
        condition=condition,
        unmet=proof.unmet,
        used=list(dict.fromkeys(m.course for m in proof.matches)),
        matches=proof.matches,
        clearances=list(dict.fromkeys(proof.clearances)),
        notes=notes,
        source=rulebook().source_for(entry),
        supplemental=supplemental,
    )


def registration_questions(
    rows: list[Attempt],
    approvals: list[Approval],
    terms: list[str],
    *,
    targets: set[str] | None = None,
) -> list[str]:
    """Only raise course-specific registration conflicts that can affect the chosen pathway."""
    if not rows:
        return []
    codes = eligible_codes(rows)
    chosen = targets if targets is not None else {"SWE 3313", "MATH 2345", "CSE 1322"}
    questions = []
    for course in sorted(chosen - codes):
        entry = rulebook().courses.get(course)
        if not entry:
            continue
        if course == "CSE 1322":
            question = trigonometry_question(codes)
        elif (review := entry.semester_routes) and (
            review.semester_only(eligible_codes(rows, review.additional_grade))
            or review.catalog_only(codes)
        ):
            question = review.question
        else:
            continue
        if question and any(
            question in enrollment_check(course, term, rows, approvals, entry).notes
            for term in terms
        ):
            questions.append(question)
    return questions
