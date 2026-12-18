"""Serialized evidence shared by the planner, CLI, client and independent checker."""

from typing import Literal

from pydantic import Field

from .audit_types import AuditView
from .enrollment import Evidence
from .graduation import Check
from .k_credit import KCreditQuestion
from .records import Attempt, Model, Term
from .schedule import Availability, Week

Status = Literal["optimal", "feasible", "infeasible", "incomplete", "invalid", "timeout", "error"]


class SolveVersion(Model):
    degree: str
    registration: str
    forecast: str
    sections: str | None
    policies: str
    solver: str
    seed: int
    time_limit: float


class Placement(Model):
    attempt: Attempt
    title: str
    requirements: list[str]
    reason: str
    offering: Availability
    enrollment: Evidence
    crn: str | None
    section_approval: int | None = Field(default=None, ge=1, le=100, exclude_if=lambda v: v is None)
    warnings: list[str]


class ObjectiveResult(Model):
    metric: str
    value: int = Field(strict=True, ge=0)
    bound: float = Field(strict=True, ge=0)
    proven: bool = Field(strict=True)


class Repair(Model):
    change: str
    finish: Term | None
    settings: dict[str, str | int | bool | None]
    status: Status


class PlanResult(Model):
    status: Status
    label: str
    version: SolveVersion
    validated: bool = False
    complete_weeks: list[Term] = Field(default_factory=list)
    travel_review_terms: list[Term] = Field(default_factory=list)
    finish: Term | None = None
    finish_index: int | None = None
    assignments: list[Placement] = Field(default_factory=list)
    weeks: list[Week] = Field(default_factory=list)
    loads: dict[Term, int] = Field(default_factory=dict)
    audit: AuditView | None = None
    checks: list[Check] = Field(default_factory=list)
    k_credit: list[KCreditQuestion] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    limits: list[str] = Field(default_factory=list)
    objectives: list[ObjectiveResult] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    repairs: list[Repair] = Field(default_factory=list)
    diagnostic: str | None = None
    solve_seconds: float = 0
