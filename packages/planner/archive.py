"""Restore private plan files only after checking their schema, evidence and reproducibility."""

from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from .catalog import catalog
from .history import Timeline
from .outcome import PlanResult
from .plan_check import PLAN_TEXT, check_plan
from .planning_data import versions
from .records import CourseCode, Model, Term
from .scenario import PlanRequest
from .solve import solve_plan


class Experiment(Model):
    action: Literal["delay", "forbid", "move"]
    course: CourseCode
    term: Term | None = None


class SavedPlan(Model):
    inputs: PlanRequest
    result: PlanResult | None = None


class PlanFile(SavedPlan):
    format: Literal["gradgraph.plan"]
    revision: Literal[1]
    timeline: Timeline
    baseline: SavedPlan | None = None
    experiments: list[Experiment] = Field(default_factory=list, max_length=50)

    @field_validator("revision", mode="before")
    @classmethod
    def exact_revision(cls, value: object) -> int:
        if type(value) is not int:
            raise ValueError("The revision must be an integer")
        return value

    @model_validator(mode="after")
    def one_record(self) -> Self:
        if self.baseline and self.baseline.inputs.record != self.inputs.record:
            raise ValueError("The baseline must use the same academic record")
        for request in (self.inputs, self.baseline.inputs if self.baseline else None):
            if request is not None:
                catalog(request.record.year).requirements(request.record.branch)
        return self


class Restored(Model):
    document: PlanFile
    notices: list[str]


def _verify(saved: SavedPlan, label: str, notices: list[str]) -> PlanResult | None:
    if saved.result is None:
        return None
    req = saved.inputs
    prior = saved.result
    if versions(req) != prior.version:
        notices.append(
            f"{label} used different data or solver settings. Only the inputs were loaded. Solve again to use the current revisions."
        )
        return None
    errors = check_plan(req, prior.model_dump(mode="json"))
    # Display-only changes are recoverable because the returned plan and all of its
    # explanations come from a fresh solve. Never reuse an imported recommendation.
    if not prior.validated or (errors and errors != [PLAN_TEXT]):
        raise ValueError(f"{label} failed independent verification. No record was replaced.")
    # An imported bound or explanation is not evidence of optimality. Only a new
    # solve can renew the proof. Never trust imported labels, URLs or warnings.
    fresh = solve_plan(req, repairs=False)
    if not fresh.validated:
        notices.append(
            f"{label} passed feasibility checks but the local solver could not reproduce a plan within its limit. Only the inputs were loaded."
        )
        return None
    if fresh.model_dump(exclude={"solve_seconds"}) != prior.model_dump(exclude={"solve_seconds"}):
        notices.append(
            f"{label} passed feasibility checks but the new solve differs. Review the updated assignments and evidence before relying on them."
        )
    return fresh


def restore(file: PlanFile) -> Restored:
    notices = []
    result = _verify(file, "Saved plan", notices)
    baseline = None
    if file.baseline:
        original = _verify(file.baseline, "Frozen baseline", notices)
        if original:
            baseline = SavedPlan(inputs=file.baseline.inputs, result=original)
    document = file.model_copy(update={"result": result, "baseline": baseline})
    return Restored(document=document, notices=notices)
