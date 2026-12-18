"""A section can add a component requirement beyond the general course entry."""

from dataclasses import replace

import pytest
from ortools.sat.python import cp_model

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.domain import domain
from packages.planner.explain import ExplainRequest, explain
from packages.planner.model import PlanningModel
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

LECTURE, LAB = "CSE 1101", "CSE 1101L"
TERM = "Fall 2030"


def combined(*, reverse=False, omit=False, complete=True, full_degree=False, **settings):
    record = passing_record(CURRENT)
    record.allocation_pins = {"PSYC1101": "free"}
    if full_degree:
        record.allocation_pins["ARCH1000"] = "free"
    else:
        record.attempts = [a for a in record.attempts if a.course != "ARCH 1000"]
    same = {"term": TERM, "status": "open", "delivery": "asynchronous"}
    sections = [dict(same, crn="A", course=LECTURE, links={LAB: ["B"]})]
    if not omit:
        sections.append(dict(same, crn="B", course=LAB, links={LECTURE: ["A"]} if reverse else {}))
    return PlanRequest(
        record=record,
        settings={"start": TERM, "terms": 1, "strict_terms": [TERM], **settings},
        snapshot={
            "source": "Synthetic registration bundle",
            "synthetic": True,
            "snapshot_date": "2026-12-17",
            "coverage": [{"term": TERM, "subject": "CSE", "complete": complete}],
            "sections": sections,
        },
    )


def checked(req):
    plan = solve_plan(req, repairs=False)
    assert plan.validated, (plan.status, plan.diagnostic, plan.conflicts)
    assert check_plan(req, plan.model_dump(mode="json")) == []
    return plan


@pytest.mark.parametrize("reverse", [True, False])
def test_specific_section_can_require_an_additional_lab_and_extra_credit(reverse):
    req = combined(reverse=reverse)
    plan = checked(req)
    assert plan.loads == {TERM: 3}
    lecture, lab = plan.assignments
    assert lecture.crn == "A" and lecture.requirements == ["free"]
    assert lab.crn == "B" and lab.requirements == []
    assert "Linked section for CSE 1101" in lab.reason
    assert plan.audit.earned == 121 and plan.audit.applied == 120
    req.settings.cap = 2
    assert not solve_plan(req, repairs=False).validated


def test_independent_checker_needs_the_actual_link_to_keep_a_redundant_lab():
    req = combined()
    plan = checked(req)
    req.snapshot.sections[0].links = {}
    payload = plan.model_dump(mode="json")
    payload["weeks"][0]["sections"][0]["links"] = {}
    assert "Unexplained extra enrollment" in check_plan(req, payload)
    new = checked(req)
    assert [p.crn for p in new.assignments] == ["A"]


def test_two_reciprocal_links_cannot_start_a_pair_that_nobody_needs():
    req = combined(reverse=True, full_degree=True)
    data = domain(req)
    options = [o for o in data.options if o.code in {LECTURE, LAB}]
    instance = PlanningModel(req, replace(data, options=options))
    instance.model.add(sum(instance.selected.values()) >= 1)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    assert solver.solve(instance.model) == cp_model.INFEASIBLE
    req.settings.requested = [LECTURE]
    assert {p.crn for p in checked(req).assignments} == {"A", "B"}


@pytest.mark.parametrize("already_passed", [False, True])
def test_passed_or_excused_link_does_not_authorize_an_extra_lab(already_passed):
    req = combined()
    if already_passed:
        req.record.attempts.append(
            Attempt(id="old", term="Spring 2030", course=LAB, credits=1, grade="A")
        )
    else:
        req.record.approvals = [
            Approval(kind="pairing", courses=[LECTURE], status="documented", evidence="Synthetic")
        ]
    assert [p.crn for p in checked(req).assignments] == ["A"]


def test_missing_component_in_a_partial_listing_requires_evidence():
    req = combined(omit=True, complete=False, pins={LECTURE: TERM}, section_locks={LECTURE: "A"})
    plan = solve_plan(req, repairs=False)
    assert plan.status == "incomplete" and not plan.validated
    assert any(LAB in note and "link" in note.lower() for note in plan.limits)
    report = explain(ExplainRequest(scenario=req, action="why_not", course=LECTURE, term=TERM))
    assert any(LAB in issue and "link" in issue.lower() for issue in report.issues)


def test_a_standalone_component_can_be_required_earlier_when_the_credit_will_be_earned():
    earlier = "Summer 2030"
    req = combined(start=earlier, terms=2, pins={LECTURE: TERM}, strict_terms=[earlier, TERM])
    req.snapshot.sections[1].term = earlier
    plan = checked(req)
    assert plan.loads == {earlier: 1, TERM: 2}
    assert "Linked section for CSE 1101" in plan.assignments[0].reason
    req.settings.grades[LAB] = "D"
    assert not solve_plan(req, repairs=False).validated


def test_a_complete_schedule_without_the_linked_crn_blocks_the_locked_section():
    req = combined(omit=True, pins={LECTURE: TERM}, section_locks={LECTURE: "A"})
    plan = solve_plan(req, repairs=False)
    assert plan.status == "infeasible" and not plan.assignments
    report = explain(ExplainRequest(scenario=req, action="why_not", course=LECTURE, term=TERM))
    assert any("no linked CSE 1101L" in issue for issue in report.issues)


def test_one_unavailable_linked_crn_cannot_be_replaced_by_a_different_lab():
    req = combined(pins={LECTURE: TERM}, section_locks={LECTURE: "A"})
    req.snapshot.sections[1].status = "closed"
    req.snapshot.sections.append(
        req.snapshot.sections[1].model_copy(update={"status": "open", "crn": "C"})
    )
    assert not solve_plan(req, repairs=False).validated
    report = explain(ExplainRequest(scenario=req, action="why_not", course=LECTURE, term=TERM))
    assert any("CSE 1101L" in issue and "closed" in issue for issue in report.issues)
    req.snapshot.sections[0].links[LAB].append("C")
    assert [a.crn for a in checked(req).assignments] == ["A", "C"]


@pytest.mark.parametrize(
    ("state", "message"),
    [
        ("permission", "permission"),
        ("waitlisted", "waitlist"),
        ("full", "full"),
        ("unknown", "verified timing"),
    ],
)
def test_explain_reports_an_unusable_companion_with_its_own_status(state, message):
    req = combined(pins={LECTURE: TERM}, section_locks={LECTURE: "A"})
    req.snapshot.sections[1].status = state
    if state == "permission":
        req.settings.strict_terms = []
    report = explain(ExplainRequest(scenario=req, action="why_not", course=LECTURE, term=TERM))
    assert any(f"{LAB} section (B" in issue and message in issue for issue in report.issues)
    assert not report.result or not report.result.validated


def test_one_missing_link_in_a_partial_listing_can_resolve_a_closed_link():
    req = combined(pins={LECTURE: TERM}, section_locks={LECTURE: "A"}, complete=False)
    req.snapshot.sections[1].status = "closed"
    req.snapshot.sections[0].links[LAB].append("C")
    plan = solve_plan(req, repairs=False)
    assert plan.status == "incomplete"
    report = explain(ExplainRequest(scenario=req, action="why_not", course=LECTURE, term=TERM))
    assert any(LAB in issue and "partial" in issue for issue in report.issues)
    req.snapshot.sections.append(
        req.snapshot.sections[1].model_copy(update={"status": "open", "crn": "C"})
    )
    assert [a.crn for a in checked(req).assignments] == ["A", "C"]
