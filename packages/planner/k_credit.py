"""Review possible K awards against the posted record. Never infer a posting."""

from collections.abc import Sequence

from .audit_types import AuditRequest
from .catalog import PolicySource, policy_sources
from .records import Attempt, CourseCode, Model, term_number, transfer_elective


class KCreditQuestion(Model):
    course: CourseCode
    targets: list[CourseCode]
    detail: str
    source: PolicySource


MATH_TARGETS = {
    "MATH 1113": ["MATH 1111"],
    "MATH 1160": ["MATH 1111"],
    "MATH 1179": ["MATH 1113"],
    "MATH 1190": ["MATH 1113"],
    "MATH 2202": ["MATH 1113", "MATH 1190"],
}
# Reviewed 2026–27 sequences. ARAB and ASL stop at 1002.
ELEMENTARY = {"ARAB", "ASL"}
INTERMEDIATE = {
    "CHIN",
    "FREN",
    "GRMN",
    "HEBR",
    "ITAL",
    "JAPN",
    "KOR",
    "LATN",
    "PORT",
    "RUSS",
    "SPAN",
    "WLC",
}
LEVELS = ("1001", "1002", "2001", "2002")


def _math_route(row: Attempt, rows: Sequence[Attempt]) -> str | None:
    lower = [
        a
        for a in rows
        if a.course.startswith("MATH ")
        and (a.course < row.course or transfer_elective(a.course) and a.level <= row.level)
    ]
    if row.origin == "exam":
        if row.course in {"MATH 1113", "MATH 1190"} and not lower:
            return (
                "Check the exam award and confirm you never took a lower math course at any school."
            )
    elif row.grade in {"A", "B", "C"}:
        if row.origin == "transfer" and not any(a.earned for a in lower):
            return (
                "Check the initial transfer evaluation and confirm you have no lower math credit."
            )
        if row.resident and row.course != "MATH 2202":
            return (
                "Ask the Registrar whether your math placement (MAP) and completed course qualify."
            )
    return None


def _route(row: Attempt, rows: Sequence[Attempt]) -> tuple[str, list[str], str] | None:
    if row.course in MATH_TARGETS:
        if detail := _math_route(row, rows):
            return "placement", MATH_TARGETS[row.course], detail
        return None
    if row.origin not in {"transfer", "KSU"} or row.grade not in {"A", "B", "C"}:
        return None
    if row.course == "ENGL 1102" and row.origin == "transfer":
        return (
            "english",
            ["ENGL 1101"],
            "Check the initial transfer evaluation for any prior equivalent attempt.",
        )
    subject, number = row.course.split()
    if number not in LEVELS[1:]:
        return None
    if subject not in INTERMEDIATE and not (subject in ELEMENTARY and number == "1002"):
        return None
    targets = [f"{subject} {n}" for n in LEVELS[: LEVELS.index(number)]]
    detail = (
        "Check the initial transfer evaluation for earlier courses in the same language."
        if row.origin == "transfer"
        else "Ask World Languages to verify placement and completion in the same language."
    )
    return "language", targets, detail


def k_credit_questions(record: AuditRequest) -> list[KCreditQuestion]:
    cutoff = term_number(record.as_of)
    rows = [a for a in record.attempts if a.status != "planned" and term_number(a.term) <= cutoff]
    attempted = {a.course for a in rows}
    seen = set()
    result = []
    for row in sorted(rows, key=lambda a: (term_number(a.term), a.course, a.origin, a.id)):
        if not row.earned or not (route := _route(row, rows)):
            continue
        policy, codes, detail = route
        targets = [code for code in codes if code not in attempted and code not in seen]
        if targets:
            source = next(s for s in policy_sources() if s.source_id == f"{policy}.2026-2027")
            result.append(
                KCreditQuestion(course=row.course, targets=targets, detail=detail, source=source)
            )
            seen.update(targets)
    return result
