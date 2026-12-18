"""Degree topic classification and prerequisite clearance are independent decisions."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TITLE = "Vision for Robotics"
TERM = "Fall 2030"
COURSE = "CS 4491"


def special(code=COURSE, title=TITLE, year=CURRENT, branch="ai"):
    record = passing_record(year, branch)
    row = record.attempts[-1]
    row.course, row.topic, row.id = code, title, "special"
    return record


def decision(kind="topic", course=COURSE, **fields):
    return Approval.model_validate(
        {
            "kind": kind,
            "courses": [course],
            "rule": "electives.ai" if kind == "topic" else "",
            "topic": TITLE,
            "status": "documented",
            "evidence": "Synthetic clearance",
        }
        | fields
    )


@pytest.mark.parametrize("code", [COURSE, "CSE 4983"])
@pytest.mark.parametrize("year", ["2020-2021", "2025-2026", CURRENT])
@pytest.mark.parametrize("branch", ["ai", "data", "cyber"])
def test_verified_topic_is_counted_only_for_the_named_concentration(code, year, branch):
    record = special(code, year=year, branch=branch)
    record.approvals.append(decision("permission", course=code))
    assert not allocate(record).complete
    record.approvals.append(decision(course=code, rule=f"electives.{branch}"))
    view = allocate(record)
    assert view.complete and view.validated and view.applied == 120
    item = next(a for p in view.progress for a in p.evidence if a.attempt_id == "special")
    assert item.topic_approval == 2 and item.rule_id == f"electives.{branch}"
    item.topic_approval = 1
    assert any("topic" in e for e in check_audit(record, view))


@pytest.mark.parametrize("name", ["ai", "Artificial Intelligence", ""])
def test_branch_names_alone_are_not_topic_approval(name):
    record = special(title=name)
    result = allocate(record)
    option = next(i for i in result.progress if i.rule.id == "electives.ai")
    assert option.state == "review" and not result.complete
    assert any("topic" in i for i in option.issues)


@pytest.mark.parametrize(
    "change",
    [
        {"status": "pending"},
        {"status": "hypothetical"},
        {"until": "Spring 2028"},
        {"rule": "electives.cyber"},
        {"courses": ["CSE 4983"]},
        {"topic": "Language models"},
    ],
)
def test_no_credit_for_a_topic_decision_out_of_scope(change):
    record = special()
    record.approvals.append(decision(**change))
    assert not allocate(record).complete


@pytest.mark.parametrize(
    "invalid", [{"topic": ""}, {"rule": ""}, {"courses": []}, {"courses": [COURSE, "CSE 4983"]}]
)
def test_a_topic_decision_identifies_one_course_topic_and_rule(invalid):
    with pytest.raises(ValidationError):
        decision(**invalid)


def test_research_does_not_acquire_a_nonexistent_concentration_qualifier():
    assert allocate(special("CS 4492", title="")).complete


def test_advanced_topics_requires_topic_specific_registration_clearance():
    rows = special().attempts[:-1]
    for approvals in [
        [decision()],
        [decision("permission", topic="")],
        [decision("permission", topic="AI")],
    ]:
        assert not enrollment_check(COURSE, TERM, rows, approvals, topic=TITLE).qualified
    assert enrollment_check(COURSE, TERM, rows, [decision("permission")], topic=TITLE).qualified


def topic_plan(approvals, **settings):
    record = special()
    record.attempts.pop()
    record.approvals = approvals
    return PlanRequest(
        record=record,
        settings={
            "start": TERM,
            "terms": 1,
            "strict_terms": [TERM],
            "pins": {COURSE: TERM},
            "section_locks": {COURSE: "A"},
            **settings,
        },
        snapshot={
            "source": "Synthetic sections",
            "snapshot_date": "2026-12-17",
            "synthetic": True,
            "sections": [
                {
                    "term": TERM,
                    "course": COURSE,
                    "crn": crn,
                    "status": "open",
                    "delivery": "asynchronous",
                    "topic": name,
                }
                for crn, name in [("B", "Compiler Design"), ("A", TITLE)]
            ],
            "coverage": [{"term": TERM, "subject": "CS", "course": COURSE, "complete": True}],
        },
    )


def test_named_section_permission_and_topic_are_all_required_on_replay():
    req = topic_plan([decision("permission"), decision()])
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated, (plan.conflicts, plan.diagnostic)
    (item,) = plan.assignments
    assert item.attempt.topic == TITLE and item.crn == "A"
    assert "electives.ai" in item.requirements
    raw = plan.model_dump(mode="json")
    assert not check_plan(req, raw)
    raw["assignments"][0]["attempt"]["topic"] = "Compiler Design"
    assert check_plan(req, raw)


def test_a_permission_without_a_saved_section_only_projects_the_documented_topic():
    req = topic_plan([decision("permission"), decision()], section_locks={}, strict_terms=[])
    req.snapshot = None
    result = solve_plan(req, repairs=False)
    assert result.validated and result.assignments[0].attempt.topic == TITLE
    assert result.assignments[0].crn is None
    assert not result.complete_weeks


@pytest.mark.parametrize("which", ["topic", "permission", "other_section", "expired"])
def test_plan_cannot_transfer_eligibility_between_topics(which):
    approvals = [decision(), decision("permission")]
    if which in {"topic", "permission"}:
        approvals = [a for a in approvals if a.kind != which]
    elif which == "expired":
        approvals[0].until = "Summer 2030"
    req = topic_plan(approvals, section_locks={COURSE: "B" if which == "other_section" else "A"})
    assert solve_plan(req, repairs=False).status in {"infeasible", "incomplete"}
