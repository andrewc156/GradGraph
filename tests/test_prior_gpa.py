"""A permission alone cannot supply points or turn a projected grade into prior work."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TERM = "Fall 2030"
DIRECTED = "CS 4400"
SEMINAR = "CS 4493"
INTERNSHIP = "CSE 4983"


def clearance(code, **changes):
    return Approval.model_validate(
        {
            "kind": "permission",
            "courses": [code],
            "status": "documented",
            "evidence": "Synthetic department clearance including all non-computable conditions",
        }
        | changes
    )


def grade(id, code, value, term="Spring 2030", **options):
    return Attempt(id=id, course=code, term=term, credits=3, grade=value, **options)


@pytest.mark.parametrize(
    "code,target", [(DIRECTED, "3.00"), (SEMINAR, "3.00"), (INTERNSHIP, "2.50")]
)
def test_permission_does_not_waive_a_published_gpa_requirement(code, target):
    rows = passing_record(CURRENT).attempts
    for a in rows:
        a.grade = "C"
    blocked = enrollment_check(code, TERM, rows, [clearance(code)])
    assert not blocked.qualified and any(target in issue for issue in blocked.unmet)
    for a in rows:
        a.grade = "B"
    proof = enrollment_check(code, TERM, rows, [clearance(code)])
    assert proof.qualified and target in proof.condition
    assert any("3.00" in note for note in proof.notes)
    assert any("Grading" in source.locator for source in proof.supplemental)


@pytest.mark.parametrize(
    "value,passed",
    [("A", True), ("B", True), ("C", False), ("F", False), ("S", False), ("I", False)],
)
def test_no_gpa_is_not_a_passing_gpa_and_same_term_grade_cannot_help(value, passed):
    rows = [
        grade("g", "ENGL 1101", value),
        grade("current", "ENGL 1102", "A", TERM),
        grade("external", "POLS 1101", "A", origin="transfer", accepted=True),
    ]
    proof = enrollment_check(DIRECTED, TERM, rows, [clearance(DIRECTED)])
    assert proof.qualified == passed
    assert "major" in proof.condition.lower()
    assert any("2.13" in source.locator for source in proof.supplemental)


def test_department_can_identify_the_basis_but_cannot_remove_the_floor():
    rows = [grade("low", "ENGL 1101", "F", "Fall 2029"), grade("retry", "ENGL 1101", "B")]

    def check(*approvals):
        return enrollment_check(SEMINAR, TERM, rows, list(approvals))

    assert not check(clearance(SEMINAR)).qualified
    yes = clearance(SEMINAR, gpa_basis="institutional")
    no = clearance(SEMINAR, gpa_basis="cumulative")
    assert check(yes).qualified
    assert not check(no).qualified
    assert not check(yes, no).qualified
    assert not check(no, yes).qualified
    assert not check(clearance(SEMINAR), yes.model_copy(update={"until": "Spring 2030"})).qualified
    assert not check(
        clearance(SEMINAR), yes.model_copy(update={"status": "hypothetical"})
    ).qualified
    assert check(clearance(SEMINAR), yes).clearances == [1, 2]
    rows[-1].grade = "C"
    assert not check(yes).qualified


@pytest.mark.parametrize(
    "options",
    [
        {"kind": "repeat"},
        {"courses": [INTERNSHIP, SEMINAR]},
        {"courses": [DIRECTED]},
        {"crn": "123", "start": TERM, "until": TERM},
    ],
)
def test_basis_requires_one_matching_course_permission(options):
    with pytest.raises(ValidationError):
        clearance(SEMINAR, gpa_basis="institutional", **options)


def test_internship_exact_half_point_and_recorded_standing():
    rows = [a for a in passing_record(CURRENT).attempts if a.credits == 3][:30]
    for a in rows[:15]:
        a.grade = "C"
    approved = [clearance(INTERNSHIP)]
    assert enrollment_check(INTERNSHIP, TERM, rows, approved).qualified
    assert not enrollment_check(INTERNSHIP, TERM, rows, approved, standing="probation").qualified
    rows[15].grade = "C"
    assert not enrollment_check(INTERNSHIP, TERM, rows, approved).qualified


def scenario(code, **settings):
    record = passing_record(CURRENT)
    record.approvals = [clearance(code)]
    return PlanRequest(
        record=record, settings={"start": TERM, "terms": 1, "requested": [code], **settings}
    )


@pytest.mark.parametrize("code", [DIRECTED, SEMINAR, INTERNSHIP])
def test_optimizer_and_replay_check_the_prefix_ledger(code):
    req = scenario(code)
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.finish == TERM
    payload = plan.model_dump(mode="json")
    assert not check_plan(req, payload)
    for row in req.record.attempts:
        row.grade = "C"
    assert "Missing or incorrect registration evidence" in check_plan(req, payload)
    assert solve_plan(req, repairs=False).status == "infeasible"


def test_internship_needs_good_standing_even_above_the_gpa_floor():
    req = scenario(INTERNSHIP, standing={TERM: "warning"})
    assert solve_plan(req, repairs=False).status == "infeasible"


def test_an_earlier_grade_can_unlock_a_course_and_the_same_term_cannot():
    req = scenario(SEMINAR)
    rows = req.record.attempts
    rows[:] = [a for a in rows if a.course != "CS 4850"]
    next(a for a in rows if a.course == "ENGL 1102").grade = "C"
    req.settings.grades = {"CS 4850": "A"}
    assert solve_plan(req, repairs=False).status == "infeasible"
    req.settings.terms = 2
    result = solve_plan(req, repairs=False)
    assert result.validated, (result.status, result.diagnostic)
    assert [(a.attempt.course, a.attempt.term) for a in result.assignments] == [
        ("CS 4850", TERM),
        (SEMINAR, "Spring 2031"),
    ]
    req.settings.grades["CS 4850"] = "B"
    assert solve_plan(req, repairs=False).status == "infeasible"


def test_a_retaken_f_changes_institutional_but_not_the_cumulative_history():
    req = scenario(SEMINAR, terms=2)
    course = next(a for a in req.record.attempts if a.course == "CS 4850")
    course.grade = "F"
    assert solve_plan(req, repairs=False).status == "infeasible"
    req.record.approvals = [clearance(SEMINAR, gpa_basis="institutional")]
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {TERM: 3, "Spring 2031": 1}
    assert not check_plan(req, plan.model_dump(mode="json"))


def test_unverified_credit_cannot_supply_a_gpa_gate():
    req = scenario(DIRECTED)
    next(a for a in req.record.attempts if a.course == "ENGL 1102").grade = "C"
    extra = grade("unverified", "TEST 3333", "A")
    req.record.attempts.append(extra)
    assert not enrollment_check(DIRECTED, TERM, req.record.attempts, req.record.approvals).qualified
    denied = solve_plan(req, repairs=False)
    assert not denied.validated and denied.status == "incomplete"
    extra.evidence = "Synthetic university confirmation"
    extra.credit_confirmed = True
    assert solve_plan(req, repairs=False).validated
