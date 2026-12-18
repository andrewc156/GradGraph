import pytest

from packages.planner.graduation import Check, graduation_checks
from packages.planner.records import Approval, Attempt, Record


def attempt(course, grade="C", credits=3, term="Fall 2025", id=None, **kwargs):
    return Attempt(
        id=id or course.replace(" ", ""),
        course=course,
        credits=credits,
        term=term,
        grade=grade,
        **kwargs,
    )


def checks(rows, major=None, **kwargs):
    result = graduation_checks(Record(attempts=rows, **kwargs), major or {}, "Fall 2026")
    assert len({item.id for item in result}) == len(result)
    assert all(item.source.startswith("https://") and item.detail for item in result)
    assert all(Check.model_validate_json(item.model_dump_json()) == item for item in result)
    return {item.id: item for item in result}


def test_120_hours_and_independent_residence_minima():
    rows = [attempt(f"CS {3000 + i}") for i in range(7)]
    rows += [attempt(f"ENGL {1000 + i}") for i in range(3)]
    rows += [attempt(f"ART {3000 + i}", origin="transfer", accepted=True) for i in range(6)]
    rows += [attempt(f"ART {1000 + i}", origin="exam", accepted=True, grade="K") for i in range(24)]
    major = {row.id: 3 for row in rows}
    major["CS3000"] = 2
    result = checks(rows, major)
    assert result["earned_hours"].detail.startswith("120 ")
    assert result["residence"].detail.startswith("30 ")
    assert result["upper_division"].detail.startswith("39 ")
    assert result["major_residence"].detail.startswith("20 ")
    assert result["major_residence"].state == "unmet"
    major["CS3000"] = 3
    result = checks(rows, major)
    assert all(
        result[key].state == "met"
        for key in ("earned_hours", "upper_division", "residence", "major_residence")
    )
    assert checks(rows[:9] + rows[10:], major)["residence"].state == "unmet"
    assert checks(rows[:10] + rows[11:], major)["upper_division"].state == "unmet"


def test_repeat_exam_and_future_cannot_inflate_residence():
    rows = [
        attempt("CS 3305", "D", id="old"),
        attempt("CS 3305", "B", term="Spring 2026"),
        attempt("CS 3503", "K"),
        attempt("CS 3502", "T"),
        attempt("CS 4306", "A", origin="other", accepted=True),
        attempt("CS 4504", "B", status="in_progress"),
        attempt("CS 4308", "A", term="Spring 2027"),
    ]
    result = checks(rows, {row.id: 18 for row in rows})
    assert result["earned_hours"].detail.startswith("12 ")
    assert result["residence"].detail.startswith("3 ")
    assert result["major_residence"].detail.startswith("3 ")
    assert result["major_grades"].state == "review"


def test_nonexcluded_earned_hours_switch_gpa_branch_at_thirty():
    rows = [
        attempt(code, term="Fall 2024") for code in ["CS 3305", "CS 3503", "CS 3410", "SWE 3313"]
    ]
    rows += [
        attempt(code, term="Spring 2025") for code in ["CS 3502", "CS 4308", "CS 4504", "CS 4412"]
    ]
    rows += [
        attempt("CS 4850", term="Summer 2025"),
        attempt("CS 3305", "F", term="Spring 2024", id="first"),
        attempt("HIST 2111", "C", term="Fall 2024", renewal=True, evidence="Renewal on file"),
        attempt("ARCH 1000", "S", 2, "Spring 2025"),
    ]
    result = checks(rows)
    assert result["university_gpa"].state == "unmet"
    assert "29 non-excluded" in result["university_gpa"].detail
    assert "cumulative GPA" in result["university_gpa"].detail
    assert result["gpa_review"].state == "review"
    result = checks(rows + [attempt("MATH 1189", "S", 1, "Summer 2025")])
    assert "30 non-excluded" in result["university_gpa"].detail
    assert "institutional GPA" in result["university_gpa"].detail
    assert result["university_gpa"].state == "met"
    assert result["program_gpa"].state == "unmet"
    assert result["gpa_conflict"].state == "review"
    assert checks([])["university_gpa"].state == "review"


