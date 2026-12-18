import pytest

from fixtures.transcripts import passing_record
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def topic(code, name, term, *, grade, status="completed"):
    return Attempt(
        id=term.replace(" ", ""),
        course=code,
        credits=3,
        term=term,
        status=status,
        grade=grade,
        repeatable=True,
        topic=name,
        evidence="Distinct syllabus on file",
    )


@pytest.mark.parametrize("code", ["AMST 3740", "AMST 4490"])
@pytest.mark.parametrize("old_grade", ["A", "F", "W"])
@pytest.mark.parametrize("requested", [True, False])
def test_anonymous_slot_cannot_repeat_a_documented_topic(code, old_grade, requested):
    record = passing_record("2026-2027")
    record.attempts.append(topic(code, "Poetry", "Fall 2026", grade=old_grade))
    settings = {"requested": [code]} if requested else {"pins": {code: "Fall 2030"}}
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1, **settings})
    result = solve_plan(req, repairs=False)
    assert result.status == "incomplete" and not result.validated
    assert any(code in issue and "topic" in issue and "Record" in issue for issue in result.limits)


@pytest.mark.parametrize("code", ["AMST 3740", "AMST 4490"])
@pytest.mark.parametrize("second,expected", [("Drama", 126), ("POETRY", 123)])
def test_commitments_preserve_topic_identity_in_solver_replay_and_gpa(code, second, expected):
    record = passing_record("2020-2021")
    posted = topic(code, "Poetry", "Fall 2024", grade="C")
    planned = topic(code, second, "Spring 2027", grade="A", status="planned")
    record.attempts.extend([posted, planned])
    record.as_of = "Fall 2026"
    req = PlanRequest(
        record=record,
        settings={
            "start": "Spring 2027",
            "terms": 2,
            "assume_offered": [{"course": code, "term": "Spring 2027"}],
            "requested": [code],
        },
    )
    plan = solve_plan(req, repairs=False)
    assert (
        plan.validated and plan.audit.earned == expected and plan.assignments[0].attempt == planned
    )
    assert not check_plan(req, plan.model_dump(mode="json"))
    result = compute_gpa(GpaRequest(attempts=record.attempts[:-1], projected=[planned]))
    assert result.projected.earned_hours == result.projected.institutional.hours == expected
    assert result.projected.cumulative.hours == 126


def test_new_scenario_never_repeats_an_unrequested_failed_topic():
    record = passing_record("2026-2027")
    record.attempts = [row for row in record.attempts if row.course != "ARCH 1000"]
    assert sum(row.credits for row in record.attempts) == 118
    record.attempts.append(topic("AMST 3740", "A", "Fall 2026", grade="F"))
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    result = solve_plan(req, repairs=False)
    assert result.validated
    assert "AMST 3740" not in {p.attempt.course for p in result.assignments}
    assert not check_plan(req, result.model_dump(mode="json"))


def test_replay_rejects_mixed_topic_evidence_even_when_the_grade_is_failing():
    req = PlanRequest(
        record=passing_record("2026-2027"),
        settings={
            "start": "Fall 2030",
            "terms": 1,
            "requested": ["AMST 4490"],
            "grades": {"AMST 4490": "F"},
        },
    )
    clean = solve_plan(req, repairs=False)
    assert clean.validated
    req.record.attempts.append(topic("AMST 4490", "Poetry", "Fall 2026", grade="F"))
    assert any("topic" in e.lower() for e in check_plan(req, clean.model_dump(mode="json")))
