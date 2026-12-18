"""Regressions from independent attempts to invalidate graduation outcomes."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.audit_check import check_audit
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.records import Attempt


def grade(code, id, **change):
    return Attempt.model_validate(
        {"id": id, "course": code, "term": "Fall 2026", "grade": "A", "credits": 3, **change}
    )


def checks(result):
    return {c.id: c for c in result.checks}


def test_external_ties_cannot_erase_instruction():
    record = passing_record("2026-2027")
    record.as_of = "Fall 2030"
    local = record.attempts[:]
    record.attempts.extend(
        a.model_copy(
            update={
                "id": "ext." + a.id,
                "origin": "transfer",
                "accepted": True,
                "term": record.as_of,
            }
        )
        for a in local
    )
    result = audit(record)
    assert result.posted.resident == result.posted.earned == 120
    assert checks(result)["major_residence"].state == "met"
    assert {a.attempt_id for p in result.posted.progress for a in p.evidence} == {
        a.id for a in local
    }


def test_approved_nonletter_can_fill_the_slot_without_creating_gpa_points():
    record = passing_record("2026-2027")
    next(a for a in record.attempts if a.course == "CS 3305").grade = "D"
    record.attempts.append(
        grade(
            "CS 3305",
            "accepted",
            origin="transfer",
            grade="T",
            accepted=True,
            approved=True,
            evidence="Articulated for CS 3305",
        )
    )
    result = audit(record)
    assert result.posted.complete and result.posted.earned == 120
    applied = next(p for p in result.posted.progress if p.rule.id == "major.CS3305")
    assert applied.evidence[0].attempt_id == "accepted"
    line = compute_gpa(GpaRequest(attempts=record.attempts)).posted.ledger[-1]
    assert (line.quality_points, line.instruction_hours, line.earned_hours) == (0, 0, 3)


@pytest.mark.parametrize("reverse", [True, False])
def test_elective_choice_uses_resident_hours_when_needed(reverse):
    record = passing_record("2026-2027")
    required = {
        "CS 3502",
        "CS 3410",
        "CS 4504",
        "CS 4308",
        "CS 4306",
        "CS 3622",
        "CS 4850",
        "SWE 3313",
        "CSE 3801",
        "STAT 2332",
        "MATH 3260",
    }
    electives = {"SWE 3633", "SWE 3643", "CS 4412", "CS 4265", "CS 4422"}
    record.attempts = [a for a in record.attempts if a.course not in electives]
    for row in record.attempts:
        if row.course in required:
            row.origin = "transfer"
            row.accepted = True
    for number in [4265, 4412, 4422, 4522, 3626]:
        record.attempts.append(grade(f"CS {number}", str(number)))
    for number in [4612, 4622, 4626, 4722, 4524]:
        record.attempts.append(grade(f"CS {number}", str(number), origin="transfer", accepted=True))
    if reverse:
        record.attempts.reverse()
    result = audit(record)
    assert result.posted.complete
    assert checks(result)["major_residence"].detail.startswith("21 of 21")
    assert not check_audit(record, result.posted.model_dump(mode="json"))


def test_failed_major_slot_cannot_report_that_grade_requirements_are_met():
    record = passing_record("2026-2027")
    next(a for a in record.attempts if a.course == "CS 3305").grade = "D"
    result = audit(record)
    assert checks(result)["major_grades"].state == "unmet"
    assert "CS 3305" in checks(result)["major_grades"].detail
    record.attempts.append(grade("CS 3305", "better", term="Spring 2030", grade="C"))
    assert checks(audit(record))["major_grades"].state == "met"


@pytest.mark.parametrize("code", ["CSE 4983", "MATH 2345", "CS 3305", "CS 4491"])
def test_user_topic_does_not_override_repeat_credit_policy(code):
    with pytest.raises(ValidationError, match="repeatable"):
        grade(code, "extra", topic="Different", evidence="Claim", repeatable=True)


def test_repeatable_topics_use_attempt_term_and_distinct_content():
    rows = [
        grade(
            "AMST 4490", str(i), term=t, topic=topic, evidence="Different syllabi", repeatable=True
        )
        for i, (t, topic) in enumerate(
            [("Spring 2024", "Comedy"), ("Fall 2024", "Drama"), ("Spring 2025", "comedy")]
        )
    ]
    snapshot = compute_gpa(GpaRequest(attempts=rows)).posted
    assert snapshot.earned_hours == snapshot.institutional.hours == 6
    assert snapshot.cumulative.hours == 9
    with pytest.raises(ValidationError, match="repeatable"):
        grade(
            "AMST 4490", "x", term="Fall 2010", topic="Comedy", repeatable=True, evidence="Policy"
        )


def test_general_major_elective_cannot_take_required_course_even_with_a_pin():
    req = passing_record("2026-2027")
    req.allocation_pins["CS3305"] = "electives.general"
    assert audit(req).posted.status == "infeasible"