def test_legislative_exams_no_credit_and_transfer_content_review():
    rows = [attempt("HIST 2112", "B", origin="transfer", accepted=True), attempt("POLS 1101", "D")]
    transferred = checks(rows, legislative=["US history"])
    assert transferred["legislative_us_history"].state == "met"
    assert transferred["legislative_georgia_history"].state == "review"
    assert transferred["legislative_us_constitution"].state == "met"
    assert transferred["legislative_georgia_constitution"].state == "met"
    exam = checks(rows, legislative=["US history", "Georgia history"])
    assert exam["legislative_georgia_history"].state == "met"
    assert exam["earned_hours"] == transferred["earned_hours"]
    assert checks([attempt("HIST 2111", "D")])["legislative_georgia_history"].state == "met"
    assert checks([attempt("POLS 1101", "K")])["legislative_georgia_constitution"].state != "met"


def test_writing_major_and_pending_grades():
    rows = [
        attempt("ENGL 1101", "D"),
        attempt("ENGL 1102", "C", origin="transfer", accepted=True),
        attempt("CS 3305", "D"),
        attempt("CS 3503", "I"),
        attempt("CS 3502", "IP"),
        attempt("CS 4306", "NR"),
    ]
    result = checks(rows, {"CS3305": 3})
    assert result["engl_1101"].state == result["major_grades"].state == "unmet"
    assert result["engl_1102"].state == "met"
    assert result["pending_grades"].state == "unmet"
    assert all(code in result["pending_grades"].detail for code in ["(I)", "(IP)", "(NR)"])
    assert result["graduation_steps"].state == "review"


def test_withdrawal_counts_for_permission_and_scoped_documentation():
    rows = [
        attempt("CS 3305", "W", id="first"),
        attempt("CS 3305", "F", term="Spring 2026"),
        attempt("CS 3305", None, term="Spring 2027", id="third", status="planned"),
    ]
    assert "CS 3305" in checks(rows[:2])["repeat_permission"].detail
    assert checks(rows)["repeat_permission"].state == "review"
    approval = Approval(
        kind="repeat",
        courses=["CS 3305"],
        status="documented",
        until="Fall 2026",
        evidence="Chair approval",
    )
    assert checks(rows, approvals=[approval])["repeat_permission"].state == "review"
    approval.until = "Spring 2027"
    assert checks(rows, approvals=[approval])["repeat_permission"].state == "met"
    approval.status = "hypothetical"
    assert checks(rows, approvals=[approval])["repeat_permission"].state == "review"
    topics = [
        row.model_copy(
            update={
                "course": "AMST 4490",
                "term": term,
                "repeatable": True,
                "topic": row.id,
                "evidence": "Separate syllabus",
            }
        )
        for row, term in zip(rows, ["Spring 2024", "Fall 2024", "Spring 2025"], strict=True)
    ]
    assert checks(topics)["repeat_permission"].state == "met"


@pytest.mark.parametrize(
    ("term", "cap"), [("Summer 2027", 13), ("Spring 2027", 18), ("Fall 2027", 18)]
)
def test_overload_requires_documented_scope(term, cap):
    rows = [attempt("CS 3305", None, cap, term, status="planned")]
    assert checks(rows)["course_load"].state == "met"
    rows.append(attempt("CS 3503", None, 1, term, status="planned"))
    assert checks(rows)["course_load"].state == "review"
    approval = Approval(
        kind="overload",
        credits=cap + 1,
        start=term,
        until=term,
        status="documented",
        evidence="Registrar approval",
    )
    assert checks(rows, approvals=[approval])["course_load"].state == "met"


def test_pending_and_unverified_rows_do_not_change_earned_totals():
    rows = [
        attempt("CS 3503", "I", status="in_progress"),
        attempt("CS 3502", "I", term="Summer 2026"),
        attempt("CS 3305", "A", origin="transfer"),
    ]
    result = checks(rows)
    assert "Spring 2026" in result["pending_grades"].detail
    assert "Fall 2026" in result["pending_grades"].detail
    assert result["unverified_credit"].state == "review"
    assert result["earned_hours"].detail.startswith("0 ")
