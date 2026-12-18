"""Review questions that never grant academic credit or registration clearance."""

from collections import Counter
from collections.abc import Sequence

from .records import Attempt, transfer_elective

CCSE_BYPASS = "ccse.bypass"
CCSE = {"CSE", "CS", "CGDD", "IT", "SWE", "DATA", "STAT"}
PROGRAMMING_PAIR = {"CSE 1322", "CSE 1322L"}
SWE_ROUTES = ({"CSE 1302"}, {"IT 1324"}, {"IT 1323", "IT 1323L"})


def transfer_questions(rows: Sequence[Attempt], reserved: set[str]) -> list[str]:
    electives = [a for a in rows if transfer_elective(a.course) and a.accepted is True]
    counts = Counter(a.key for a in electives if a.earned)
    questions = []
    for row in electives:
        if not row.credit_confirmed:
            questions.append(
                f"{row.course}: confirm the elective posting and hours in Record before applying credit."
            )
        elif row.earned:
            if row.id not in reserved:
                questions.append(
                    f"{row.course}: elective credit only until KSU confirms a specific equivalent. "
                    "Check departmental review before using it in the major."
                )
            if counts[row.key] > 1:
                questions.append(
                    f"{row.course}: possible duplicate elective award. Counted once. "
                    "Check original courses and exam names against the KSU evaluation."
                )
    return list(dict.fromkeys(questions))


def eligible_codes(rows: Sequence[Attempt]) -> set[str]:
    return {a.course for a in rows if a.earned and a.grade_strength >= 2}


def swe_question(codes: set[str]) -> str | None:
    if not PROGRAMMING_PAIR <= codes and any(route <= codes for route in SWE_ROUTES):
        return (
            "Owl Express lists CSE 1302, IT 1324 or both IT 1323 and IT 1323L at C for SWE 3313. "
            "Its catalog entry requires CSE 1322 and CSE 1322L. Ask CCSE which route applies. "
            "Enter a confirmed prerequisite substitution for SWE 3313 separately from degree credit."
        )
    return None


def discrete_question(codes: set[str]) -> str | None:
    if "MATH 1112" in codes and not codes & {"MATH 1113", "MATH 1179", "MATH 1190"}:
        return (
            "Owl Express lists MATH 1112 at C for MATH 2345 in 2026–27. "
            "The course catalog lists MATH 1113, 1190 or 1179. "
            "Ask Mathematics to confirm the prerequisite for your term. "
            "Record any approval for MATH 2345 separately from degree credit."
        )
    return None


def trigonometry_question(codes: set[str]) -> str | None:
    if "MATH 1112" in codes and not codes & {"MATH 1113", "MATH 1179", "MATH 1190", "MATH 2202"}:
        return (
            "Ask CCSE about a prerequisite bypass for CSE 1322 with MATH 1112. "
            "The current course entry does not list MATH 1112 as an automatic route."
        )
    return None


def registration_leads(rows: Sequence[Attempt]) -> dict[str, str]:
    codes = eligible_codes(rows)
    return {
        course: question
        for course, check in [
            ("SWE 3313", swe_question),
            ("MATH 2345", discrete_question),
            ("CSE 1322", trigonometry_question),
        ]
        if course not in codes and (question := check(codes))
    }
