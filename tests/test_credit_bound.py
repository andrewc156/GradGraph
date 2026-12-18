"""Workload bounds need separate evidence for earned credit and fixed workload."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def waiver(rule):
    return Approval(kind="waiver", status="documented", rule=rule, evidence="Synthetic decision")


@pytest.mark.parametrize(
    "year,branch,missing,cap,loads",
    [
        (
            "2022-2023",
            "general",
            {
                "POLS 1101",
                "CS 3503",
                "BIOL 1108",
                "CS 4306",
                "GEOG 1101",
                "ARCH 1000",
                "CS 4412",
                "SWE 3643",
            },
            9,
            [8, 8, 8],
        ),
        (
            "2019-2020",
            "general",
            {
                "HIST 2111",
                "CS 3305",
                "BIOL 1108",
                "TCOM 2010",
                "CS 4306",
                "MATH 3260",
                "GEOG 1101",
                "CS 4265",
            },
            18,
            [12, 13],
        ),
        (
            "2023-2024",
            "data",
            {"CSE 1321", "CS 4306", "CSE 3801", "CS 4504", "PSYC 1101", "ARCH 1000"},
            9,
            [8, 9],
        ),
    ],
)
def test_the_eighth_science_hour_cannot_be_moved_to_a_waiver_replacement(
    year, branch, missing, cap, loads
):
    record = passing_record(year, branch)
    record.attempts = [a for a in record.attempts if a.course not in missing]
    record.approvals.append(waiver("carry.science"))
    # Two four-hour sciences still take eight hours in these editions.
    # Waiving the surplus use leaves seven applied and one replacement hour.
    assert sum(r.credits for r in record.attempts) + sum(loads) == 121
    settings = {"start": "Fall 2030", "cap": cap, "terms": 5, "time_limit": 10}
    if branch == "data":
        settings.update(
            terms=2, deadline="Spring 2031", objective="balanced", minimum=6, summer=False
        )
    req = PlanRequest(record=record, settings=settings)
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not check_plan(req, plan.model_dump(mode="json"))
    assert sorted(h for h in plan.loads.values() if h) == loads
    assert plan.audit.earned == 121 and plan.audit.applied == 120
    for metric, target in {
        "finish": len(loads),
        "enrolled_hours": sum(loads),
        "peak": max(loads),
    }.items():
        stage = next(s for s in plan.objectives if s.metric == metric)
        assert stage.proven and stage.bound == stage.value == target
    rules = {item.rule.id: item for item in plan.audit.progress}
    assert rules["carry.science"].state == "waived"
    assert rules["core.science"].applied == 7
    assert rules["free"].applied == 6 and rules["free"].rule.waiver_hours == {"carry.science": 1}


def test_major_residency_can_require_new_enrollment_even_at_120_earned():
    record = passing_record("2019-2020")
    external = {
        "CS 3305",
        "CS 3503",
        "CS 3305L",
        "CS 3503L",
        "CS 3502",
        "CS 3410",
        "CS 4306",
        "MATH 3332",
        "CSE 3801",
        "CS 4504",
        "CS 4308",
        "CS 4412",
        "SWE 3633",
        "SWE 3643",
        "CS 4850",
        "CS 4265",
    }
    for row in record.attempts:
        if row.course in external:
            row.origin, row.accepted = "transfer", True
    record.approvals.append(waiver("major.CS4850"))
    req = PlanRequest(
        record=record,
        settings={"start": "Fall 2030", "cap": 9, "minimum": 3, "terms": 4, "time_limit": 10},
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not check_plan(req, plan.model_dump(mode="json"))
    assert sum(r.credits for r in record.attempts) == 120
    assert plan.finish == "Spring 2031" and max(plan.loads.values()) == 9
    hours = next(stage for stage in plan.objectives if stage.metric == "enrolled_hours")
    assert hours.proven and hours.bound == hours.value == 18
    assert next(c for c in plan.checks if c.id == "major_residence").state == "met"
