"""Derive audit explanations from the record and the credited hours, without a solver."""

from collections import Counter

from .advising import transfer_questions
from .audit_types import AuditRequest, Progress, Unused
from .catalog import Edition
from .credits import reserved_inputs, unsupported_hours
from .directory import business_only, directed_study, stem_exclusion
from .enrollment import FIRST_TERM, registration_questions
from .gpa import PENDING, GpaSnapshot, posted_gpa
from .records import POINTS, Attempt, term_at, term_number


def science_review(rows, edition: Edition) -> list[str]:
    science = next((r for r in edition.rules if r.id == "core.science"), None)
    if science and any(
        a.course in science.candidates and a.grade in {"D", "K", "S", "T", "EX", "P"} for a in rows
    ):
        return [
            (
                "Confirm the science carryover with advising before repeating a course. "
                "The projection tests the C minimum on the surplus lab hour and allows a D "
                "on credits used only in general education."
            )
        ]
    return []


def recognized(req: AuditRequest):
    gpa = posted_gpa(req.attempts, req.as_of, approvals=req.approvals)
    ids = {line.attempt_id for line in gpa.ledger if line.earned_hours}
    rows = [a for a in req.attempts if a.id in ids]
    return rows, gpa


def record_review(
    req: AuditRequest, edition: Edition, rows: list[Attempt], gpa: GpaSnapshot
) -> list[str]:
    issues = list(gpa.ambiguities)
    for a in req.attempts:
        if a.status == "completed" and term_number(a.term) > term_number(req.as_of):
            issues.append(f"{a.course} is after {req.as_of}. Adjust the audit date to include it.")
        elif not a.recognized and a.accepted is None:
            issues.append(
                f"Has KSU accepted {a.course} for {a.credits} hours? Confirm the articulation."
            )
    issues.extend(science_review(rows, edition))
    next_term = max(term_number(FIRST_TERM), term_number(req.as_of) + 1)
    if next_term <= term_number("Fall 2099"):
        targets = {r.courses[0] for r in edition.requirements(req.branch) if r.operator == "course"}
        issues.extend(
            registration_questions(rows, req.approvals, [term_at(next_term)], targets=targets)
        )
    earned_codes = {a.course for a in rows}
    issues.extend(note for code, note in edition.cautions.items() if code in earned_codes)
    for ex in req.approvals:
        if ex.catalog_year and ex.catalog_year != req.year:
            issues.append(
                f"The {ex.kind} decision for {', '.join(ex.courses) or ex.rule} covers "
                f"{ex.catalog_year}. Would KSU also approve it for {req.year}?"
            )
        elif issue := ex.level_issue:
            issues.append(issue)
        elif not ex.active(req.as_of, req.year):
            issues.append(
                f"Confirm {ex.kind} approval for {', '.join(ex.courses) or ex.rule} as of {req.as_of}."
            )
    return issues


def _trace(progress: Progress, req: AuditRequest, edition: Edition):
    rule = progress.rule
    minimum = "C" if progress.progression_approval else rule.grade
    if progress.state not in ("unmet", "review"):
        return
    for lead in edition.review_leads:
        if (
            lead.trigger == "unmet"
            and lead.rule == rule.id
            and any(a.course in lead.courses for a in req.attempts)
        ):
            progress.state = "review"
            progress.issues.append(lead.question)
    for a in req.attempts:
        if a.course in rule.candidates:
            if not a.recognized and a.accepted is None:
                progress.issues.append(f"Confirm the transfer or exam match for {a.course}.")
                progress.state = "review"
            elif a.status != "completed":
                progress.issues.append(f"{a.course} has no posted completion.")
            elif a.grade in PENDING:
                progress.state = "review"
                progress.issues.append(
                    f"Resolve the {a.grade} in {a.course} before planning a repeat."
                    + (" Re-enrollment cannot clear an incomplete." if a.grade == "I" else "")
                )
            elif a.grade in POINTS and POINTS[a.grade] < POINTS[minimum]:
                label = "Approved" if progress.progression_approval else "Published"
                progress.issues.append(f"{a.course} has {a.grade}. {label} minimum {minimum}.")
            elif (
                a.grade not in POINTS
                and a.grade_strength < POINTS[minimum]
                and a.earned
                and minimum != "D"
            ):
                progress.issues.append(
                    f"Ask whether {a.grade} meets the {minimum} minimum for {a.course}."
                )
                progress.state = "review"
            elif a.course in rule.topic_for:
                progress.state = "review"
                progress.issues.append(
                    f"Will this {a.course} topic count toward {rule.title}? Record the exact topic "
                    "and its concentration decision separately from registration permission."
                )
        for code in rule.courses:
            if (
                a.course != code
                and a.course.split()[1] == code.split()[1]
                and {code.split()[0], a.course.split()[0]}
                in ({"AI", "CS"}, {"MATH", "STAT"}, {"CSE", "CS"})
            ):
                progress.issues.append(
                    f"Will advising accept {a.course} for {code} in {req.year}, and will it meet registration prerequisites?"
                )
                progress.state = "review"
    if rule.min_cs:
        progress.issues.append(
            f"At least {rule.min_cs} eligible upper-level CS hours are required. At most {rule.max_other} hours can come from the other listed courses."
        )
    if rule.donor:
        progress.issues.append(
            f"No qualifying surplus from {rule.donor}. Ask how to replace the missing hour."
        )


