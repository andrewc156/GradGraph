"""Dated planning inputs and conditional credit. No optimization decisions here."""

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import ortools

from .audit_types import AuditRequest
from .catalog import YEARS, UnavailableCatalog, catalog, policy_sources
from .course_pages import PageDirectory
from .directory import credit_directory, instruction_year
from .enrollment import rulebook, topic_override
from .gpa import PENDING, posted_gpa
from .graduation import graduation_checks
from .offerings import availability, version
from .outcome import SolveVersion
from .records import (
    NON_INSTRUCTION,
    POINTS,
    REPEAT_POLICIES,
    Approval,
    Attempt,
    Letter,
    Term,
    term_number,
    validate_identities,
    zero_hours,
)
from .scenario import PlanRequest
from .schedule import Availability


@cache
def planner_revision() -> str:
    """Distinguish model and replay changes on the same OR-Tools release."""
    digest = hashlib.sha256()
    digest.update(zero_hours().model_dump_json().encode())
    for path in sorted(Path(__file__).parent.glob("*.py")):
        digest.update(path.name.encode() + b"\0")
        digest.update(path.read_text(encoding="utf-8").encode() + b"\0")
    return digest.hexdigest()[:16]


def credit_versions(request: PlanRequest):
    years = {instruction_year(a.term) for a in request.record.attempts}
    years.update(instruction_year(term) for term in request.settings.calendar)
    result = {}
    for year in years.intersection(YEARS):
        index = credit_directory(year)
        try:
            version = catalog(year).version
        except UnavailableCatalog:
            version = None
        if isinstance(index, PageDirectory):
            result[year] = [version, index.digest]
        else:
            result[year] = [version, index.manifest.model_dump(mode="json") if index else None]
    return result


def versions(request: PlanRequest) -> SolveVersion:
    def digest(obj):
        return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]

    return SolveVersion(
        degree=catalog(request.record.year).version,
        forecast=version(),
        registration=rulebook().version,
        sections=digest(request.snapshot.model_dump(mode="json")) if request.snapshot else None,
        policies=digest(
            [
                [s.model_dump(mode="json") for s in policy_sources()],
                REPEAT_POLICIES,
                credit_versions(request),
            ]
        ),
        solver=f"OR-Tools {ortools.__version__} · GradGraph {planner_revision()}",
        seed=request.settings.seed,
        time_limit=request.settings.time_limit,
    )


def offering(
    request: PlanRequest, course: str, term: str, *, without_section=False
) -> Availability:
    found = availability(course, term, request.snapshot)
    if request.settings.online_learner and found.state == "forecast":
        formats = [f for f in found.formats if f in {"online", "synchronous", "asynchronous"}]
        if formats:
            found = found.model_copy(
                update={
                    "formats": formats,
                    "detail": found.detail + " Only fully online sections can be used.",
                }
            )
        else:
            uncertain = "unknown" in found.formats or not found.formats or not found.complete
            found = found.model_copy(
                update={
                    "formats": [],
                    "state": "unknown" if uncertain else "not_expected",
                    "detail": found.detail
                    + " The forecast does not identify a fully online section.",
                }
            )
    if without_section and found.state == "scheduled" and not found.complete:
        found = found.model_copy(
            update={
                "state": "unknown",
                "formats": [],
                "detail": ("Synthetic schedule. " if request.snapshot.synthetic else "")
                + "No listed section selected. This partial schedule cannot establish whether another section will fit.",
            }
        )
    if (
        found.state != "scheduled"
        and not (request.snapshot and found.complete and found.source == request.snapshot.source)
        and any(s.term == term and s.course == course for s in request.settings.assume_offered)
    ):
        return Availability(
            state="assumed",
            source="Student scenario",
            snapshot_date=None,
            complete=False,
            detail="Explicitly assumed for comparison. " + found.detail,
        )
    return found


def new_grade(req: PlanRequest, code: str) -> Letter:
    if any(a.course == code and a.status != "completed" for a in req.record.attempts):
        return req.settings.grade
    return req.settings.grades.get(code, req.settings.grade)


