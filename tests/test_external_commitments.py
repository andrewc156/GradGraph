"""Planned study elsewhere is credit evidence, never a KSU registration."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.catalog import CURRENT
from packages.planner.comparison import CatalogComparison, compare_catalogs
from packages.planner.explain import ExplainRequest, explain
from packages.planner.gpa import GpaRequest, compute_gpa, posted_gpa
from packages.planner.plan_check import check_plan
from packages.planner.planning_data import projected_record
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

FALL, SPRING = "Fall 2030", "Spring 2031"
COURSE = "CS 4850"


def scenario(code=COURSE, *, origin="transfer", accepted=True, status="planned", **settings):
    record = passing_record(CURRENT)
    row = next(a for a in record.attempts if a.course == code)
    row.term, row.status, row.origin = FALL, status, origin
    row.accepted = accepted
    row.original_course = "Private course detail"
    row.evidence = "Synthetic articulation evidence"
    return PlanRequest(
        record=record,
        settings={"start": FALL, "terms": 2, **settings},
        snapshot={
            "source": "Synthetic KSU schedule",
            "synthetic": True,
            "snapshot_date": "2026-12-17",
            "coverage": [{"subject": code.split()[0], "term": FALL, "complete": True}],
            "sections": [
                {
                    "term": FALL,
                    "crn": "K1",
                    "course": code,
                    "delivery": "asynchronous",
                    "status": "open",
                }
            ],
        },
    )


def checked(req):
    result = solve_plan(req, repairs=False)
    assert result.validated, (result.status, result.conflicts, result.diagnostic)
    assert check_plan(req, result.model_dump(mode="json")) == []
    return result


@pytest.mark.parametrize("status", ["planned", "in_progress"])
def test_external_study_is_a_conditional_load_without_a_ksu_section_or_residence(status):
    req = scenario(status=status)
    plan = checked(req)
    (row,) = plan.assignments
    assert row.attempt.origin == "transfer" and row.attempt.status == status
    assert row.crn is None and plan.weeks[0].sections == [] and plan.complete_weeks == []
    assert row.offering.state == "unknown" and not row.offering.complete
    assert not row.enrollment.qualified and row.enrollment.coverage == "unconfirmed"
    assert row.enrollment.source.source_id == "registration.2026-2027"
    assert "2.17" in row.enrollment.source.locator
    assert "transfer" in row.reason.lower()
    assert plan.loads == {FALL: 3, SPRING: 0}
    assert plan.audit.applied == 120 and plan.audit.resident == 117
    ledger = posted_gpa(projected_record(req, [row.attempt]).attempts)
    assert ledger.institutional.hours == ledger.cumulative.hours == 117
    assert any("transfer" in note.lower() and "time" in note.lower() for note in plan.assumptions)
    assert "Private course detail" not in str(plan.assumptions + row.warnings)
    assert next(m.value for m in plan.objectives if m.metric == "uncertain_courses") == 1
    assert next(m.value for m in plan.objectives if m.metric == "unlisted_sections") == 0
    report = explain(ExplainRequest(scenario=req, course=COURSE, action="why_not", term=FALL))
    assert report.enrollment == row.enrollment and report.offering == row.offering
    req.snapshot.sections[0].status = "closed"
    assert checked(req).finish == FALL


@pytest.mark.parametrize(
    "settings",
    [
        {"strict_terms": [FALL]},
        {"allow_unknown": False},
        {"pins": {COURSE: FALL}, "section_locks": {COURSE: "K1"}},
    ],
)
def test_no_ksu_section_or_assumed_offering_can_verify_a_transfer(settings):
    req = scenario(**settings, assume_offered=[{"course": COURSE, "term": FALL}])
    result = solve_plan(req, repairs=False)
    assert result.status == "incomplete" and not result.assignments
    assert any(COURSE in issue and "transfer" in issue.lower() for issue in result.conflicts)
    assert "Private course detail" not in str(result)


@pytest.mark.parametrize(
    "origin, accepted", [("transfer", None), ("transfer", False), ("exam", True), ("other", True)]
)
def test_pending_external_evidence_is_not_a_course_booking(origin, accepted):
    req = scenario(origin=origin, accepted=accepted)
    result = solve_plan(req, repairs=False)
    assert result.status == "incomplete" and not result.assignments
    assert any(COURSE in issue and origin in issue.lower() for issue in result.conflicts)
    assert "Private course detail" not in str(result)


def test_an_unposted_exam_does_not_get_a_default_letter_in_the_conditional_audit():
    req = scenario(origin="exam")
    row = next(a for a in req.record.attempts if a.course == COURSE)
    row.grade = None
    report = audit(req.record)
    assert report.posted.earned == report.conditional.earned == 117
    assert any("exam" in note.lower() for note in report.notes)


def test_prior_transfer_can_unlock_a_later_ksu_registration_but_never_a_concurrent_one():
    req = scenario("CS 3502")
    req.record.attempts = [a for a in req.record.attempts if a.course != "CS 4504"]
    plan = checked(req)
    assert plan.finish == SPRING
    transfer, local = plan.assignments
    assert local.attempt.course == "CS 4504"
    assert any(m.attempt_id == transfer.attempt.id for m in local.enrollment.matches)
    req.settings.deadline = FALL
    assert not solve_plan(req, repairs=False).validated


def test_a_transfer_does_not_require_a_ksu_companion_for_the_outside_institution():
    req = scenario("CSE 1321L")
    req.record.attempts = [a for a in req.record.attempts if a.course != "CSE 1321"]
    plan = checked(req)
    assert [(a.attempt.course, a.attempt.term) for a in plan.assignments] == [
        ("CSE 1321L", FALL),
        ("CSE 1321", SPRING),
    ]


def test_independent_checker_rejects_a_ksu_section_or_registration_claim_on_external_credit():
    req = scenario()
    plan = checked(req)
    local = checked(scenario(origin="KSU", accepted=None))
    for key in ["enrollment", "offering", "crn"]:
        data = plan.model_dump(mode="json")
        data["assignments"][0][key] = local.model_dump(mode="json")["assignments"][0][key]
        assert check_plan(req, data), key
    data = plan.model_dump(mode="json")
    data["weeks"] = local.model_dump(mode="json")["weeks"]
    assert check_plan(req, data)
    req.settings.strict_terms = [FALL]
    assert check_plan(req, plan.model_dump(mode="json"))


def test_an_earlier_in_progress_transfer_is_conditional_under_strict_future_sections():
    req = scenario(status="in_progress", strict_terms=[FALL])
    row = next(a for a in req.record.attempts if a.course == COURSE)
    row.term = "Summer 2030"
    plan = checked(req)
    assert plan.finish is None and not plan.assignments
    assert plan.audit.earned == 120 and plan.audit.resident == 117
    assert any("transfer" in note.lower() for note in plan.assumptions)


@pytest.mark.parametrize("origin", ["exam", "other"])
def test_projected_exam_or_other_credit_cannot_assume_a_passing_letter_from_a_gpa_override(origin):
    req = scenario(origin=origin)
    row = next(a for a in req.record.attempts if a.course == COURSE)
    result = compute_gpa(GpaRequest(projected=[row]))
    for view in [result.projected, result.all_a]:
        assert view.earned_hours == view.institutional.hours == view.cumulative.hours == 0
    assert any(origin in m and "pending" in m for m in result.notes)


def test_after_a_failing_transfer_only_the_ksu_retake_checks_ksu_enrollment():
    req = scenario(grades={COURSE: "F"})
    plan = checked(req)
    first, second = plan.assignments
    assert first.attempt.grade == "F" and not first.enrollment.qualified and first.crn is None
    assert second.attempt.grade == "B" and second.attempt.resident
    assert second.attempt.term == SPRING and second.enrollment.qualified
    assert plan.audit.applied == 120 and plan.audit.resident == 120


def test_a_confirmed_transfer_outside_the_registration_pool_can_contribute_to_free_credit():
    req = scenario("ARCH 1000")
    row = next(a for a in req.record.attempts if a.course == "ARCH 1000")
    row.course, row.credit_confirmed = "ZZZZ 1234", True
    req.record.allocation_pins[row.id] = "free"
    plan = checked(req)
    (item,) = plan.assignments
    assert item.requirements == ["free"] and not item.crn
    assert plan.audit.resident == 118 and plan.audit.earned == 120
    row.credit_confirmed = False
    plan = solve_plan(req, repairs=False)
    assert not plan.validated and "ZZZZ 1234" in str(plan.limits)


def test_projected_transfers_do_not_appear_as_posted_completions_in_compare():
    req = scenario(status="in_progress")
    row = next(a for a in req.record.attempts if a.course == COURSE)
    row.term = "Summer 2030"
    comparison = compare_catalogs(CatalogComparison(record=req.record, settings=req.settings))
    current = comparison.rows[-1]
    assert current.validated and current.applied == 117 and current.remaining_load == 0
    assert current.finish == "Projected with current courses"
    assert any("transfer credit" in q for q in current.questions)
    assert "Private course detail" not in str(current)
