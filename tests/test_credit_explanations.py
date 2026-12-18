"""A satisfied prerequisite does not ensure that the plan can add a new attempt."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.explain import ExplainRequest, explain
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TERM = "Fall 2030"


def scenario(course=None, grade="A", hours=3, **fields):
    record = passing_record(CURRENT)
    if course:
        record.attempts.append(
            Attempt(
                id="earlier", course=course, grade=grade, term="Fall 2029", credits=hours, **fields
            )
        )
    return PlanRequest(record=record, settings={"start": TERM, "terms": 2})


def assess(request, course):
    return explain(ExplainRequest(scenario=request, course=course, term=TERM, action="why_not"))


@pytest.mark.parametrize("grade", ["I", "IP", "NR"])
def test_pending_posting_blocks_a_new_attempt_but_does_not_erase_prerequisite_evidence(grade):
    course = "CS 4523"
    req = scenario(course, grade)
    observed = assess(req, course)
    assert observed.enrollment.qualified
    assert any(f"{grade} in {course}" in msg for msg in observed.issues)
    assert any(s.source_id == f"grading.{CURRENT}" for s in observed.enrollment.supplemental)
    req.settings.pins = {course: TERM}
    result = solve_plan(req, repairs=False)
    assert result.status == "incomplete"
    assert set(observed.issues) & set(result.limits)


@pytest.mark.parametrize(
    "posted,hours,course,version",
    [
        ("PHYS 2211", 3, "PHYS 1111", "physics"),
        ("PHYS 1111L", 1, "PHYS 2211", "physics"),
        (None, 0, "MATH 1179", "calculus"),
    ],
)
def test_cite_retained_credit_for_both_inspection_and_forced_placement(
    posted, hours, course, version
):
    req = scenario(posted, hours=hours)
    observed = assess(req, course)
    assert observed.enrollment.qualified
    retained = posted or "MATH 1190"
    assert any(retained in msg and course in msg for msg in observed.issues)
    assert any(
        s.source_id == f"duplicate_{version}.{CURRENT}" for s in observed.enrollment.supplemental
    )
    req.settings.pins = {course: TERM}
    result = solve_plan(req, repairs=False)
    assert result.status == "infeasible"
    assert set(observed.issues) & set(result.conflicts)


@pytest.mark.parametrize("fields", [{"grade": "F"}, {"origin": "transfer", "accepted": False}])
def test_unearned_physics_does_not_exclude_a_new_attempt(fields):
    req = scenario("PHYS 2211", **fields)
    report = assess(req, "PHYS 1111")
    assert report.enrollment.qualified and not report.issues
    req.settings.pins = {"PHYS 1111": TERM}
    assert solve_plan(req, repairs=False).validated


def test_a_planned_alternative_can_move_while_retained_credit_stays_fixed():
    req = scenario()
    req.settings.requested = ["PHYS 2211"]
    result = assess(req, "PHYS 1111")
    assert any("planned credit for PHYS 2211" in msg for msg in result.issues)
    assert not any("retained credit" in msg for msg in result.issues)


@pytest.mark.parametrize(
    "code,page", [("BIOL 1011K", 746), ("BIOL 1012K", 746), ("ENVS 2202", 1003)]
)
def test_same_year_page_for_an_excluded_stem_course(code, page):
    report = assess(scenario(), code)
    assert not report.enrollment.qualified
    assert report.enrollment.source.edition == CURRENT
    assert report.enrollment.source.url.endswith(f"#page={page}")
    assert any("STEM" in msg and code in msg for msg in report.issues)