def projected_attempt(req: PlanRequest, row: Attempt) -> Attempt:
    if row.status == "completed":
        return row
    grade = row.grade if row.grade in POINTS else req.settings.grade
    if any(a.id == row.id for a in req.record.attempts):
        grade = req.settings.grades.get(row.course, grade)
    return row.model_copy(update={"grade": grade, "status": "completed"})


def history(req: PlanRequest) -> list[Attempt]:
    return [
        projected_attempt(req, row)
        for row in req.record.attempts
        if term_number(row.term) < term_number(req.settings.start)
    ]


def prior_cutoff(req: PlanRequest) -> str:
    """Include earlier commitments without importing decisions from beyond the start."""
    return max(
        [
            min(req.record.as_of, req.settings.start, key=term_number),
            *(
                row.term
                for row in req.record.attempts
                if row.status == "in_progress"
                and term_number(row.term) < term_number(req.settings.start)
            ),
        ],
        key=term_number,
    )


def projected_record(
    req: PlanRequest, future: list[Attempt], *, finish: Term | None = None
) -> AuditRequest:
    rows = history(req) + [projected_attempt(req, row) for row in future]
    validate_identities(rows, req.record.approvals)
    as_of = finish or max((a.term for a in future), key=term_number, default=prior_cutoff(req))
    return req.record.model_copy(update={"attempts": rows, "as_of": as_of})


def earned_rows(rows: list[Attempt], approvals: Sequence[Approval] = ()) -> list[Attempt]:
    ids = {r.attempt_id for r in posted_gpa(rows, approvals=approvals).ledger if r.earned_hours}
    return [a for a in rows if a.id in ids]


def simultaneous_issues(req: PlanRequest) -> list[str]:
    """DUPL CRSE applies even when different topics can both earn credit."""
    groups = defaultdict(list)
    terms = set(req.settings.calendar)
    for row in req.record.attempts:
        if row.status != "completed" and row.term in terms:
            groups[row.course, row.term].append(row)
    issues = []
    for (code, term), rows in groups.items():
        if len(rows) < 2:
            continue
        if not all(r.resident and r.repeat_credit for r in rows) or len(
            {r.key for r in rows}
        ) != len(rows):
            issues.append(
                f"{code} appears twice or more in {term}. Check the entries. "
                "Only distinct, documented KSU topics can be planned together."
            )
            continue
        planned = [r for r in rows if r.status == "planned"]
        uncovered = sum(
            topic_override(req.record.approvals, code, term, r.topic) is None for r in planned
        )
        # A section already in progress occupies the first, ordinary registration.
        if uncovered > int(len(planned) == len(rows)):
            issues.append(
                f"{code} in {term} needs a department repeat override for each additional topic. "
                "Use Repeat permission with one course, the specific topic and this term "
                "as both first and last term. Confirm separate credit for each topic."
            )
    return issues


def pending_grades(rows: list[Attempt]) -> dict[str, str]:
    """Report the latest unresolved posting even when other attempts have grades."""
    return {
        row.course: f"Resolve the {row.grade} in {row.course} with KSU before planning a new attempt."
        for row in sorted(rows, key=lambda a: (term_number(a.term), a.id))
        if row.resident and row.grade in PENDING
    }


def credit_blocker(course: str, held: list[str]) -> str:
    return (
        f"{course} conflicts with retained credit for {', '.join(held)}. "
        "GradGraph cannot plan both for credit. Confirm which credit KSU will retain."
    )


def attempts_so_far(rows: list[Attempt], course: str) -> int:
    return sum(
        1
        for r in rows
        if r.course == course
        and r.resident
        and not r.repeat_credit
        and r.grade not in NON_INSTRUCTION
        and r.grade != "V"
    )


def projected_checks(record: AuditRequest, progress):
    major = Counter()
    for p in progress:
        if p.rule.group in ("major", "electives"):
            for a in p.evidence:
                major[a.attempt_id] += a.hours
    degree = catalog(record.year)
    program = next(s.url for s in degree.sources if s.source_id == "degree." + record.year)
    return graduation_checks(
        record,
        major,
        record.as_of,
        progress=progress,
        program_source=program if degree.cumulative_minimum else None,
    )
