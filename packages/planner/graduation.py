"""Overlapping 2026-27 BSCS graduation checks. Degree allocations stay with the audit."""

from collections import defaultdict
from itertools import pairwise
from typing import Literal, get_args

from .audit_types import AuditRequest, Progress
from .catalog import catalog
from .credits import unsupported_hours
from .gpa import (
    GRADING,
    PENDING,
    GpaTotals,
    credit_review,
    duplicate_questions,
    posted_gpa,
    unconfirmed_grades,
)
from .records import (
    NON_INSTRUCTION,
    POINTS,
    Attempt,
    Legislative,
    Model,
    Record,
    normalize_term,
    term_number,
)

GRADUATION = "https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273"
REGISTRATION = "https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270"
PROGRAM = "https://catalog.kennesaw.edu/preview_program.php?catoid=84&poid=11680&returnto=9371"
LEGISLATION = (
    "https://campus.kennesaw.edu/current-students/registrar/student-resources/"
    "academic-records/legislative-requirements.php"
)
State = Literal["met", "unmet", "review"]


class Check(Model):
    id: str
    title: str
    state: State
    detail: str
    source: str


def _check(id: str, title: str, state: State, detail: str, source: str = GRADUATION) -> Check:
    return Check(id=id, title=title, state=state, detail=detail, source=source)


def _hours(id: str, title: str, actual: int, required: int, pending: int = 0) -> Check:
    if actual >= required > actual - pending:
        return _check(
            id,
            title,
            "review",
            f"{actual} reported hours. Only {actual - pending} of {required} required hours have "
            "confirmed credit values. Review the unallocated courses.",
        )
    return _check(
        id,
        title,
        "met" if actual >= required else "unmet",
        f"{actual} of {required} required hours.",
    )


def _minimum_gpa(
    id: str, title: str, totals: GpaTotals, detail: str, source: str, warning: str
) -> Check:
    if not totals.hours:
        return _check(id, title, "review", f"{detail} No GPA hours available.", source)
    state = "met" if totals.quality_points >= 2 * totals.hours else "unmet"
    detail += f" GPA {totals.display}. Minimum 2.00."
    if warning:
        state = "review"
        detail += " " + warning
    return _check(id, title, state, detail, source)


def _legislative(
    item: Legislative, record: Record, completed: list[Attempt], uncertain: set[str]
) -> Check:
    courses = {"HIST 2111", "HIST 2112"} if item.endswith("history") else {"POLS 1101"}
    matches = [row for row in completed if row.course in courses]
    passed = next(
        (
            row
            for row in matches
            if row.id not in uncertain and row.resident and row.grade in {"A", "B", "C", "D"}
        ),
        None,
    )
    if item in record.legislative:
        state, detail = "met", "Reported satisfied. An exemption exam adds no course hours."
    elif passed:
        state, detail = "met", f"{passed.course} at KSU with {passed.grade}."
    elif any(row.id in uncertain and row.earned for row in matches):
        state, detail = "review", f"Confirm the course hours and {item} credit in Degree Works."
    elif any(row.earned or (not row.resident and row.accepted is None) for row in matches):
        state, detail = (
            "review",
            f"Verify {item} content in Degree Works. Course credit alone does not establish it.",
        )
        if item.startswith("Georgia"):
            detail += " Out-of-state and exam credit do not cover Georgia content."
    else:
        state, detail = "unmet", "Complete qualifying coursework or pass the exemption exam."
    return _check("legislative_" + item.lower().replace(" ", "_"), item, state, detail, LEGISLATION)


def _return_after_gap(record: Record, as_of: str) -> list[Check]:
    """Transcript evidence can prompt a question, never establish a readmission date."""
    terms = sorted(
        {
            row.term
            for row in record.attempts
            if row.shows_enrollment
            and (row.status != "completed" or term_number(row.term) <= term_number(as_of))
        },
        key=term_number,
    )
    gaps = [
        f"{left} to {right} ({term_number(right) - term_number(left) - 1} skipped terms)"
        for left, right in pairwise(terms)
        if term_number(right) - term_number(left) > 3
    ]
    if not gaps:
        return []
    return [
        _check(
            "registration_gap",
            "Check readmission and catalog year",
            "review",
            "Gaps in reported KSU enrollment include " + ", ".join(gaps) + ". "
            "Under §2.2 three consecutive terms away, including summer, require an application "
            "for readmission. Confirm attendance and any return date. A readmission can change "
            "the eligible catalog years under §5.4.",
            REGISTRATION,
        )
    ]


