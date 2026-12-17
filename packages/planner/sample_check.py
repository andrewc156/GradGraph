"""Typed synthetic fixture and an independent check of serialized plans."""

from datetime import time
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

Term = Annotated[int, Field(strict=True, ge=0, le=3)]
Caps = Annotated[list[Annotated[int, Field(strict=True, ge=0)]], Field(min_length=4, max_length=4)]


class Meeting(BaseModel):
    days: set[str]
    start: time
    end: time
    campus: str


class Section(Meeting):
    id: str
    course: str
    term: Term


class Course(BaseModel):
    title: str
    credits: int
    offered: list[Term]


class Rule(BaseModel):
    id: str
    before: str
    course: str
    kind: Literal["prior", "by"]


class SampleData(BaseModel):
    version: str
    terms: list[str] = Field(min_length=4, max_length=4)
    caps: Caps
    completed_credits: int
    satisfied: list[str]
    assumptions: list[str]
    courses: dict[str, Course]
    rules: list[Rule]
    morning_cutoff: time
    work: Meeting
    sections: list[Section]

    @model_validator(mode="after")
    def check_references(self) -> Self:
        if len({rule.id for rule in self.rules}) != len(self.rules):
            raise ValueError("Duplicate rule ID")
        for rule in self.rules:
            if rule.course not in self.courses or (
                rule.before not in self.courses and rule.before not in self.satisfied
            ):
                raise ValueError(f"Unknown course in {rule.id}")
        for section in self.sections:
            if (
                section.course not in self.courses
                or section.term not in self.courses[section.course].offered
            ):
                raise ValueError(f"Unknown offering for {section.id}")
        return self


SAMPLE = SampleData.model_validate_json(
    (Path(__file__).resolve().parents[2] / "fixtures/sample.json").read_bytes()
)


class SampleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    summer: bool = True
    hard_mornings: bool = False
    work: bool = True
    pins: dict[str, Term] = Field(default_factory=dict)
    deadline: Term | None = None
    caps: Caps = Field(default_factory=SAMPLE.caps.copy)

    @field_validator("pins")
    @classmethod
    def known_courses(cls, pins: dict[str, Term]) -> dict[str, Term]:
        if pins.keys() - SAMPLE.courses.keys():
            raise ValueError("Pin a course in the sample")
        return pins


class Assignment(BaseModel):
    model_config = ConfigDict(strict=True)

    course: str
    title: str
    term: Term
    credits: int
    section: str | None


class SampleResult(BaseModel):
    status: Literal["optimal", "infeasible", "feasible", "unknown", "error"]
    finish: Term | None = None
    assignments: list[Assignment] = Field(default_factory=list)
    validated: bool = False
    explanation: str
    rule_ids: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    repair_finish: Term | None = None
    fixture_version: str = SAMPLE.version


def check_sample(request: SampleRequest, serialized: dict) -> list[str]:
    """Recompute feasibility from the exact payload sent to the client."""
    try:
        plan = SampleResult.model_validate(serialized)
    except ValidationError:
        return ["Invalid plan format"]
    if plan.status not in ("optimal", "feasible"):
        return ["No plan to validate"]
    by_course = {row.course: row for row in plan.assignments}
    if len(plan.assignments) != len(SAMPLE.courses) or by_course.keys() != SAMPLE.courses.keys():
        return ["Each remaining course must appear exactly once"]

    errors = []
    loads = [0] * len(SAMPLE.terms)
    for course, row in by_course.items():
        spec = SAMPLE.courses[course]
        if (row.title, row.credits) != (spec.title, spec.credits):
            errors.append(f"Incorrect course details for {course}")
        loads[row.term] += spec.credits
        if row.term not in spec.offered or (row.term == 1 and not request.summer):
            errors.append(f"Unavailable term for {course}")
        if course in request.pins and request.pins[course] != row.term:
            errors.append(f"Broken pin for {course}")

        options = [s for s in SAMPLE.sections if s.course == course and s.term == row.term]
        if not options and row.section is None:
            continue
        section = next((s for s in options if s.id == row.section), None)
        if section is None:
            errors.append(f"Invalid section for {course}")
            continue
        if request.hard_mornings and section.start < SAMPLE.morning_cutoff:
            errors.append(f"Early start for {course}")
        work = SAMPLE.work
        if (
            request.work
            and not work.days.isdisjoint(section.days)
            and max(work.start, section.start) < min(work.end, section.end)
        ):
            errors.append(f"Work overlap for {course}")

    for rule in SAMPLE.rules:
        if rule.before in SAMPLE.satisfied:
            continue
        before = by_course[rule.before].term
        after = by_course[rule.course].term
        if before > after or (rule.kind == "prior" and before == after):
            errors.append(rule.id)
    if SAMPLE.completed_credits + sum(loads) != 120:
        errors.append("Incorrect degree credit total")
    for term, load in enumerate(loads):
        if load > request.caps[term]:
            errors.append(f"Over credit cap in {SAMPLE.terms[term]}")
    finish = max(row.term for row in plan.assignments)
    if finish != plan.finish or (request.deadline is not None and finish > request.deadline):
        errors.append("Incorrect finish or missed deadline")
    return errors
