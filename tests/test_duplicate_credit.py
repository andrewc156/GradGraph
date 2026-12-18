"""§5.6 applies to hours even when both graded codes remain on a transcript."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

OLD, NEW = "CS 3642", "AI 3642"


def decision(*courses, **kwargs):
    return Approval.model_validate(
        {
            "kind": "duplicate",
            "courses": courses or [NEW, OLD],
            "status": "documented",
            "evidence": "Synthetic registrar decision about earned hours",
        }
        | kwargs
    )


def both():
    record = passing_record(CURRENT, "ai")
    record.attempts = [a for a in record.attempts if a.course != "PSYC 1101"]
    record.attempts.append(Attempt(id="old", course=OLD, credits=3, term="Fall 2027", grade="A"))
    return record


def test_a_name_change_is_a_question_until_its_scope_is_confirmed():
    record = both()
    result = audit(record)
    assert any(OLD in note and NEW in note and "duplicate" in note for note in result.posted.review)
    assert result.posted.earned == 120
    assert any(c.state == "review" and NEW in c.detail for c in result.checks)
    record.approvals = [decision(status="pending")]
    assert audit(record).posted.earned == 120


@pytest.mark.parametrize("reverse", [False, True])
def test_same_credit_decision_never_awards_both_codes_or_erases_quality_points(reverse):
    record = both()
    before = compute_gpa(GpaRequest(attempts=record.attempts)).posted
    record.approvals = [decision()]
    if reverse:
        record.attempts.reverse()
    result = audit(record)
    assert result.posted.validated and not result.posted.complete
    assert result.posted.earned == result.posted.applied == 117
    assert not check_audit(record, result.posted)
    assert any(c.id == "earned_hours" and c.state == "unmet" for c in result.checks)
    gpa = compute_gpa(GpaRequest(attempts=record.attempts, approvals=record.approvals)).posted
    assert gpa.institutional == before.institutional and gpa.cumulative == before.cumulative
    assert gpa.qualifying_hours == 117
    pair = {row.course: row for row in gpa.ledger if row.course in {NEW, OLD}}
    assert pair[NEW].earned_hours == 3 and pair[OLD].earned_hours == 0
    assert "duplicate" in pair[OLD].reason.lower()
    assert "117 of 120" in next(c.detail for c in result.checks if c.id == "earned_hours")
    plan = solve_plan(
        PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1}), repairs=False
    )
    assert plan.validated and sum(plan.loads.values()) == 3, plan.diagnostic
    assert not check_plan(
        PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1}),
        plan.model_dump(mode="json"),
    )


def test_duplicate_credit_does_not_grant_a_substitution_or_prerequisite():
    record = both()
    record.attempts = [a for a in record.attempts if a.course != NEW]
    record.approvals = [decision()]
    result = audit(record)
    assert result.posted.earned == 117
    slot = next(p for p in result.posted.progress if p.rule.id == "electives.AI3642")
    assert slot.state == "review"
    assert not enrollment_check("AI 4267", "Fall 2030", record.attempts, record.approvals).qualified
    record.approvals.append(
        Approval(
            kind="degree",
            courses=[OLD],
            substitutes_for=[NEW],
            evidence="Synthetic scoped decision",
            status="documented",
            rule="electives.AI3642",
        )
    )
    slot = next(p for p in audit(record).posted.progress if p.rule.id == "electives.AI3642")
    assert slot.state == "met"
    assert not enrollment_check("AI 4267", "Fall 2030", record.attempts, record.approvals).qualified


def test_planning_the_recognized_code_displaces_the_previous_credit():
    record = both()
    record.attempts = [a for a in record.attempts if a.course != NEW]
    record.approvals = [decision()]
    req = PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 1, "requested": [NEW]}
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not check_plan(req, plan.model_dump(mode="json")), plan.diagnostic
    assert plan.audit.earned == 120 and sum(plan.loads.values()) == 6
    assert NEW in [item.attempt.course for item in plan.assignments]


def test_documented_groups_require_two_codes_and_cannot_overlap():
    with pytest.raises(ValidationError):
        decision(OLD)
    record = both()
    with pytest.raises(ValidationError):
        GpaRequest(attempts=record.attempts, approvals=[decision(), decision(OLD, "TEST 3642")])


@pytest.mark.parametrize("grade,adjusted", [("D", True), ("B", True), ("F", False)])
def test_projection_applies_the_credit_decision_only_when_both_pass(grade, adjusted):
    old = Attempt(id="old", course=OLD, credits=3, term="Fall 2025", grade="A")
    new = Attempt(id="new", course=NEW, credits=3, term="Fall 2026", grade=grade, status="planned")
    result = compute_gpa(GpaRequest(attempts=[old], projected=[new], approvals=[decision()]))
    assert result.posted.ledger[0].earned_hours == 3
    assert result.projected.ledger[0].earned_hours == (0 if adjusted else 3)
    assert result.projected.earned_hours == result.all_a.earned_hours == 3
    assert result.projected.institutional.hours == result.all_a.institutional.hours == 6
    assert result.all_a.ledger[1].earned_hours == 3


def test_unresolved_credit_warning_survives_planning_and_replay():
    record = both()
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and any("duplicate credit" in note for note in plan.assumptions)
    check = next(c for c in plan.checks if c.id == "dual_credit")
    assert check.state == "review" and "navoid=9273" in check.source
    plan.checks.remove(check)
    assert "Graduation check mismatch" in check_plan(req, plan.model_dump(mode="json"))


@pytest.mark.parametrize(
    "extra",
    [
        {"start": "Fall 2026"},
        {"topic": "Data analysis"},
        {"rule": "electives.ai"},
        {"credits": 3},
        {"substitutes_for": [NEW]},
    ],
)
def test_an_hours_decision_cannot_include_an_unmodeled_limit(extra):
    with pytest.raises(ValidationError):
        decision(**extra)


@pytest.mark.parametrize(
    "left,right,left_hours,right_hours",
    [
        ("CS 3304", "CS 3305", 4, 3),
        ("CS 3501", "CS 3503", 4, 3),
        ("CS 4242", "CS 3642", 3, 3),
        ("CS 4242", "AI 3642", 3, 3),
        ("ECON 2100", "ECON 2106", 3, 3),
        ("PERS 2700", "ISD 2700", 3, 3),
        ("SCI 1101", "SCI 1101K", 4, 4),
    ],
)
def test_identical_titles_leave_an_advising_question_until_a_duplicate_decision(
    left, right, left_hours, right_hours
):
    record = passing_record(CURRENT)
    record.attempts = [
        Attempt(id="old", course=left, credits=left_hours, term="Fall 2017", grade="B"),
        Attempt(id="new", course=right, credits=right_hours, term="Fall 2027", grade="A"),
    ]
    pending = audit(record).posted
    assert pending.validated and pending.earned == left_hours + right_hours
    assert any(left in note and right in note and "duplicate" in note for note in pending.review)
    record.approvals = [decision(right, left)]
    resolved = audit(record).posted
    assert resolved.validated and resolved.earned == right_hours
    assert not any("Do " in note and left in note and right in note for note in resolved.review)
