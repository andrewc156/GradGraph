"""A public schedule and an individual's time constraints in America/New_York."""

from datetime import date, timedelta
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, model_validator

from .records import CourseCode, Identifier, Model, Term, UniqueMap, transfer_elective

Weekday = Annotated[int, Field(ge=0, le=6, strict=True)]
Minute = Annotated[int, Field(ge=0, le=1440, strict=True)]
Campus = Literal["Marietta", "Kennesaw", "Online", "Other", "TBA"]
CampusRestriction = Literal["main", "online_learner"]
Delivery = Literal["in_person", "hybrid", "synchronous", "asynchronous", "online", "unknown"]
Seat = Literal["open", "waitlisted", "full", "closed", "canceled", "permission", "unknown"]


class Recurrence(Model):
    days: list[Weekday] = Field(min_length=1, max_length=7)
    first: date
    last: date
    exceptions: list[date] = Field(default_factory=list, max_length=180)
    campus: Campus

    @model_validator(mode="after")
    def valid_dates(self) -> Self:
        if not 0 <= (self.last - self.first).days <= 200:
            raise ValueError("Choose a date range within one term")
        if len(set(self.days)) != len(self.days):
            raise ValueError("List each weekday once, with Monday as 0")
        if any(day < self.first or day > self.last for day in self.exceptions):
            raise ValueError("Exception outside meeting dates")
        if not self.dates():
            raise ValueError("This pattern has no active dates")
        return self

    def dates(self) -> set[date]:
        day = self.first
        result = set()
        while day <= self.last:
            if day.weekday() in self.days:
                result.add(day)
            if day == self.last:
                break
            day += timedelta(days=1)
        return result.difference(self.exceptions)


class Meeting(Recurrence):
    start: Minute
    end: Minute

    @model_validator(mode="after")
    def positive(self) -> Self:
        if self.end <= self.start:
            raise ValueError("End time must follow start on the same local day")
        return self


class Section(Model):
    term: Term
    course: CourseCode
    crn: Identifier
    status: Seat
    delivery: Delivery
    meetings: list[Meeting] = Field(default_factory=list, max_length=16)
    part_of_term: str = Field(default="", max_length=60)
    arranged: StrictBool = False
    links: UniqueMap[CourseCode, list[Identifier]] = Field(default_factory=dict, max_length=8)
    credits: int | None = Field(default=None, ge=1, le=18, strict=True)
    topic: str = Field(default="", max_length=100)
    permission: StrictBool = False
    campus_restriction: CampusRestriction | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @property
    def requires_presence(self) -> bool:
        return self.delivery in {"in_person", "hybrid"} or any(
            event.campus not in {"Online", "TBA"} for event in self.meetings
        )

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if transfer_elective(self.course) or any(transfer_elective(c) for c in self.links):
            raise ValueError("A transfer elective posting cannot identify a KSU section")
        if self.campus_restriction == "online_learner" and self.requires_presence:
            raise ValueError("Check the delivery format for an Online Learner section")
        if self.delivery == "asynchronous" and (self.meetings or self.arranged):
            raise ValueError("Use hybrid or synchronous for sections with required meetings")
        if self.course in self.links or any(not v or len(v) > 200 for v in self.links.values()):
            raise ValueError("Links identify allowed CRNs for a different component")
        if self.delivery == "synchronous" and any(m.campus != "Online" for m in self.meetings):
            raise ValueError("Online synchronous meetings must meet online")
        if any(m.first.year != int(self.term.split()[1]) for m in self.meetings):
            raise ValueError("Meeting year does not match the term")
        return self

    @property
    def timing_known(self) -> bool:
        return self.delivery == "asynchronous" or (
            self.delivery not in {"online", "unknown"}
            and not self.arranged
            and bool(self.meetings)
            and all(m.campus not in {"Other", "TBA"} for m in self.meetings)
            and (
                self.delivery not in {"hybrid", "in_person"}
                or any(m.campus in {"Kennesaw", "Marietta"} for m in self.meetings)
            )
        )


class Coverage(Model):
    term: Term
    subject: str = Field(pattern="^[A-Z]{2,6}$")
    course: CourseCode | None = None
    complete: StrictBool = False

    @model_validator(mode="after")
    def same_subject(self) -> Self:
        if self.course and self.course.split()[0] != self.subject:
            raise ValueError("Course and covered subject differ")
        return self


class SectionSnapshot(Model):
    source: str = Field(min_length=1, max_length=240)
    snapshot_date: date
    sections: list[Section] = Field(default_factory=list, max_length=2500)
    coverage: list[Coverage] = Field(default_factory=list, max_length=500)
    synthetic: StrictBool = False

    def complete_for(self, course: str, term: str) -> bool | None:
        """An explicit course scope overrides its subject. None means no declaration."""
        subject = course.split()[0]
        coverage = {
            c.course: c.complete for c in self.coverage if c.term == term and c.subject == subject
        }
        return coverage.get(course, coverage.get(None))

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if len({(s.term, s.crn) for s in self.sections}) != len(self.sections):
            raise ValueError("Group all meetings of one section under one term and CRN")
        if len({(c.term, c.subject, c.course) for c in self.coverage}) != len(self.coverage):
            raise ValueError("Coverage has conflicting or duplicate rows")
        return self


class FixedWork(Model):
    term: Term
    label: str = Field(default="Work", min_length=1, max_length=48)
    meeting: Meeting


class FlexibleWork(Recurrence):
    term: Term
    earliest: Minute
    latest: Minute
    target_minutes: int = Field(ge=1, le=10080, strict=True)
    min_minutes: int = Field(ge=15, le=1440, strict=True)
    max_minutes: int = Field(ge=15, le=1440, strict=True)
    max_days: int = Field(ge=1, le=7, strict=True)
    grid: Literal[15, 20, 30, 60] = 30

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.earliest >= self.latest or self.min_minutes > self.max_minutes:
            raise ValueError("Check the shift window and duration bounds")
        if self.campus in {"TBA", "Other"}:
            raise ValueError("Choose the work location")
        if self.target_minutes % self.grid:
            raise ValueError("The weekly target must be an exact multiple of the grid")
        return self


class Travel(Model):
    between: int = Field(default=0, ge=0, le=300, strict=True)
    local: int = Field(default=0, ge=0, le=120, strict=True)
    hard: StrictBool = True


class Week(Model):
    term: Term
    sections: list[Section]
    fixed: list[FixedWork]
    shifts: list[Meeting]
    campus_days: int
    changes: int
    gaps: int
    travel_shortfall: int


class Availability(Model):
    state: Literal["scheduled", "forecast", "not_expected", "unknown", "assumed"]
    formats: list[Delivery] = Field(default_factory=list)
    complete: bool
    source: str
    snapshot_date: date | None
    detail: str


class CourseTerm(Model):
    course: CourseCode
    term: Term