def _registration(record: Record, as_of: str) -> list[Check]:
    attempts = defaultdict(int)
    loads = defaultdict(int)
    upcoming = set()
    missing = []
    for row in sorted(record.attempts, key=lambda r: (term_number(r.term), r.id)):
        if not row.resident or row.grade in NON_INSTRUCTION or row.grade == "V":
            continue
        if row.status != "completed":
            loads[row.term] += row.credits
            upcoming.add(row.term)
        elif term_number(row.term) > term_number(as_of):
            continue
        elif row.grade not in {"W", "WM", "W#", "NA"}:
            loads[row.term] += row.credits
        if row.repeat_credit:
            continue
        attempts[row.course] += 1
        if (
            attempts[row.course] > 2
            and row.status != "completed"
            and not any(
                a.kind == "repeat"
                and row.course in a.courses
                and a.active(row.term)
                and (not a.topic or a.topic.casefold() == row.topic.casefold())
                for a in record.approvals
            )
        ):
            missing.append(f"{row.course} in {row.term}")
    repeated = sorted(course for course, count in attempts.items() if count >= 2)
    detail = "KSU attempts include withdrawals. Approved repeatable courses are exempt."
    if any(row.resident and row.grade == "NA" for row in record.attempts):
        detail += " NA is counted as a prospective W. Confirm the attempt count with KSU."
    if any(row.grade in {"W#", "WM"} for row in record.attempts):
        detail += " Confirm whether KSU counts WM or W# withdrawals toward the limit."
    if missing:
        detail += " Obtain chair or designee permission for " + ", ".join(missing) + "."
    if repeated:
        detail += " Any further attempt requires permission for " + ", ".join(repeated) + "."
    overload = []
    for term in sorted(upcoming, key=term_number):
        cap = 13 if term.startswith("Summer") else 18
        for a in record.approvals:
            if a.kind == "overload" and a.active(term) and a.credits:
                cap = max(cap, a.credits)
        if loads[term] > cap:
            overload.append(f"{term} has {loads[term]} hours against a limit of {cap}.")
    return [
        _check(
            "repeat_permission",
            "Repeat permission",
            "review" if missing else "met",
            detail,
            REGISTRATION,
        ),
        _check(
            "course_load",
            "Planned KSU course loads",
            "review" if overload else "met",
            " ".join(overload + ["Check probation limits and any required overload approval."]),
            REGISTRATION,
        ),
    ]


