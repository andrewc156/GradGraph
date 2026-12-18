"""A section clearance cannot satisfy a course gate, another section or a different term."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.enrollment import enrollment_check
from packages.planner.explain import ExplainRequest, explain
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import Section
from packages.planner.solve import solve_plan

FALL = "Fall 2030"
SPRING = "Spring 2031"
CODE = "CS 4850"


def permission(**scope):
    return Approval.model_validate(
        {
            "kind": "permission",
            "courses": [CODE],
            "status": "documented",
            "evidence": "Synthetic evidence",
            "start": FALL,
            "until": FALL,
            "crn": "A",
        }
        | scope
    )


@pytest.mark.parametrize(
    "bad",
    [
        {
            "kind": "overload",
            "start": FALL,
            "until": FALL,
            "credits": 21,
            "rule": "only in this block",
        },
        {"kind": "overload", "start": FALL, "until": FALL, "credits": 21, "courses": [CODE]},
        {"kind": "overload", "start": FALL, "until": FALL, "credits": 21, "topic": "Research"},
        {"kind": "permission", "courses": [CODE], "credits": 1},
        {"kind": "permission", "courses": [CODE], "substitutes_for": ["CS 3502"]},
        {"kind": "pairing", "courses": ["CSE 1321"], "credits": 1},
        {"kind": "waiver", "courses": [CODE], "rule": "major.CS4850"},
        {"kind": "waiver", "topic": "AI", "rule": "electives.ai"},
        {"kind": "waiver", "credits": 1, "rule": "major.CS4850"},
        {"kind": "repeat", "courses": [CODE], "rule": "ignore"},
        {"kind": "repeat", "courses": [CODE], "credits": 1},
    ],
)
def test_no_decision_can_ignore_a_supplied_limit(bad):
    with pytest.raises(ValidationError):
        Approval.model_validate(bad)


@pytest.mark.parametrize(
    "scope",
    [
        {"kind": "repeat"},
        {"courses": [CODE, "CS 3502"]},
        {"until": SPRING},
        {"until": None},
        {"start": None, "until": None},
        {"crn": ""},
    ],
)
def test_a_section_decision_is_limited_to_one_course_crn_and_term(scope):
    with pytest.raises(ValidationError):
        permission(**scope)


@pytest.mark.parametrize("course", ["MATH 1190", "CS 4491", "CSE 4983"])
def test_a_section_only_decision_cannot_clear_a_course_gate(course):
    topic = "Robotics" if course == "CS 4491" else ""
    decision = permission(courses=[course], topic=topic)
    record = passing_record("2026-2027")
    rows = [a for a in record.attempts if a.course != "MATH 1113"]
    proof = enrollment_check(course, FALL, rows, [decision], topic=topic)
    assert not proof.qualified and not proof.clearances
    course_decision = permission(courses=[course], topic=topic, crn=None)
    assert enrollment_check(course, FALL, rows, [course_decision], topic=topic).qualified


def scenario(*approvals):
    record = passing_record("2026-2027")
    record.attempts = [a for a in record.attempts if a.course != CODE]
    record.approvals = list(approvals)
    return PlanRequest(
        record=record,
        settings={"start": FALL, "terms": 2},
        snapshot={
            "synthetic": True,
            "source": "Test",
            "snapshot_date": "2030-06-03",
            "sections": [
                Section(course=CODE, term=t, crn=crn, status="permission", delivery="asynchronous")
                for t in (FALL, SPRING)
                for crn in ("A", "B")
            ],
            "coverage": [{"subject": "CS", "term": t, "complete": True} for t in (FALL, SPRING)],
        },
    )


def test_section_authorization_and_replay_identify_the_qualifying_decision():
    req = scenario(permission(status="pending"), permission(crn="B"))
    result = solve_plan(req, repairs=False)
    assert result.validated and result.finish == FALL
    (item,) = result.assignments
    assert item.crn == "B" and item.section_approval == 2 and not item.enrollment.clearances
    raw = result.model_dump(mode="json")
    assert not check_plan(req, raw)
    raw["assignments"][0]["section_approval"] = 1
    assert "Incorrect section approval" in check_plan(req, raw)

    # The same section in a different authorization scope must fail even when the CRN exists.
    req.record.approvals[1].crn = "A"
    assert "Missing section permission" in check_plan(req, result.model_dump(mode="json"))


def test_delay_and_lock_cannot_borrow_the_other_sections_clearance():
    req = scenario(permission())
    req.settings.pins = {CODE: FALL}
    req.settings.section_locks = {CODE: "B"}
    assert solve_plan(req, repairs=False).status == "infeasible"
    blocked = explain(ExplainRequest(scenario=req, action="why_not", course=CODE, term=FALL))
    assert "Section B needs section permission." in blocked.issues
    req.settings.pins.clear()
    req.settings.section_locks.clear()
    delay = explain(ExplainRequest(scenario=req, action="delay", course=CODE))
    assert delay.result.status == "infeasible"
    req.record.approvals.append(permission(start=SPRING, until=SPRING))
    delay = explain(ExplainRequest(scenario=req, action="delay", course=CODE))
    assert delay.result.validated and delay.result.finish == SPRING
    assert delay.result.assignments[0].section_approval == 2
