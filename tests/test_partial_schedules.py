"""A partial listing is evidence only for what it actually contains."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import Section
from packages.planner.solve import solve_plan

FALL = "Fall 2030"
SENIOR = "CS 4850"
LECTURE = "CSE 1321"
LAB = "CSE 1321L"


def section(code=SENIOR, number="A", **fields):
    return Section(
        term=FALL, course=code, crn=number, delivery="asynchronous", **{"status": "open", **fields}
    )


def request(*sections, complete=False, **settings):
    record = passing_record("2026-2027")
    courses = {s.course for s in sections}
    if LECTURE in courses:
        courses.add(LAB)
    record.attempts = [a for a in record.attempts if a.course not in courses]
    return PlanRequest(
        record=record,
        settings={"start": FALL, "terms": 1, **settings},
        snapshot={
            "source": "Synthetic sections",
            "snapshot_date": "2026-12-17",
            "synthetic": True,
            "sections": sections,
            "coverage": [
                {"term": FALL, "subject": c.split()[0], "course": c, "complete": complete}
                for c in sorted(courses)
            ],
        },
    )


def solution(req):
    plan = solve_plan(req, repairs=False)
    assert plan.validated, (plan.status, plan.conflicts, plan.diagnostic)
    assert not check_plan(req, plan.model_dump(mode="json"))
    return plan


@pytest.mark.parametrize("status", ["full", "closed", "waitlisted", "permission"])
def test_partial_sections_can_only_supply_an_unconfirmed_alternative(status):
    req = request(section(status=status), terms=3)
    result = solution(req)
    assert result.finish == FALL
    row = result.assignments[0]
    assert row.offering.state == "unknown" and not row.crn and not result.complete_weeks
    assert "partial" in row.offering.detail.lower()
    req.settings.strict_terms = [FALL]
    req.settings.deadline = FALL
    assert solve_plan(req, repairs=False).status == "incomplete"
    req.settings.strict_terms = []
    req.settings.allow_unknown = False
    assert solve_plan(req, repairs=False).status == "incomplete"
    req.snapshot.coverage[0].complete = True
    assert solve_plan(req, repairs=False).status == "infeasible"


def test_partial_listing_preserves_real_section_and_section_lock():
    req = request(section(), section(number="B", status="full"))
    result = solution(req)
    assert result.assignments[0].crn == "A"
    assert result.complete_weeks == [FALL]
    req.settings.pins = {SENIOR: FALL}
    req.settings.section_locks = {SENIOR: "B"}
    assert solve_plan(req, repairs=False).status == "infeasible"
    for s in req.snapshot.sections:
        s.status = "canceled"
    assert solve_plan(req, repairs=False).status == "infeasible"


@pytest.mark.parametrize("external", [False, True])
def test_previous_projected_or_approved_lab_releases_link(external):
    req = request(section(LECTURE, links={LAB: ["B"]}), section(LAB, "B"), complete=True)
    if external:
        lab = Attempt(
            id="lab",
            course=LAB,
            term="Spring 2030",
            credits=1,
            grade="K",
            origin="exam",
            accepted=True,
            approved=True,
            evidence="Verified prerequisite",
        )
    else:
        lab = Attempt(id="lab", course=LAB, term="Spring 2030", credits=1, status="in_progress")
    req.record.attempts.append(lab)
    assert [a.crn for a in solution(req).assignments] == ["A"]


def test_rule_scoped_section_approval_survives_independent_replay():
    req = request(section(status="permission"), complete=True)
    approval = Approval(
        courses=[SENIOR],
        rule="registration.2026-27.CS4850",
        status="documented",
        evidence="Department",
        kind="permission",
    )
    req.record.approvals = [approval]
    assert solution(req).assignments[0].crn == "A"
    approval.rule = "registration.2026-27.CS3502"
    assert solve_plan(req, repairs=False).status == "infeasible"


@pytest.mark.parametrize("status", ["unknown", "permission"])
def test_open_lecture_and_conditional_non_waitlisted_lab(status):
    req = request(section(LECTURE), section(LAB, "B", status=status), complete=True)
    req.record.approvals = [
        Approval(courses=[LAB], kind="permission", status="documented", evidence="Verified")
    ]
    result = solution(req)
    assert len(result.assignments) == 2 and not result.complete_weeks
    req.snapshot.sections[-1].status = "waitlisted"
    req.settings.waitlist = True
    assert solve_plan(req, repairs=False).status == "infeasible"


def test_missing_fixed_course_is_explicitly_incomplete():
    req = request(section())
    req.record.attempts.append(
        Attempt(
            id="missing", grade="B", course="KSU 1101", term=FALL, credits=3, status="in_progress"
        )
    )
    plan = solve_plan(req, repairs=False)
    assert plan.status == "incomplete" and not plan.assignments
    assert "KSU 1101" in " ".join(plan.limits)


@pytest.mark.parametrize("status", ["unknown", "waitlisted", "permission"])
@pytest.mark.parametrize("swap", [False, True])
def test_evidence_tie_prefers_an_open_section_and_replays_the_evidence_cost(status, swap):
    listing = [section(number="A", status=status), section(number="B")]
    if swap:
        listing.reverse()
    req = request(*listing, waitlist=True, complete=True)
    req.record.approvals = [
        Approval(
            kind="permission", courses=[SENIOR], status="documented", evidence="Synthetic approval"
        )
    ]
    result = solution(req)
    assert result.assignments[0].crn == "B"
    stage = result.objectives[-2]
    assert stage.metric == "uncertain_courses" and stage.value == 0 and stage.proven
    req.settings.pins = {SENIOR: FALL}
    req.settings.section_locks = {SENIOR: "A"}
    locked = solution(req)
    assert locked.assignments[0].crn == "A"
    assert locked.objectives[-2].value == 1
    locked.objectives[-2].value = 0
    assert "Objective totals mismatch" in check_plan(req, locked.model_dump(mode="json"))


def test_partial_fallback_is_counted_once_as_an_uncertain_course():
    plan = solution(request(section(status="full")))
    assert plan.objectives[-2].metric == "uncertain_courses" and plan.objectives[-2].value == 1
    assert plan.assignments[0].offering.state == "unknown"


def test_evidence_tie_distinguishes_arranged_meetings_from_a_truly_asynchronous_section():
    unknown = section().model_copy(update={"delivery": "online", "arranged": True})
    req = request(unknown, section(number="B"), complete=True)
    assert solution(req).assignments[0].crn == "B"
    req.settings.pins = {SENIOR: FALL}
    req.settings.section_locks = {SENIOR: "A"}
    plan = solution(req)
    assert not plan.complete_weeks and plan.objectives[-2].value == 1
