"""Evaluate editions on independent copies of the same student record."""

from typing import Literal

from pydantic import Field

from .audit import allocate
from .audit_types import AuditRequest
from .catalog import YEARS, Branch, catalog
from .history import Difference, Eligibility, Timeline, difference, eligibility
from .library import library
from .records import Model


class CatalogComparison(Model):
    kind: Literal["catalogs"] = "catalogs"
    record: AuditRequest
    timeline: Timeline = Field(default_factory=Timeline)
    general_if_missing: bool = False
    pair: tuple[str, str] | None = None


class ComparisonRow(Model):
    eligibility: Eligibility
    branch: Branch | None = None
    alternate: bool = False
    version: str | None
    coverage: dict[str, str]
    url: str
    applied: int | None = None
    delta: int | None = None
    unresolved: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    unused: list[str] = Field(default_factory=list)
    evidence: str
    finish: str | None = None


class ComparisonResult(Model):
    current: str
    rows: list[ComparisonRow]
    difference: Difference | None
    notes: list[str]


def compare_catalogs(req: CatalogComparison) -> ComparisonResult:
    record = req.record
    if req.pair is not None and not set(req.pair) <= set(YEARS):
        raise ValueError("Choose two supported catalogs for rule differences")
    screening = {r.year: r for r in eligibility(record.year, req.timeline, record.as_of)}
    attempts = {a.id: a.course for a in record.attempts}
    rows = []
    for item in library():
        row = ComparisonRow(
            eligibility=screening[item.year],
            coverage=item.coverage,
            version=item.version,
            url=item.url,
            evidence="No reviewed rule file",
        )
        rows.append(row)
        if not item.available:
            row.questions = item.notes
            continue
        branch = record.branch
        if branch not in item.pathways:
            row.evidence = "Pathway unavailable"
            row.questions.append(f"This concentration did not exist in {item.year}.")
            if not req.general_if_missing:
                continue
            branch = "general"
            row.alternate = True
        row.branch = branch
        scenario = record.model_copy(update={"year": item.year, "branch": branch})
        view = allocate(scenario)
        row.questions.extend(view.review)
        if not view.validated:
            row.evidence = (
                "Review allocation locks" if view.status == "infeasible" else "Audit incomplete"
            )
            continue
        row.evidence = (
            "Posted credit checked" if view.status == "optimal" else "Best allocation found"
        )
        row.unresolved = [p.rule.title for p in view.progress if p.state in ("review", "unmet")]
        row.questions.extend(
            dict.fromkeys(
                issue
                for p in view.progress
                for issue in p.issues
                if p.state == "review" or "minimum" in issue
            )
        )
        row.unused = [f"{attempts[r.attempt_id]} · {r.hours} cr" for r in view.unused]
        row.applied = view.applied
        if view.complete:
            row.finish = "Coursework complete"
    baseline = next(r for r in rows if r.eligibility.year == record.year)
    if baseline.applied is not None:
        for row in rows:
            if row.applied is not None:
                row.delta = row.applied - baseline.applied
    changes = None
    notes = [
        "Each audit uses the same posted attempts and approvals. Credit changes are relative to the catalog on record.",
        "This screen applies 2026–27 graduation policy §5.4. Ask advising to confirm eligibility before requesting a change.",
    ]
    if req.pair:
        if all(r.version for r in rows if r.eligibility.year in req.pair):
            changes = difference(*(catalog(year) for year in req.pair))
        else:
            notes.append("Both catalogs must have reviewed rule files to show differences.")
    return ComparisonResult(current=record.year, rows=rows, difference=changes, notes=notes)
