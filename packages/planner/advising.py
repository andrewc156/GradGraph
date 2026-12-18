"""Review questions that never grant academic credit or registration clearance."""

from collections.abc import Sequence

from .records import Attempt

CCSE_BYPASS = "ccse.bypass"
CCSE = {"CSE", "CS", "CGDD", "IT", "SWE", "DATA", "STAT"}
PROGRAMMING_PAIR = {"CSE 1322", "CSE 1322L"}
SWE_ROUTES = ({"CSE 1302"}, {"IT 1324"}, {"IT 1323", "IT 1323L"})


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


def trigonometry_question(codes: set[str]) -> str | None:
    if "MATH 1112" in codes and not codes & {"MATH 1113", "MATH 1179", "MATH 1190", "MATH 2202"}:
        return (
            "Ask CCSE about a prerequisite bypass for CSE 1322 with MATH 1112. "
            "The current course entry does not list MATH 1112 as an automatic route."
        )
    return None


def registration_questions(rows: Sequence[Attempt]) -> list[str]:
    codes = eligible_codes(rows)
    questions = []
    if "SWE 3313" not in codes and (question := swe_question(codes)):
        questions.append(question)
    if not PROGRAMMING_PAIR <= codes and (question := trigonometry_question(codes)):
        questions.append(question)
    return questions
