"""A passing non-letter is not evidence of every possible minimum."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.archive import PlanFile, restore
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.enrollment import enrollment_check
from packages.planner.gpa import posted_gpa
from packages.planner.history import Timeline
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

B_YEAR = "2025-2026"
START = "Fall 2030"


def transfer(code, approved=True, **extra):
    return Attempt.model_validate(
        {
            "id": "graded",
            "course": code,
            "term": "Fall 2025",
            "grade": "T",
            "credits": 3,
            "origin": "transfer",
            "accepted": True,
            "approved": approved,
            "evidence": "Minimum on file",
        }
        | extra
    )


def replace(year, approved=True):
    record = passing_record(year)
    record.attempts = [a for a in record.attempts if a.course != "CSE 1322"]
    record.attempts.append(transfer("CSE 1322", approved))
    return record


def test_default_nonletter_evidence_confirms_c_but_does_not_erase_a_historical_b():
    current = allocate(replace("2026-2027"))
    assert current.validated and current.complete
    request = replace(B_YEAR)
    old = allocate(request)
    assert old.validated and not old.complete
    item = next(p for p in old.progress if p.rule.courses == ["CSE 1322"])
    assert item.state == "review" and any("B" in issue and "T" in issue for issue in item.issues)
    request.approvals.append(
        Approval(
            kind="progression",
            courses=["CSE 1322"],
            status="documented",
            evidence="C accepted for this student",
        )
    )
    assert allocate(request).complete


@pytest.mark.parametrize("grade", ["K", "S", "P", "T", "EX"])
def test_transfer_minimum_must_be_high_enough_for_the_registration_route(grade):
    math = transfer("MATH 2345", id="math")
    prior = transfer("CPE 3000", grade=grade, term="Fall 2026", credits=4)
    assert not enrollment_check("CS 3305", START, [math, prior], []).qualified
    prior.approved = "B"
    assert enrollment_check("CS 3305", START, [math, prior], []).qualified
    prior.credits = 3
    assert not enrollment_check("CS 3305", START, [math, prior], []).qualified


def test_explicit_b_survives_an_ordinary_c_repeat_without_creating_quality_points():
    record = replace(B_YEAR, "B")
    record.attempts.append(
        Attempt(id="repeat", course="CSE 1322", term="Fall 2026", grade="C", credits=3)
    )
    view = allocate(record)
    assert view.validated and view.complete and view.earned == 120
    assert not check_audit(record, view.model_dump(mode="json"))
    request = PlanRequest(record=record, settings={"start": START, "terms": 1})
    result = solve_plan(request, repairs=False)
    assert result.validated and not result.assignments
    earned = posted_gpa(record.attempts[-2:])
    assert earned.institutional.quality_points == 6 and earned.institutional.hours == 3
    assert earned.ledger[0].earned_hours == 3 and earned.ledger[1].earned_hours == 0
    record.attempts[-2].approved = True
    assert check_audit(record, view.model_dump(mode="json"))


def test_a_degree_substitution_alone_does_not_give_a_nonletter_the_new_grade():
    request = replace(B_YEAR)
    request.attempts[-1].course = "CSE 1999"
    request.approvals.append(
        Approval(
            kind="degree",
            courses=["CSE 1999"],
            substitutes_for=["CSE 1322"],
            status="documented",
            evidence="Course match only",
        )
    )
    assert not allocate(request).complete
    request.attempts[-1].approved = "B"
    assert allocate(request).complete


@pytest.mark.parametrize("grade", ["F", "A", "W", "NR"])
def test_grade_approval_cannot_modify_a_letter_or_an_unearned_result(grade):
    with pytest.raises(ValidationError):
        transfer("CSE 1322", grade=grade)


def test_restore_renews_the_proof_against_the_same_approved_minimum():
    req = PlanRequest(record=replace(B_YEAR, "B"), settings={"start": START, "terms": 1})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not plan.assignments
    original = PlanFile(
        format="gradgraph.plan", revision=1, inputs=req, result=plan, timeline=Timeline()
    )
    loaded = restore(PlanFile.model_validate_json(original.model_dump_json()))
    assert loaded.document.inputs.record.attempts[-1].approved == "B" and not loaded.notices
    assert loaded.document.result.validated
    original.inputs.record.attempts[-1].approved = "C"
    with pytest.raises(ValueError, match="failed independent verification"):
        restore(original)
