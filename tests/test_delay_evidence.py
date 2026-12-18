"""Only a dated registration dependency can connect two moves in a delay chain."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.explain import ExplainRequest, explain
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest, PlanSettings
from packages.planner.schedule import Meeting, Section, SectionSnapshot
from packages.planner.solve import solve_plan

FIRST, NEXT, LAST = "Fall 2030", "Spring 2031", "Summer 2031"


def missing(*courses, **settings):
    record = passing_record("2026-2027")
    record.attempts = [a for a in record.attempts if a.course not in courses]
    return PlanRequest(record=record, settings={"start": FIRST, "terms": 3, **settings})


def substitute(kind, course, requirement, **scope):
    return Approval(
        kind=kind,
        courses=[course],
        substitutes_for=[requirement],
        status="documented",
        evidence="Synthetic decision",
        **scope,
    )


def delay(req, course):
    report = explain(ExplainRequest(scenario=req, course=course, action="delay"))
    assert report.delta and report.delta.finish_proven, report
    variant = PlanRequest(record=req.record, settings=report.settings, snapshot=req.snapshot)
    assert not check_plan(variant, report.result.model_dump(mode="json"))
    return report


def test_a_later_finish_from_the_load_cap_is_not_a_prerequisite_delay():
    req = missing(
        "CS 3502",
        "CS 4850",
        cap=3,
        forbidden=[{"course": "CS 4850", "term": FIRST}, {"course": "CS 3502", "term": LAST}],
    )
    req.record.approvals = [substitute("prerequisite", "CS 4308", "CS 3502", until=NEXT)]
    report = delay(req, "CS 3502")
    assert report.baseline_finish == NEXT and report.result.finish == LAST
    assert report.delta.terms == 1 and report.bottleneck
    # The later solution uses CS 3502. The original term still permitted CS 4308.
    assert report.result.assignments[-1].enrollment.used == ["CS 3502", "SWE 3313"]
    assert not report.chain


def test_a_substitution_can_be_the_actual_delaying_prerequisite():
    req = missing("CS 3502", "CS 4308", "CS 4850", excluded=["CS 3502"])
    req.record.attempts.append(
        Attempt(id="extra", course="CS 4267", credits=3, term="Fall 2029", grade="B")
    )
    req.record.approvals = [
        substitute("degree", "CS 4267", "CS 3502"),
        substitute("prerequisite", "CS 4308", "CS 3502", rule="CS 4850"),
    ]
    report = delay(req, "CS 4308")
    assert report.delta.terms == 1 and report.bottleneck
    assert [(link.source, link.target, link.timing) for link in report.chain] == [
        ("CS 4308", "CS 4850", "prior")
    ]
    assert report.chain[0].rule_id.endswith("CS4850")


def test_a_concurrent_move_tracks_the_same_or_earlier_constraint():
    req = missing("CS 3502", "CS 4504")
    report = delay(req, "CS 3502")
    assert report.delta.terms == 1 and report.bottleneck
    assert [(link.source, link.target, link.timing) for link in report.chain] == [
        ("CS 3502", "CS 4504", "prior_or_same")
    ]


def test_a_retake_delay_uses_the_later_attempt_and_keeps_the_original_commitment():
    req = missing("CS 3502", "CS 4850", terms=4)
    req.record.attempts.append(
        Attempt(
            id="current", course="CS 3502", term=FIRST, status="in_progress", grade="F", credits=3
        )
    )
    report = delay(req, "CS 3502")
    assert [a.attempt.term for a in report.result.assignments] == [FIRST, LAST, "Fall 2031"]
    assert report.proposed == NEXT
    assert [(link.source, link.target) for link in report.chain] == [("CS 3502", "CS 4850")]


def elective_retake():
    req = missing("CS 4265", strict_terms=[FIRST, NEXT, LAST], cap=3)
    req.record.attempts.append(
        Attempt(
            id="current", course="CS 4265", term=FIRST, status="in_progress", grade="F", credits=3
        )
    )
    req.snapshot = SectionSnapshot(
        source="Synthetic",
        synthetic=True,
        snapshot_date="2030-06-01",
        sections=[
            Section(
                course=code, term=term, crn=f"section{i}", status="open", delivery="asynchronous"
            )
            for i, (code, term) in enumerate(
                [("CS 4265", FIRST), ("CS 4265", NEXT), ("CS 4265", LAST), ("CS 4522", NEXT)]
            )
        ],
    )
    req.settings.preferred_delivery = "asynchronous"
    other = req.snapshot.sections[-1]
    other.delivery = "synchronous"
    other.meetings = [
        Meeting(
            first="2031-02-01", last="2031-03-01", days=[0], campus="Online", start=600, end=675
        )
    ]
    return PlanRequest.model_validate_json(req.model_dump_json())


def test_delaying_an_elective_retake_must_not_silently_replace_the_retake():
    req = elective_retake()
    report = delay(req, "CS 4265")
    assert report.proposed == NEXT
    assert [(p.attempt.course, p.attempt.term) for p in report.result.assignments] == [
        ("CS 4265", FIRST),
        ("CS 4265", LAST),
    ]
    assert report.delta.terms == 1 and report.bottleneck


def test_the_original_placement_cannot_pass_replay_with_a_delay_request():
    req = elective_retake()
    original = solve_plan(req, repairs=False)
    assert original.validated
    req.settings.requested = ["CS 4265"]
    req.settings.requested_after = {"CS 4265": NEXT}
    assert "Explicit course constraint violated" in check_plan(
        req, original.model_dump(mode="json")
    )
    report = explain(ExplainRequest(scenario=req, course="CS 4265", action="why_not", term=NEXT))
    assert f"Requested after {NEXT}." in report.issues
    assert report.proposed == LAST


def test_reject_unattached_or_out_of_horizon_delay_rules():
    with pytest.raises(ValidationError, match="Only requested"):
        PlanSettings(requested_after={"CS 3502": "Spring 2027"})
    with pytest.raises(ValidationError, match="horizon"):
        PlanSettings(requested=["CS 3502"], requested_after={"CS 3502": "Spring 2040"})


def test_forbidding_the_retake_can_choose_a_different_elective():
    req = elective_retake()
    report = explain(ExplainRequest(scenario=req, course="CS 4265", action="forbid"))
    assert report.proposed == NEXT
    assert report.result.finish == NEXT and report.delta.terms == 0
    assert report.result.assignments[-1].attempt.course == "CS 4522"


def test_moving_a_retake_onto_the_failure_is_not_a_successful_move():
    req = elective_retake()
    report = explain(ExplainRequest(scenario=req, course="CS 4265", action="move", term=FIRST))
    assert not report.delta and report.settings is None
    assert "commitment" in report.issues[0]


def test_pinning_the_committed_term_does_not_lock_a_different_attempt():
    req = elective_retake()
    req.settings.pins = {"CS 4265": FIRST}
    report = delay(req, "CS 4265")
    assert report.settings.pins == req.settings.pins
    assert report.result.finish == LAST


def test_inspecting_a_commitment_in_its_own_term_does_not_move_the_later_retake():
    req = elective_retake()
    req.settings.requested = ["CS 4265"]
    req.settings.requested_after = {"CS 4265": NEXT}
    req.settings.pins = {"CS 4265": LAST}
    inspection = explain(
        ExplainRequest(scenario=req, course="CS 4265", action="why_not", term=FIRST)
    )
    assert inspection.proposed == FIRST
    assert inspection.enrollment.qualified
    assert not inspection.issues
