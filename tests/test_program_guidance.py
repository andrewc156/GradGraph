"""Program recommendations cannot change accepted core credit or silently constrain planning."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CoreGuidance, Edition, catalog
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

YEARS = ["2025-2026", "2026-2027"]
SCIENCE = {
    "BIOL 1107",
    "BIOL 1108",
    "CHEM 1211",
    "CHEM 1212",
    "PHYS 1111",
    "PHYS 1112",
    "PHYS 2211",
    "PHYS 2212",
}


def remove_second_lab(year):
    record = passing_record(year)
    record.attempts = [a for a in record.attempts if a.course not in {"BIOL 1108", "BIOL 1108L"}]
    return record


def alternative(code="GEOG 1112K", **kwargs):
    return Attempt(
        id=code.replace(" ", ""),
        term="Fall 2026",
        course=code,
        credits=1 if code.endswith("L") else 4,
        grade="A",
        **kwargs,
    )


def solve(record, **preferences):
    req = PlanRequest(
        record=record,
        settings={"start": "Fall 2030", "terms": 1, "cap": 4, **preferences},
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.status == "optimal", (plan.status, plan.diagnostic)
    assert not check_plan(req, plan.model_dump(mode="json"))
    penalty = next(s.value for s in plan.objectives if s.metric == "preference_cost")
    return req, plan, penalty


@pytest.mark.parametrize("year", YEARS)
def test_recommended_sciences_and_math_link_to_their_program_edition(year):
    rules = {r.id: r for r in catalog(year).rules}
    recommended = {key for key, rule in rules.items() if rule.guidance}
    assert recommended == {"core.math", "core.applied", "core.science"}
    science = rules["core.science"].guidance
    assert science.source_id == "degree." + year and science.choose == 2
    assert {tuple(g) for g in science.groups} == {(c, c + "L") for c in SCIENCE}
    assert rules["core.math"].guidance.groups == [["MATH 1113"], ["MATH 1190"]]
    assert rules["core.applied"].guidance.groups == [["MATH 1179"], ["MATH 1190"], ["MATH 2202"]]
    assert not audit(passing_record(year)).posted.guidance


@pytest.mark.parametrize("year", YEARS)
def test_an_earned_alternative_fulfills_the_core_and_never_forces_a_retake(year):
    record = remove_second_lab(year)
    record.attempts.append(alternative())
    view = audit(record).posted
    assert view.validated and view.complete and view.applied == 120
    (note,) = view.guidance
    assert note.rule_id == "core.science"
    assert note.courses == ["BIOL 1107", "BIOL 1107L", "GEOG 1112K"]
    assert note.source_id == "degree." + year
    assert check_audit(record, view.model_dump(mode="json", exclude={"guidance"}))
    _, plan, cost = solve(record, prefer_program=True)
    assert not plan.assignments and cost == 0 and plan.audit.guidance == [note]


@pytest.mark.parametrize("year", YEARS)
def test_advice_can_break_a_tie_without_delaying_the_degree(year):
    record = remove_second_lab(year)
    _, general, neutral = solve(record)
    _, preferred, cost = solve(record, prefer_program=True)
    assert not cost and not neutral
    assert preferred.finish == general.finish == "Fall 2030"
    assert preferred.loads == general.loads == {"Fall 2030": 4}
    assert len(general.assignments) == 1 and len(general.audit.guidance) == 1
    assert not preferred.audit.guidance
    codes = {a.attempt.course for a in preferred.assignments}
    assert any(codes == {course, course + "L"} for course in SCIENCE)
    assert any("carry.science" in a.requirements for a in preferred.assignments)


def test_a_course_pin_wins_over_a_soft_preference_and_the_score_replays():
    req, plan, cost = solve(
        remove_second_lab(YEARS[-1]), prefer_program=True, pins={"GEOG 1112K": "Fall 2030"}
    )
    assert cost == 1 and plan.audit.guidance
    broken = plan.model_dump(mode="json")
    penalty = next(m for m in broken["objectives"] if m["metric"] == "preference_cost")
    penalty.update(value=0, bound=0)
    assert "Objective totals mismatch" in check_plan(req, broken)
    broken = plan.model_dump(mode="json")
    broken["audit"]["guidance"][0]["courses"] = ["PHYS 2212"]
    assert any("guidance" in issue for issue in check_plan(req, broken))


def test_a_fixed_enrollment_does_not_cost_a_preference_point():
    record = remove_second_lab(YEARS[-1])
    row = alternative(status="in_progress")
    row.term = "Fall 2030"
    record.attempts.append(row)
    _, plan, penalty = solve(record, prefer_program=True)
    assert not penalty and plan.audit.guidance


def test_three_additional_labs_do_not_form_a_second_recommended_pair():
    record = remove_second_lab(YEARS[-1])
    record.attempts.extend(alternative(c) for c in ["PHYS 1111L", "BIOL 1108L", "CHEM 1211L"])
    view = audit(record).posted
    assert next(s.state for s in view.progress if s.rule.id == "core.science") == "met"
    assert not view.complete and any(a.rule_id == "core.science" for a in view.guidance)


def test_a_broader_math_course_cannot_leak_into_an_earlier_edition():
    for year in ["2024-2025", *YEARS]:
        record = passing_record(year)
        row = next(r for r in record.attempts if r.course == "MATH 1113")
        row.course = "MATH 1111"
        view = audit(record).posted
        assert view.complete == (year in YEARS)
        assert any(a.rule_id == "core.math" for a in view.guidance) == (year in YEARS)


def test_advice_cannot_introduce_an_unlisted_course_or_duplicate_a_group():
    data = catalog(YEARS[-1]).model_dump(mode="json")
    rule = next(row for row in data["rules"] if row["id"] == "core.math")
    rule["guidance"]["source_id"] = "degree.2025-2026"
    with pytest.raises(ValidationError, match="Missing reference for core.math"):
        Edition.model_validate(data)
    rule["guidance"]["source_id"] = "degree.2026-2027"
    rule["guidance"]["groups"][0] = ["MATH 2202"]
    with pytest.raises(ValidationError, match="eligible core courses"):
        Edition.model_validate(data)
    rule["guidance"]["groups"][0] = ["MATH 1190"]
    with pytest.raises(ValidationError, match="recommended groups"):
        CoreGuidance.model_validate(rule["guidance"])


def test_the_change_report_distinguishes_recommendations_and_core_eligibility():
    from packages.planner.history import difference

    changes = difference(catalog("2024-2025"), catalog(YEARS[0])).changes
    science = {item.kind: item for item in changes if item.rule_id == "core.science"}
    assert "BSCS recommends 2" in science["rule"].after
    assert "PHYS 1111 + PHYS 1111L" in science["rule"].after
    assert "GEOG 1112K" in science["candidates"].after


def test_2024_source_difference_is_visible_on_the_affected_requirement():
    req = passing_record("2024-2025")
    next(a for a in req.attempts if a.course == "MATH 1113").course = "MATH 1111"
    result = audit(req)
    item = next(p for p in result.posted.progress if p.rule.id == "core.math")
    assert item.state == "review" and not result.posted.complete
    assert any("quantitative skills" in issue for issue in item.issues)
    assert any(
        s.source_id == "live.2024-2025" and s.review_state == "conflict" for s in result.sources
    )
    assert any("should" in note and "must" in note for note in result.notes)


def test_2024_eight_hour_science_table_is_distinct_from_the_table_for_other_majors():
    req = remove_second_lab("2024-2025")
    req.attempts.append(alternative())
    result = audit(req)
    item = next(p for p in result.posted.progress if p.rule.id == "core.science")
    assert item.state == "unmet" and not result.posted.complete
    assert not any(a.course == "GEOG 1112K" for a in item.evidence)
    assert any(s.source_id == "live.core.2024-2025" and "two" in s.finding for s in result.sources)


@pytest.mark.parametrize("course", ["MATH 1160", "STAT 1401", "DATA 1501"])
def test_2024_online_applied_math_alternatives_are_reviewed_without_creating_a_carryover(course):
    req = passing_record("2024-2025")
    attempt = next(a for a in req.attempts if a.course == "MATH 1190")
    attempt.course = course
    attempt.credits = 3
    req.allocation_pins = {"MATH2202": "field.MATH2202"}
    result = audit(req)
    item = next(p for p in result.posted.progress if p.rule.id == "core.applied")
    assert item.state == "review" and not result.posted.complete
    assert any("three-hour course produces no carryover" in issue for issue in item.issues)
