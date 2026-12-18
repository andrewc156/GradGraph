from typing import Literal, Self

from pydantic import Field, model_validator

from .catalog import CURRENT, YEARS, Branch, Rule
from .records import CourseCode, Identifier, Model, Record, Term, UniqueMap


class AuditRequest(Record):
    synthetic: bool = Field(default=False, strict=True)
    year: str = CURRENT
    branch: Branch = "general"
    as_of: Term = "Spring 2027"
    allocation_pins: UniqueMap[Identifier, Identifier] = Field(default_factory=dict)

    @model_validator(mode="after")
    def edition_and_pins(self) -> Self:
        if self.year not in YEARS:
            raise ValueError("Unknown catalog edition")
        if set(self.allocation_pins) - {a.id for a in self.attempts}:
            raise ValueError("Allocation pin references a missing attempt")
        return self


class Substitution(Model):
    """Identify the decision and all of its inputs, including excess hours."""

    approval: int = Field(ge=1, le=100)
    attempt_ids: list[Identifier] = Field(min_length=1, max_length=10)

    @property
    def key(self):
        return self.approval, tuple(self.attempt_ids)


class Allocation(Model):
    attempt_id: Identifier
    course: CourseCode
    rule_id: Identifier
    hours: int = Field(gt=0)
    reason: str
    applied_as: CourseCode
    authorization: str | None = None
    substitution: Substitution | None = None
    topic_approval: int | None = Field(default=None, ge=1, le=100, exclude_if=lambda x: x is None)

    @property
    def input_ids(self) -> list[str]:
        return self.substitution.attempt_ids if self.substitution else [self.attempt_id]


class Progress(Model):
    rule: Rule
    state: Literal["met", "unmet", "review", "waived"]
    applied: int
    missing: int
    evidence: list[Allocation]
    issues: list[str]
    waiver_approval: int | None = Field(default=None, ge=1, le=100, exclude_if=lambda x: x is None)
    progression_approval: int | None = Field(
        default=None, ge=1, le=100, exclude_if=lambda v: v is None
    )


class Unused(Model):
    attempt_id: Identifier
    hours: int
    reason: str


class ProgramAdvice(Model):
    rule_id: Identifier
    courses: list[CourseCode]
    source_id: Identifier
    text: str


def program_advice(progress: list[Progress]) -> list[ProgramAdvice]:
    """Review eligible core credit, including a lab posted only in its carryover."""
    notes = []
    for row in progress:
        advice = row.rule.guidance
        if not advice or row.state != "met":
            continue
        applied = {
            part.applied_as
            for p in progress
            if p.rule.id == row.rule.id or p.rule.donor == row.rule.id
            for part in p.evidence
        }
        if sum(set(group) <= applied for group in advice.groups) < advice.choose:
            notes.append(
                ProgramAdvice(
                    rule_id=row.rule.id,
                    courses=sorted(applied),
                    source_id=advice.source_id,
                    text=advice.text,
                )
            )
    return notes


class AuditView(Model):
    status: Literal["optimal", "feasible", "infeasible", "unknown", "error"]
    complete: bool
    validated: bool
    attempted: int
    earned: int
    in_progress: int
    applied: int
    remaining: int
    resident: int
    unused: list[Unused]
    progress: list[Progress]
    review: list[str]
    guidance: list[ProgramAdvice] = Field(default_factory=list, exclude_if=lambda rows: not rows)
