"""A different semester value needs an actual KSU topic award, with its own evidence."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.catalog import CURRENT
from packages.planner.directory import CreditDirectory, load_directory
from packages.planner.enrollment import rulebook
from packages.planner.explain import ExplainRequest, explain
from packages.planner.gpa import unconfirmed_grades
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def topic(**changes):
    return Attempt.model_validate(
        {
            "id": "special",
            "course": "CS 2290",
            "credits": 2,
            "term": "Spring 2027",
            "grade": "B",
            "credit_confirmed": True,
            "evidence": "Synthetic KSU confirmation of this amount",
            "topic": "Example",
        }
        | changes
    )


@pytest.mark.parametrize("credits", [1, 2])
@pytest.mark.parametrize("term", ["Fall 2026", "Spring 2027", "Summer 2027"])
def test_only_the_confirmed_hours_are_consumed(credits, term):
    row = topic(credits=credits, term=term)
    result = audit(AuditRequest(attempts=[row], as_of="Fall 2027"))
    view = result.posted
    assert view.validated and view.applied == view.earned == view.resident == credits
    assert sum(p.applied for p in view.progress if p.rule.group == "free") == credits
    assert unconfirmed_grades([row]) == set()
    source = result.credit_sources[row.id]
    assert source.hours == [3]
    assert source.semester.hours == [1, 2, 3]
    assert source.semester.url == rulebook().semester_source(row.course, term).url


@pytest.mark.parametrize(
    "change",
    [
        {"term": "Fall 2027"},
        {"course": "CS 3305"},
        {"origin": "transfer", "accepted": True},
        {"topic": ""},
        {"credits": 4},
        {"credit_confirmed": False},
    ],
)
def test_no_other_amount_or_attempt_can_borrow_the_exception(change):
    row = topic(**change)
    result = audit(AuditRequest(attempts=[row], as_of="Fall 2027"))
    assert result.posted.applied == 0
    if row.resident:
        assert unconfirmed_grades([row]) == {"special"}
    if "credit_confirmed" in change or "topic" in change:
        assert any("Owl Express" in x and "topic" in x for x in result.posted.review)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_id", "owl.202608.CS2290"),
        ("url", "https://owlexpress.kennesaw.edu/"),
        ("hours", [3]),
        ("hours", [1, 2, 4]),
        ("hours", [1, 2, 2, 3]),
        ("hours", [0, 3]),
        ("hours", [3, 4]),
        ("hours", [3, 19]),
    ],
)
def test_catalog_and_semester_are_checked_together(field, value):
    data = load_directory(CURRENT).model_dump()
    data["manifest"]["topic_hours"]["CS 2290"]["Spring 2027"][field] = value
    with pytest.raises(ValidationError, match="topic credit"):
        CreditDirectory.model_validate(data)


def scenario(permission=True):
    record = passing_record(CURRENT)
    record.as_of = "Fall 2026"
    record.attempts = [
        a.model_copy(update={"term": record.as_of})
        for a in record.attempts
        if a.course != "ARCH 1000"
    ]
    row = topic(status="planned")
    record.attempts.append(row)
    if permission:
        record.approvals.append(
            Approval(
                kind="permission",
                status="documented",
                courses=[row.course],
                topic=row.topic,
                evidence="Synthetic clearance",
            )
        )
    return PlanRequest(
        record=record,
        settings={"start": row.term, "terms": 1, "cap": 2, "strict_terms": [row.term]},
        snapshot={
            "source": "Synthetic",
            "synthetic": True,
            "snapshot_date": "2026-12-10",
            "coverage": [
                {"term": row.term, "course": row.course, "subject": "CS", "complete": True}
            ],
            "sections": [
                {
                    "term": row.term,
                    "course": row.course,
                    "credits": hours,
                    "crn": str(hours),
                    "topic": row.topic,
                    "delivery": "asynchronous",
                    "status": "open",
                }
                for hours in (1, 2, 3)
            ],
        },
    )


def test_verified_two_credit_enrollment_matches_a_two_credit_section_and_replay():
    request = scenario()
    answer = solve_plan(request, repairs=False)
    assert answer.validated, (answer.status, answer.conflicts, answer.diagnostic)
    assert answer.loads == {"Spring 2027": 2}
    assert answer.audit.complete and answer.audit.applied == 120
    assert [(a.attempt.course, a.crn) for a in answer.assignments] == [("CS 2290", "2")]
    payload = answer.model_dump(mode="json")
    assert check_plan(request, payload) == []
    payload["assignments"][0]["attempt"]["credit_confirmed"] = False
    assert check_plan(request, payload)


def test_credit_confirmation_is_neither_registration_permission_nor_a_new_size_for_search():
    assert not solve_plan(scenario(False), repairs=False).validated
    req = scenario()
    req.record.attempts.pop()
    assert not solve_plan(req, repairs=False).validated


def test_term_explanation_uses_the_confirmed_amount_for_capacity_and_the_matching_section():
    req = scenario()
    why = ExplainRequest(scenario=req, course="CS 2290", action="why_not", term="Spring 2027")
    report = explain(why)
    assert report.enrollment.qualified
    assert report.issues == []