def graduation_checks(
    record: Record,
    major_hours: dict[str, int],
    as_of: str,
    *,
    program_source: str | None = PROGRAM,
    progress: list[Progress] | None = None,
) -> list[Check]:
    """major_hours maps attempt IDs to hours allocated to the major and its electives."""
    as_of = normalize_term(as_of)
    snapshot = posted_gpa(record.attempts, as_of, approvals=record.approvals)
    completed = [
        row
        for row in record.attempts
        if row.status == "completed" and term_number(row.term) <= term_number(as_of)
    ]
    earned = [line for line in snapshot.ledger if line.earned_hours]
    major = [line for line in earned if major_hours.get(line.attempt_id, 0) > 0]
    upper = {row.id for row in completed if row.level >= 3000}
    resident_major = sum(
        min(line.instruction_hours, major_hours[line.attempt_id])
        for line in major
        if line.attempt_id in upper
    )
    unsupported = (
        set(unsupported_hours(completed, catalog(record.year), progress))
        if isinstance(record, AuditRequest) and progress is not None
        else set()
    )
    uncertain = [line for line in earned if line.attempt_id in unsupported]
    checks = [
        _hours(
            "earned_hours",
            "Unique earned hours before degree allocation",
            snapshot.earned_hours,
            120,
            sum(line.earned_hours for line in uncertain),
        ),
        _hours(
            "upper_division",
            "Upper-division hours",
            sum(line.earned_hours for line in earned if line.attempt_id in upper),
            39,
            sum(line.earned_hours for line in uncertain if line.attempt_id in upper),
        ),
        _hours(
            "residence",
            "KSU instruction",
            sum(line.instruction_hours for line in earned),
            30,
            sum(line.instruction_hours for line in uncertain),
        ),
        _hours("major_residence", "Upper-division major hours at KSU", resident_major, 21),
    ]

    branch = "institutional" if snapshot.qualifying_hours >= 30 else "cumulative"
    university = snapshot.institutional if branch == "institutional" else snapshot.cumulative
    warning = credit_review(snapshot, unconfirmed_grades(completed))
    general = _minimum_gpa(
        "university_gpa",
        "University graduation GPA",
        university,
        f"{snapshot.qualifying_hours} non-excluded earned KSU hours. "
        f"Reported hours select {branch} GPA under the 30-hour rule.",
        GRADUATION,
        warning.university if warning else "",
    )
    program = _minimum_gpa(
        "program_gpa",
        "BSCS cumulative GPA",
        snapshot.cumulative,
        "University electives require D or better and the BSCS cumulative minimum.",
        program_source or GRADUATION,
        warning.program if warning else "",
    )
    checks.append(general)
    if program_source:
        checks.append(program)
    if program_source and {general.state, program.state} == {"met", "unmet"}:
        checks.append(
            _check(
                "gpa_conflict",
                "Different GPA outcomes",
                "review",
                "Ask your advisor to reconcile the university and BSCS rules.",
                program_source,
            )
        )
    duplicates = duplicate_questions({row.course for row in earned})
    if duplicates:
        checks.append(_check("dual_credit", "Duplicate credit", "review", " ".join(duplicates)))
    notes = [note for note in snapshot.ambiguities if note not in duplicates]
    if notes:
        checks.append(_check("gpa_review", "GPA assumptions", "review", " ".join(notes), GRADING))

    for course in ("ENGL 1101", "ENGL 1102"):
        matches = [row for row in completed if row.course == course]
        passed = any(
            row.id not in unsupported and row.earned and row.grade in {"A", "B", "C"}
            for row in matches
        )
        unclear = any(
            (row.earned and (row.grade not in POINTS or row.id in unsupported))
            or (not row.resident and row.accepted is None)
            for row in matches
        )
        checks.append(
            _check(
                course.lower().replace(" ", "_"),
                course,
                "met" if passed else "review" if unclear else "unmet",
                "Requires C or higher. Confirm the posted hours and any equivalent with KSU.",
            )
        )
    low = [line.course for line in major if line.grade == "D"]
    unclear = [line.course for line in major if line.grade not in POINTS]
    missing = [
        item.rule
        for item in progress or []
        if item.rule.group in {"field", "major", "electives"} and item.state in {"unmet", "review"}
    ]
    for rule in missing:
        if rule.operator != "course":
            continue
        code = rule.courses[0]
        grades = [
            POINTS[r.grade]
            for r in completed
            if r.course == code and r.recognized and r.grade in POINTS
        ]
        if grades and max(grades) < POINTS[rule.grade]:
            low.append(f"{code} (minimum {rule.grade})")
    incomplete = bool(
        missing or (progress is not None and not progress) or (progress is None and not major)
    )
    checks.append(
        _check(
            "major_grades",
            "Major and field grades",
            "unmet" if low else "review" if unclear or incomplete else "met",
            "Major and field courses require at least C. Check any higher program minimum."
            + (" Review " + ", ".join(low + unclear) + "." if low or unclear else "")
            + (" Some coursework is still unconfirmed or incomplete." if incomplete else ""),
        )
    )

    checks.extend(
        _legislative(item, record, completed, unsupported) for item in get_args(Legislative)
    )
    pending = []
    for row in record.attempts:
        if (
            row.grade not in PENDING
            or row.status == "planned"
            or term_number(row.term) > term_number(as_of)
        ):
            continue
        label = f"{row.course} ({row.grade})"
        if row.grade == "I":
            season, year = row.term.split()
            deadline = f"Spring {int(year) + 1}" if season == "Fall" else f"Fall {year}"
            label += f" by the end of {deadline} unless your instructor specifies another deadline"
        pending.append(label)
    checks.append(
        _check(
            "pending_grades",
            "Unresolved grades",
            "unmet" if pending else "met",
            "Resolve " + ", ".join(pending) + "." if pending else "No posted I, IP or NR grades.",
        )
    )
    unverified = sorted(
        {row.course for row in completed if not row.resident and row.accepted is None}
    )
    if unverified:
        checks.append(
            _check(
                "unverified_credit",
                "External credit awaiting evaluation",
                "review",
                "Confirm KSU credit before counting " + ", ".join(unverified) + ".",
            )
        )
    checks.extend(_registration(record, as_of))
    checks.extend(_return_after_gap(record, as_of))
    checks.append(
        _check(
            "graduation_steps",
            "Confirm with KSU",
            "review",
            "Confirm the catalog year, any age or duplicate-credit restrictions and degree "
            "allocations in Degree Works. File the graduation petition and pay the fee. "
            "These checks cannot certify graduation.",
        )
    )
    return checks
