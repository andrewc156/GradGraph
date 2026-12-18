"""Registration §2.5 and grading §3.2 apply even on otherwise complete ledgers."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.audit_check import check_audit
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def example():
    r = passing_record("2026-2027")
    return r, next(a for a in r.attempts if a.course == "CS 4850")


@pytest.mark.parametrize("level", [1, 2, 3, 4])
def test_degree_substitution_respects_a_single_level_step(level):
    r, project = example()
    project.course = f"TEST {level}010"
    r.approvals = [
        Approval(
            kind="degree",
            courses=[project.course],
            substitutes_for=["CS 4850"],
            status="documented",
            evidence="Synthetic letter",
        )
    ]
    view = audit(r).posted
    assert view.validated and view.complete == (level >= 3)
    if level < 3:
        assert any("2.5" in note and "CS 4850" in note for note in view.review)
        assert not any(a.applied_as == "CS 4850" for item in view.progress for a in item.evidence)
    assert not check_audit(r, view.model_dump(mode="json"))


def test_reverse_substitution_is_also_subject_to_the_level_limit():
    r, _ = example()
    row = next(a for a in r.attempts if a.course == "ENGL 1101")
    row.course = "TEST 3101"
    r.approvals = [
        Approval(
            kind="degree",
            courses=[row.course],
            substitutes_for=["ENGL 1101"],
            status="documented",
            evidence="Synthetic letter",
        )
    ]
    assert not audit(r).posted.complete


@pytest.mark.parametrize("grade", ["I", "IP", "NR"])
def test_planner_does_not_auto_resolve_pending_grades_by_reenrollment(grade):
    r, project = example()
    project.grade = grade
    result = audit(r)
    slot = next(p for p in result.posted.progress if p.rule.id == "major.CS4850")
    assert slot.state == "review"
    assert any("resolve" in note.lower() for note in slot.issues)
    req = PlanRequest(record=r, settings={"start": "Fall 2030", "terms": 2})
    plan = solve_plan(req, repairs=False)
    assert plan.status == "incomplete" and not plan.validated and not plan.assignments
    assert any("CS 4850" in note and grade in note for note in plan.limits)
    project.grade = "F"
    retry = solve_plan(req, repairs=False)
    assert retry.validated and retry.finish == "Fall 2030"
    project.grade = grade
    assert check_plan(req, retry.model_dump(mode="json"))


def test_pending_nonessential_course_stays_in_the_graduation_check():
    r, project = example()
    r.attempts.append(project.model_copy(update={"course": "CS 4270", "id": "other", "grade": "I"}))
    req = PlanRequest(record=r, settings={"start": "Fall 2030", "terms": 2})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not plan.assignments
    pending = next(c for c in plan.checks if c.id == "pending_grades")
    assert pending.state == "unmet" and "CS 4270" in pending.detail


@pytest.mark.parametrize("level,allowed", [(1, False), (2, True), (3, True), (4, True)])
def test_coursework_offered_in_place_of_a_prerequisite_obeys_the_level_boundary(level, allowed):
    from packages.planner.enrollment import enrollment_check

    r, project = example()
    r.attempts.remove(project)
    prior = next(row for row in r.attempts if row.course == "CS 3502")
    prior.course = f"TEST {level}023"
    r.approvals = [
        Approval(
            kind=kind,
            courses=[prior.course],
            substitutes_for=["CS 3502"],
            rule=scope,
            status="documented",
            evidence="Synthetic course substitution",
        )
        for kind, scope in (("prerequisite", "CS 4850"), ("degree", "major.CS3502"))
    ]
    evidence = enrollment_check("CS 4850", "Fall 2030", r.attempts, r.approvals)
    assert evidence.qualified == allowed
    if not allowed:
        assert "2.5" in " ".join(evidence.notes)
        assert "TEST 1023" in " ".join(evidence.notes)
    req = PlanRequest(record=r, settings={"start": "Fall 2030", "terms": 1})
    result = solve_plan(req, repairs=False)
    assert result.validated == allowed
