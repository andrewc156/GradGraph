"""A waiver changes how many flexible hours remain. It never creates a unit of credit."""

from itertools import combinations_with_replacement

import pytest
from pydantic import ValidationError

from fixtures.transcripts import CASES, passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.audit_types import AuditRequest
from packages.planner.catalog import CURRENT, catalog
from packages.planner.credits import requirements
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def waive(rule):
    return Approval(kind="waiver", rule=rule, status="documented", evidence="Synthetic decision")


@pytest.mark.parametrize("year", CASES)
def test_two_ordinary_three_credit_courses_cover_five_free_hours_and_one_replacement(year):
    req = passing_record(year)
    architecture = next(row for row in req.attempts if row.course == "ARCH 1000")
    req.attempts.remove(architecture)
    req.attempts.append(
        Attempt(id="hist", course="HIST 3304", term="Fall 2019", grade="A", credits=3)
    )
    req.approvals = [waive("carry.science")]
    view = allocate(req)
    assert view.complete and view.validated
    assert view.applied == 120 and view.earned == 121
    rules = {p.rule.id: p for p in view.progress}
    science = rules["core.science"]
    assert science.applied == 7 and science.state == "met"
    if year < "2025-2026":
        assert len(science.evidence) == 4
    assert all(x.course.startswith("BIOL ") for x in science.evidence)
    free = rules["free"]
    assert sorted(x.hours for x in free.evidence) == [3, 3]
    assert free.rule.waiver_hours == {"carry.science": 1}
    assert sum(u.hours for u in view.unused) == 1
    sub = PlanRequest(record=req, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(sub, repairs=False)
    assert plan.validated and plan.status == "optimal" and not plan.assignments
    assert not check_plan(sub, plan.model_dump(mode="json"))
    free.rule.waiver_hours = {"carry.math": 1}
    assert check_audit(req, view.model_dump(mode="json"))


@pytest.mark.parametrize(
    "waivers",
    [
        {},
        {"carry.science": 1},
        {"major.CS4850": 3},
        {"carry.science": 1, "major.CS4850": 3},
        {"free": 5},
        {"free": 5, "major.CS4850": 3},
    ],
)
def test_waiving_another_requirement_never_fragments_flexible_credit(waivers):
    goal = 5 + sum(v for k, v in waivers.items() if k != "free")
    for size in range(1, 4):
        for hours in combinations_with_replacement(range(1, 5), size):
            record = AuditRequest(
                attempts=[
                    Attempt(
                        id="t" + str(n),
                        course=f"XTRA {2200 + n}",
                        term="Fall 2026",
                        credits=h,
                        grade="D",
                        credit_confirmed=True,
                        evidence="Synthetic posted amount",
                    )
                    for n, h in enumerate(hours)
                ],
                approvals=[waive(key) for key in waivers],
            )
            view = allocate(record)
            assert view.validated and view.applied == min(sum(hours), goal), (hours, waivers)
            assert view.earned == sum(hours)
            used = [u.attempt_id for p in view.progress for u in p.evidence]
            assert len(set(used)) == len(used)
            assert sum(p.rule.hours for p in view.progress if p.state != "waived") == 120
            assert sum(p.applied for p in view.progress if p.state == "waived") == 0
            assert sum(u.hours for u in view.unused) + view.applied == view.earned


def test_waivers_are_scoped_and_the_published_distribution_is_immutable():
    decision = waive("major.CS4850").model_copy(
        update={"start": "Spring 2027", "until": "Summer 2027", "catalog_year": CURRENT}
    )
    for year, term, amount in [
        (CURRENT, "Fall 2026", 5),
        (CURRENT, "Spring 2027", 8),
        (CURRENT, "Fall 2027", 5),
        ("2025-2026", "Spring 2027", 5),
    ]:
        req = AuditRequest(year=year, as_of=term, approvals=[decision])
        rules = requirements(req, catalog(year))
        assert next(r.hours for r in rules if r.id == "free") == amount
        published = next(r for r in catalog(year).rules if r.id == "free")
        assert published.hours == 5 and not published.waiver_hours


def test_even_waiving_every_eligible_course_keeps_the_program_minimum():
    req = AuditRequest(approvals=[waive(r.id) for r in catalog(CURRENT).requirements("general")])
    view = allocate(req)
    remaining = [p for p in view.progress if p.state != "waived"]
    assert len(remaining) == 1 and remaining[0].rule.hours == 120
    assert all(p.missing == 0 for p in view.progress if p.state == "waived")
    assert view.validated and view.applied == view.earned == 0 and view.remaining == 120
    assert not view.complete


@pytest.mark.parametrize("key", ["minimum.major.CS4850", "minimum.total", "minimum.free"])
def test_degree_minimum_is_not_itself_a_waivable_rule(key):
    with pytest.raises(ValidationError, match="120"):
        waive(key)
