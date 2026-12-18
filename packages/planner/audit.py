"""Evaluate a posted record first, then a separate conditional projection."""

from collections import Counter

from ortools.sat.python import cp_model

from .allocation import AllocationModel
from .audit_check import check_audit
from .audit_notes import explain_credit, recognized
from .audit_types import AuditRequest, AuditView, program_advice
from .catalog import Source, catalog, policy_sources
from .directory import CreditCitation, credit_citation
from .gpa import PENDING
from .graduation import Check, graduation_checks
from .k_credit import KCreditQuestion, k_credit_questions
from .records import Model, term_number


class AuditResult(Model):
    synthetic: bool
    year: str
    branch: str
    version: str
    posted: AuditView
    conditional: AuditView | None = None
    checks: list[Check]
    k_credit: list[KCreditQuestion]
    notes: list[str]
    sources: list[Source]
    credit_sources: dict[str, CreditCitation]


def conditional_record(req: AuditRequest) -> AuditRequest:
    rows = [
        a
        if a.status == "completed" or a.origin in {"exam", "other"}
        else a.model_copy(
            update={
                "status": "completed",
                "grade": "B" if a.grade is None or a.grade in PENDING else a.grade,
            }
        )
        for a in req.attempts
    ]
    cutoff = max(
        [req.as_of] + [a.term for a in req.attempts if a.status != "completed"], key=term_number
    )
    return req.model_copy(update={"attempts": rows, "as_of": cutoff})


def allocate(req: AuditRequest) -> AuditView:
    edition = catalog(req.year)
    rows, gpa = recognized(req)
    review = []
    model = cp_model.CpModel()
    allocation = AllocationModel(model, req, edition, rows)
    allocation.maximize(model)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = 5
    status = solver.solve(model)
    state = {
        cp_model.OPTIMAL: "optimal",
        cp_model.FEASIBLE: "feasible",
        cp_model.INFEASIBLE: "infeasible",
        cp_model.UNKNOWN: "unknown",
    }.get(status, "error")
    progress = []
    if state in ("optimal", "feasible"):
        progress = allocation.read(solver)
    elif state == "infeasible":
        review.append(
            "No allocation satisfies the requested locks. Check the attempt, grade and requirement."
        )
    else:
        review.append("Allocation did not finish. No credit recommendation is available.")
    return ledger_view(req, progress, state, rows, gpa, review)


def ledger_view(req, progress, state, rows, gpa, review) -> AuditView:
    applied = Counter()
    for item in progress:
        for allocation_row in item.evidence:
            applied[allocation_row.attempt_id] += allocation_row.hours
    degree = catalog(req.year)
    review, progress, unused = explain_credit(req, degree, rows, gpa, progress, applied, review)
    posted = [
        a
        for a in req.attempts
        if a.status == "completed" and term_number(a.term) <= term_number(req.as_of)
    ]
    total = applied.total()
    result = AuditView(
        status=state,
        complete=total == 120 and all(p.state in ("met", "waived") for p in progress),
        validated=False,
        attempted=sum(a.credits for a in posted if a.grade != "V" and not a.noncredit),
        earned=gpa.earned_hours,
        in_progress=sum(a.credits for a in req.attempts if a.status == "in_progress"),
        applied=total,
        remaining=120 - total,
        resident=sum(line.instruction_hours for line in gpa.ledger),
        unused=unused,
        progress=progress,
        review=review,
        guidance=program_advice(progress),
    )
    if progress:
        errors = check_audit(req, result.model_dump(mode="json"))
        if errors:
            raise ValueError("Allocation verification failed. " + " ".join(errors[:3]))
        result.validated = True
    return result


def audit(req: AuditRequest) -> AuditResult:
    degree = catalog(req.year)
    posted = allocate(req)
    notes = (
        degree.notes
        + degree.recommendations
        + [
            "Graduation rules use the 2026-2027 snapshot. Confirm later policies with KSU.",
            "Coursework completion does not certify graduation or registration.",
        ]
    )
    conditional = None
    if any(a.status != "completed" for a in req.attempts):
        conditional = allocate(conditional_record(req))
        notes.append(
            "The conditional view assumes B only for unposted courses with no grade, I, IP or NR. "
            "Other supplied grades and posted credit are unchanged."
        )
        if any(a.status != "completed" and a.origin in {"exam", "other"} for a in req.attempts):
            notes.append("Unposted exam and other outside credit stays pending in both views.")
    major = Counter()
    for progress in posted.progress:
        if progress.rule.group in {"major", "electives"}:
            for a in progress.evidence:
                major[a.attempt_id] += a.hours
    return AuditResult(
        synthetic=req.synthetic,
        year=req.year,
        branch=req.branch,
        version=degree.version,
        posted=posted,
        conditional=conditional,
        checks=graduation_checks(
            req,
            major,
            req.as_of,
            progress=posted.progress,
            program_source=next(
                s.url for s in degree.sources if s.source_id == "degree." + degree.year
            )
            if degree.cumulative_minimum
            else None,
        ),
        k_credit=k_credit_questions(req),
        notes=notes,
        credit_sources={
            row.id: source for row in req.attempts if (source := credit_citation(row, degree))
        },
        sources=list({s.source_id: s for s in (*degree.sources, *policy_sources())}.values()),
    )
