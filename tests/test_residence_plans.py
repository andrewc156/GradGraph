"""Transferred credit and KSU instruction are independent requirements."""

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def transfer_record():
    r = passing_record("2026-2027")
    for a in r.attempts:
        if a.course != "CS 3305" and a.level >= 3000:
            a.origin = "transfer"
            a.accepted = True
        a.grade = "B"
    return r


def test_planner_can_find_a_resident_major_repeat_without_a_user_hint():
    record = transfer_record()
    request = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3})
    assert allocate(record).complete
    plan = solve_plan(request, repairs=False)
    assert plan.status == "optimal" and plan.validated
    assert plan.finish == "Fall 2030" and sum(plan.loads.values()) == 18
    assert not check_plan(request, plan.model_dump(mode="json"))
    check = next(c for c in plan.checks if c.id == "major_residence")
    assert check.state == "met" and check.detail.startswith("21 of 21")
    incoming = {r.course for r in record.attempts if r.origin == "transfer"}
    repeats = [item for item in plan.assignments if item.attempt.course in incoming]
    assert repeats and all("residence" in item.reason for item in repeats)
    assert any("transfer" in line.lower() for line in plan.assumptions)
    assert plan.audit.earned == 120 + sum(
        item.attempt.credits for item in plan.assignments if item not in repeats
    )


def transferred_concentration(**settings):
    r = passing_record("2026-2027", "data")
    for a in r.attempts:
        a.grade = "B"
        if a.level >= 3000:
            a.origin, a.accepted = "transfer", True
    return PlanRequest(record=r, settings={"start": "Fall 2030", "terms": 2, "cap": 12, **settings})


def test_concentration_assignments_can_change_residence_without_extra_credit():
    # Exclude the only new unpermissioned elective. The student can meet
    # the full 21-hour residence minimum without adding any earned hours.
    req = transferred_concentration(excluded=["CS 4722"])
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated
    assert sum(plan.loads.values()) == 21
    assert plan.finish == "Spring 2031"
    assert plan.audit.earned == plan.audit.applied == 120
    assert all("residence" in item.reason for item in plan.assignments)


def test_prefer_fewer_repeated_hours_for_the_same_deadline_cost_and_evidence():
    req = transferred_concentration()
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated
    assert plan.finish == "Spring 2031" and sum(plan.loads.values()) == 21
    assert plan.audit.earned == 123 and plan.audit.applied == 120
    new = [p for p in plan.assignments if "Repeat" not in p.reason]
    assert [p.attempt.course for p in new] == ["CS 4722"]
    assert "electives.data" in new[0].requirements
    assert plan.objectives[-1].metric == "repeated_hours"
    assert plan.objectives[-1].value == plan.objectives[-1].bound == 18
    assert not check_plan(req, plan.model_dump(mode="json"))
    plan.objectives[-1].value = 0
    assert "Objective totals mismatch" in check_plan(req, plan.model_dump(mode="json"))


def test_same_finish_with_fewer_repeats_cannot_displace_a_verified_section():
    # With full coverage for 4524 and an equally early assumed 4722, prefer evidence.
    req = transferred_concentration()
    req.snapshot = PlanRequest.model_validate(
        req.model_dump()
        | {
            "snapshot": {
                "source": "Synthetic residence schedule",
                "synthetic": True,
                "snapshot_date": "2026-12-18",
                "sections": [
                    {
                        "course": "CS 4524",
                        "term": term,
                        "status": "open",
                        "delivery": "asynchronous",
                        "crn": "A",
                    }
                    for term in req.settings.calendar
                ],
            }
        }
    ).snapshot
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated
    assert plan.finish == "Spring 2031" and sum(plan.loads.values()) == 21
    assert plan.objectives[-1].metric == "repeated_hours" and plan.objectives[-1].value == 21
    assert any(p.attempt.course == "CS 4524" and p.crn == "A" for p in plan.assignments)


def test_automatic_repeats_respect_attempt_pins():
    record = transfer_record()
    posted = allocate(record)
    record.allocation_pins = {
        unit.attempt_id: p.rule.id
        for p in posted.progress
        if not p.rule.donor
        for unit in p.evidence
        if p.rule.group in {"major", "electives"}
    }
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 2})
    result = solve_plan(req, repairs=False)
    assert result.status == "infeasible" and not result.validated


def test_retaking_sufficient_transfer_credit_is_unnecessary_after_residence_is_met():
    record = passing_record("2026-2027")
    for a in record.attempts:
        a.grade = "B"
        if a.course == "CS 3502":
            a.origin, a.accepted = "transfer", True
    request = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(request, repairs=False)
    assert plan.status == "optimal" and plan.validated and not plan.assignments


def test_a_transferred_course_cannot_be_repeated_as_filler_by_reusing_its_slot():
    record = passing_record("2026-2027")
    transfer = next(a for a in record.attempts if a.course == "CS 3502")
    transfer.origin, transfer.accepted, transfer.grade = "transfer", True, "B"
    request = PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 1, "requested": ["CS 3502"]}
    )
    plan = solve_plan(request, repairs=False)
    assert plan.validated and plan.assignments[0].requirements == ["major.CS3502"]
    request.settings.requested = []
    assert "Unexplained extra enrollment" in check_plan(request, plan.model_dump(mode="json"))


def test_higher_prior_external_grade_cannot_silently_decide_residence():
    r = passing_record("2026-2027")
    for a in r.attempts:
        a.origin, a.accepted, a.grade = "transfer", True, "A"
    req = PlanRequest(record=r, settings={"start": "Fall 2030", "terms": 4})
    unresolved = solve_plan(req, repairs=False)
    assert unresolved.status == "incomplete" and not unresolved.validated
    assert any("higher external credit" in note for note in unresolved.limits)
    req.settings.grade = "A"
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated
    assert sum(plan.loads.values()) == plan.audit.resident == 30
    assert not any("higher external credit" in note for note in plan.limits)
