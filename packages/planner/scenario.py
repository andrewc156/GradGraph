"""Immutable inputs to a real degree solve. Each change produces a new request."""

from typing import Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from .audit_types import AuditRequest
from .gpa import posted_gpa
from .records import CourseCode, Identifier, Letter, Model, Term, UniqueMap, term_at, term_number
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
Standing = Literal["good", "warning", "probation", "dismissed"]


class PlanSettings(Model):
    start: Term = "Spring 2027"
    terms: int = Field(default=12, ge=1, le=21, strict=True)
    cap: int = Field(default=18, ge=1, le=30, strict=True)
    summer_cap: int = Field(default=13, ge=1, le=30, strict=True)
    minimum: int = Field(default=0, ge=0, le=30, strict=True)
    summer: StrictBool = True
    caps: UniqueMap[Term, StrictInt] = Field(default_factory=dict, max_length=21)
    standing: UniqueMap[Term, Standing] = Field(default_factory=dict, max_length=21)
    blocked: list[Term] = Field(default_factory=list, max_length=21)
    deadline: Term | None = None
    objective: Objective = "earliest"
    pins: UniqueMap[CourseCode, Term] = Field(default_factory=dict, max_length=80)
    excluded: list[CourseCode] = Field(default_factory=list, max_length=200)
    forbidden: list[CourseTerm] = Field(default_factory=list, max_length=200)
    requested: list[CourseCode] = Field(default_factory=list, max_length=80)
    requested_after: UniqueMap[CourseCode, Term] = Field(default_factory=dict, max_length=80)
    assume_offered: list[CourseTerm] = Field(default_factory=list, max_length=200)
    strict_terms: list[Term] = Field(default_factory=list, max_length=21)
    online_learner: bool = Field(default=False, strict=True)
    waitlist: StrictBool = False
    allow_unknown: StrictBool = True
    grade: Letter = "B"
    grades: UniqueMap[CourseCode, Letter] = Field(default_factory=dict, max_length=100)
    section_locks: UniqueMap[CourseCode, Identifier] = Field(default_factory=dict, max_length=100)
    fixed: list[FixedWork] = Field(default_factory=list, max_length=60)
    flexible: list[FlexibleWork] = Field(default_factory=list, max_length=21)
    travel: Travel = Field(default_factory=Travel)
    earliest_start: Minute = 0
    hard_start: StrictBool = False
    avoid_days: list[Weekday] = Field(default_factory=list, max_length=7)
    preferred_campus: Literal["Kennesaw", "Marietta"] | None = None
    preferred_delivery: Delivery | None = None
    avoid_summer: StrictBool = False
    prefer_program: StrictBool = False
    time_limit: float = Field(default=6, ge=0.001, le=60, strict=True)
    seed: int = Field(default=0, ge=0, le=2147483647, strict=True)

    @property
    def calendar(self) -> list[str]:
        return [term_at(term_number(self.start) + i) for i in range(self.terms)]

    def satisfies_request(self, course: str, term: str) -> bool:
        after = self.requested_after.get(course)
        return course in self.requested and (not after or term_number(term) > term_number(after))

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
            *self.standing,
            *self.blocked,
            *self.pins.values(),
            *self.requested_after.values(),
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
        if self.requested_after.keys() - set(self.requested):
            raise ValueError("Only requested courses can have a delay condition")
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


def standing_for(request: PlanRequest, term: str) -> Standing | Literal["low_gpa"] | None:
    """Apply reported status before making a conservative first-term assumption."""
    prefs = request.settings
    if term in prefs.standing:
        return prefs.standing[term]
    if term == prefs.start:
        totals = posted_gpa(
            request.record.attempts, request.record.as_of, approvals=request.record.approvals
        ).institutional
        if totals.quality_points < 2 * totals.hours:
            return "low_gpa"
    earlier = (t for t in prefs.standing if term_number(t) < term_number(term))
    last = max(earlier, key=term_number, default=None)
    if last and prefs.standing[last] == "dismissed":
        return "dismissed"
    return None


def load_notes(request: PlanRequest) -> list[str]:
    prefs = request.settings
    notes = []
    if standing_for(request, prefs.start) == "low_gpa":
        notes.append(
            f"The posted institutional GPA is below 2.00. For {prefs.start} the plan assumes "
            f"the restricted cap of {credit_limit(request, prefs.start)} credits. Confirm academic standing."
        )
    for term in sorted(prefs.standing, key=term_number):
        standing = prefs.standing[term]
        if standing == "dismissed":
            notes.append(
                f"Dismissed in {term}. Enrollment stops until a new standing is entered. "
                "Any return assumes KSU has approved readmission."
            )
        else:
            notes.append(
                f"{term} uses {standing} standing with a limit of {credit_limit(request, term)} credits."
            )
    if notes:
        notes.append(
            "Unspecified later terms assume normal load limits unless dismissal is still in effect. "
            "Enter each restricted term. KSU determines changes in standing."
        )
    for decision in request.record.approvals:
        if (
            decision.kind == "overload"
            and decision.start in prefs.calendar
            and decision.active(decision.start)
        ):
            notes.append(
                f"Confirm the documented {decision.start} overload with the Registrar. "
                "The ordinary approval route requires a 3.50 institutional GPA and a chair recommendation above 21 credits (15 in summer)."
            )
    return notes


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
    status = standing_for(request, term)
    if status == "dismissed":
        return 0
    if status in {"warning", "probation", "low_gpa"}:
        return min(desired, 9 if summer else 13)
    return min(desired, max([usual, *approvals]))
