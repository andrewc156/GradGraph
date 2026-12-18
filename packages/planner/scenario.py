"""Immutable inputs to a real degree solve. Each change produces a new request."""

from typing import Literal, Self

from pydantic import Field, model_validator

from .audit_types import AuditRequest
from .records import CourseCode, Identifier, Letter, Model, Term, term_at, term_number
from .schedule import (
    CourseTerm,
    Delivery,
    FixedWork,
    FlexibleWork,
    Minute,
    SectionSnapshot,
    Travel,
    Weekday,
)

Objective = Literal["earliest", "balanced", "trips"]


class PlanSettings(Model):
    start: Term = "Spring 2027"
    terms: int = Field(default=12, ge=1, le=21, strict=True)
    cap: int = Field(default=18, ge=1, le=30, strict=True)
    summer_cap: int = Field(default=13, ge=1, le=30, strict=True)
    minimum: int = Field(default=0, ge=0, le=30, strict=True)
    summer: bool = True
    caps: dict[Term, int] = Field(default_factory=dict, max_length=21)
    blocked: list[Term] = Field(default_factory=list, max_length=21)
    deadline: Term | None = None
    objective: Objective = "earliest"
    pins: dict[CourseCode, Term] = Field(default_factory=dict, max_length=80)
    excluded: list[CourseCode] = Field(default_factory=list, max_length=200)
    forbidden: list[CourseTerm] = Field(default_factory=list, max_length=200)
    requested: list[CourseCode] = Field(default_factory=list, max_length=80)
    assume_offered: list[CourseTerm] = Field(default_factory=list, max_length=200)
    strict_terms: list[Term] = Field(default_factory=list, max_length=21)
    waitlist: bool = False
    allow_unknown: bool = True
    grade: Letter = "B"
    grades: dict[CourseCode, Letter] = Field(default_factory=dict, max_length=100)
    section_locks: dict[CourseCode, Identifier] = Field(default_factory=dict, max_length=100)
    fixed: list[FixedWork] = Field(default_factory=list, max_length=60)
    flexible: list[FlexibleWork] = Field(default_factory=list, max_length=21)
    travel: Travel = Field(default_factory=Travel)
    earliest_start: Minute = 0
    hard_start: bool = False
    avoid_days: list[Weekday] = Field(default_factory=list, max_length=7)
    preferred_campus: Literal["Kennesaw", "Marietta"] | None = None
    preferred_delivery: Delivery | None = None
    avoid_summer: bool = False
    time_limit: float = Field(default=6, ge=0.001, le=60)
    seed: int = Field(default=0, ge=0, le=2147483647, strict=True)

    @property
    def calendar(self) -> list[str]:
        return [term_at(term_number(self.start) + i) for i in range(self.terms)]

    @model_validator(mode="after")
    def valid_schedule(self) -> Self:
        if self.objective != "earliest" and not self.deadline:
            raise ValueError("Choose a deadline for Balanced or Fewer trips")
        if term_number(self.calendar[-1]) >= 2100 * 3:
            raise ValueError("Choose a horizon ending before 2100")
        if any(c < 0 or c > 30 for c in self.caps.values()):
            raise ValueError("Each term cap must be between 0 and 30")
        terms = {
            *self.caps,
            *self.blocked,
            *self.pins.values(),
            *self.strict_terms,
            *(c.term for c in [*self.fixed, *self.flexible, *self.forbidden, *self.assume_offered]),
        }
        if self.deadline:
            terms.add(self.deadline)
        if terms - set(self.calendar):
            raise ValueError(
                "Keep deadlines, work, term settings and pins within the planning horizon"
            )
        if len({r.term for r in self.flexible}) != len(self.flexible):
            raise ValueError("One flexible job can be planned per term")
        if set(self.section_locks) - self.pins.keys():
            raise ValueError("Lock a section and its course term together")
        for shift in [*self.fixed, *self.flexible]:
            dates = shift.meeting if isinstance(shift, FixedWork) else shift
            if dates.first.year != int(shift.term.split()[1]):
                raise ValueError("Work dates must match the year of the chosen term")
        return self


class PlanRequest(Model):
    kind: Literal["degree"] = "degree"
    record: AuditRequest
    settings: PlanSettings = Field(default_factory=PlanSettings)
    snapshot: SectionSnapshot | None = None

    @model_validator(mode="after")
    def future_record(self) -> Self:
        first = term_number(self.settings.start)
        for row in self.record.attempts:
            if row.status == "completed" and (
                term_number(row.term) >= first
                or term_number(row.term) > term_number(self.record.as_of)
            ):
                raise ValueError(
                    "Start after all posted courses and include them in the audit date"
                )
            if row.status == "planned" and row.term not in self.settings.calendar:
                raise ValueError("Planned attempts must fall within the selected terms")
            if row.status == "in_progress" and term_number(row.term) > first:
                raise ValueError("Check when the in-progress course is being taken")
            if row.status != "completed" and row.grade not in {
                None,
                "IP",
                "I",
                "NR",
                "A",
                "B",
                "C",
                "D",
                "F",
            }:
                raise ValueError("Use a projected letter grade for unposted courses")
        for code, crn in self.settings.section_locks.items():
            if not self.snapshot or not any(
                s.course == code and s.crn == crn and s.term == self.settings.pins[code]
                for s in self.snapshot.sections
            ):
                raise ValueError("No matching section in the supplied snapshot")
        return self


def credit_limit(request: PlanRequest, term: str) -> int:
    prefs = request.settings
    summer = term.startswith("Summer")
    if term in prefs.blocked:
        return 0
    usual = 13 if summer else 18
    approvals = [
        ex.credits
        for ex in request.record.approvals
        if ex.kind == "overload" and ex.active(term) and ex.credits
    ]
    desired = prefs.caps.get(term, prefs.summer_cap if summer else prefs.cap)
    if summer and not prefs.summer:
        ongoing = sum(
            r.credits
            for r in request.record.attempts
            if r.term == term and r.status == "in_progress"
        )
        desired = min(desired, ongoing)
    return min(desired, max([usual, *approvals]))
