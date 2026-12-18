"""§2.16 classification uses earned institutional credit before enrollment."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.gpa import posted_gpa
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

INTERNSHIP = "CSE 4983"


def internship_record():
    record = passing_record(CURRENT)
    for attempt in [a for a in record.attempts if a.credits == 3][:11]:
        attempt.origin, attempt.accepted = "transfer", True
    record.approvals = [
        Approval(
            kind="permission",
            courses=[INTERNSHIP],
            status="documented",
            evidence="Synthetic department clearance",
        )
    ]
    assert sum(row.instruction_hours for row in posted_gpa(record.attempts).ledger) == 87
    return record


def extra(**kwargs):
    return Attempt.model_validate(
        {
            "id": "extra",
            "course": "TEST 3000",
            "term": "Spring 2030",
            "credits": 3,
            "grade": "C",
            "credit_confirmed": True,
            "evidence": "Synthetic transcript confirms the stated credits",
        }
        | kwargs
    )


@pytest.mark.parametrize(
    "changes,allowed",
    [
        ({"credits": 2}, False),
        ({}, True),
        ({"grade": "S"}, True),
        ({"origin": "transfer", "accepted": True}, False),
        ({"grade": "K", "approved": True, "evidence": "Exam"}, False),
        ({"course": "MATH 1179", "credits": 4}, False),
        ({"course": "ENGL 1101"}, False),  # lower repeat than the accepted transfer
        ({"course": "ENGL 1101", "grade": "B"}, True),
        ({"renewal": True, "evidence": "Renewal"}, False),
    ],
)
def test_senior_boundary_replays_unique_earned_ksu_hours(changes, allowed):
    record = internship_record()
    record.attempts.append(extra(**changes))
    result = enrollment_check(INTERNSHIP, "Fall 2030", record.attempts, record.approvals)
    assert result.qualified == allowed
    if not allowed:
        assert any("90" in issue for issue in result.unmet)
    if "renewal" in changes:
        assert any("Renewal" in note for note in result.notes)
    plan = solve_plan(
        PlanRequest(
            record=record, settings={"start": "Fall 2030", "terms": 1, "requested": [INTERNSHIP]}
        ),
        repairs=False,
    )
    assert plan.status == ("optimal" if allowed else "infeasible"), plan.diagnostic
    assert plan.validated == allowed


def test_three_more_earned_hours_unlock_the_internship_only_in_a_later_term():
    record = internship_record()
    record.attempts.append(extra(course="MATH 1179", credits=4))
    req = PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 2, "requested": [INTERNSHIP]}
    )
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated, plan.diagnostic
    assert plan.loads == {"Fall 2030": 3, "Spring 2031": 3}
    assert plan.assignments[-1].attempt.course == INTERNSHIP