def explain_credit(
    req: AuditRequest,
    degree: Edition,
    rows: list[Attempt],
    gpa: GpaSnapshot,
    progress: list[Progress],
    applied: Counter[str],
    messages: list[str],
) -> tuple[list[str], list[Progress], list[Unused]]:
    review = record_review(req, degree, rows, gpa) + messages
    reserved = reserved_inputs(progress)
    questions = unsupported_hours(rows, degree, progress)
    restricted = {
        a.id: (
            f"{a.course} in {a.term} is limited to BBA business electives. "
            "It stays on the transcript. Confirm a specific BSCS exception before applying it."
        )
        for a in rows
        if a.id not in reserved and business_only(a)
    }
    for a in rows:
        if a.id not in reserved and stem_exclusion(a.course, a.term):
            restricted[a.id] = (
                f"{a.course} in {a.term} excludes STEM majors. Keep the earned hours on your "
                "record and ask whether a specific exception lets you apply them to the BSCS."
            )
    review.extend(dict.fromkeys(restricted.values()))
    posted = [
        a
        for a in req.attempts
        if a.status == "completed" and term_number(a.term) <= term_number(req.as_of)
    ]
    review.extend(transfer_questions(posted, reserved))
    studies = [a for a in posted if directed_study(a)]
    if studies:
        review.append(
            "Registration §2.13 limits directed study to 10 hours toward the degree, "
            "including at most 3 hours as free electives. Confirm department limits and content."
        )
        loads = Counter()
        for row in studies:
            if row.instruction:
                loads[row.term] += row.credits
        for term, count in loads.items():
            if count > 3:
                review.append(
                    f"{term} has {count} directed study hours. Confirm the record with KSU. "
                    "Registration §2.13 limits directed study to 3 hours per term."
                )
    review.extend(dict.fromkeys(questions.values()))
    annotated = []
    for original in progress:
        state = original.state if original.state in {"met", "waived"} else "unmet"
        item = original.model_copy(update={"state": state, "issues": []})
        annotated.append(item)
        _trace(item, req, degree)
        for lead in degree.review_leads:
            if (
                lead.trigger == "applied"
                and lead.rule == item.rule.id
                and any(a.applied_as in lead.courses for a in item.evidence)
            ):
                item.issues.append(lead.question)
                review.append(lead.question)
        if item.state in ("unmet", "review"):
            for row in rows:
                if row.id in questions and item.rule.accepts(row.course):
                    item.state = "review"
                    item.issues.append(questions[row.id])

    def unused_reason(row):
        if row.id in reserved:
            return "Excess from a documented substitution. Its inputs cannot be reused"
        if row.id in questions:
            return questions[row.id]
        if row.id in restricted:
            return (
                "Restricted to BBA business electives"
                if business_only(row)
                else "Course excludes STEM majors. Confirm degree eligibility with KSU"
            )
        if directed_study(row):
            return "Unused directed study credit. Check the slot and the limits in §2.13"
        if applied[row.id]:
            return "Excess hours above the selected requirement"
        return "No remaining eligible requirement or another course filled this slot"

    unused = [
        Unused(
            attempt_id=row.id,
            hours=row.credits - applied[row.id],
            reason=unused_reason(row),
        )
        for row in rows
        if applied[row.id] < row.credits
    ]
    return review, annotated, unused
