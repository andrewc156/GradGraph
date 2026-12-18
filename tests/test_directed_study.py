"""Directed study limits apply to counted credit, independently of a four-digit suffix."""

from itertools import product

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate, audit
from packages.planner.audit_check import check_audit
from packages.planner.audit_types import AuditRequest
from packages.planner.catalog import CURRENT
from packages.planner.directory import course_directory, directed_study
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def posted(code, amount=3, term="Fall 2028"):
    return Attempt(id=code.replace(" ", ""), course=code, term=term, credits=amount, grade="A")


def near(*new):
    record = passing_record(CURRENT)
    record.attempts = [
        r for r in record.attempts if r.course not in {"ARCH 1000", "PSYC 1101"}
    ] + list(new)
    return record


def free(audit):
    return next(item for item in audit.progress if item.rule.id == "free")


def test_checked_codes_depend_on_the_actual_course_heading_and_term():
    for year, expected in [
        (2017, 66),
        (2018, 67),
        (2019, 68),
        (2020, 71),
        (2021, 72),
        (2022, 74),
        (2023, 75),
        (2024, 75),
        (2026, 76),
    ]:
        directory = course_directory(f"{year}-{year + 1}")
        assert len(directory.manifest.directed_study) == expected
        for code in ["CS 4400", "MATH 4400", "IT 4400"]:
            assert directed_study(posted(code, term=f"Fall {year}"))
        for code in ["MTRE 4400", "STS 4400"]:
            assert not directed_study(posted(code, term=f"Fall {year}"))
    assert directed_study(posted("CS 4400", term="Fall 2016"))
    assert directed_study(posted("CS 4400", term="Fall 2025"))
    for num in range(4401, 4405):
        assert directed_study(posted(f"PSYC {num}"))
        assert not directed_study(posted(f"PSYC {num}", term="Fall 2024"))


def test_over_five_real_hours_can_still_leave_two_hours_missing():
    req = near(posted("MATH 4400"), posted("IT 4400", term="Spring 2029"))
    progress = audit(req)
    view = progress.posted
    assert view.earned == 121 and view.applied == 118 and not view.complete and view.validated
    assert free(view).missing == 2
    assert any("2.13" in note for note in view.review)
    assert any("directed study" in u.reason.lower() for u in view.unused)
    assert any(
        s.source_id.startswith("registration.") and "2.13" in s.locator for s in progress.sources
    )
    request = PlanRequest(record=req, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(request, repairs=False)
    assert plan.validated and plan.loads == {"Fall 2030": 2}
    assert not check_plan(request, plan.model_dump(mode="json"))
    req.attempts[-1] = posted("STS 4400")
    assert allocate(req).complete


@pytest.mark.parametrize("math,it,ordinary", list(product([1, 2, 3], [1, 2, 3], [0, 1, 2, 3])))
def test_directed_hours_can_end_in_surplus_without_being_split(math, it, ordinary):
    rows = [posted("MATH 4400", math), posted("IT 4400", it, "Spring 2029")]
    if ordinary:
        rows.append(posted({1: "CSE 1101L", 2: "BUSA 1000", 3: "PSYC 1101"}[ordinary], ordinary))
    req = near(*rows)
    for order in [rows, list(reversed(rows))]:
        req.attempts[-len(rows) :] = order
        view = allocate(req)
        item = free(view)
        assert view.validated and item.applied == min(5, ordinary + min(3, math + it))
        assert sum(a.hours for a in item.evidence if a.course in {"MATH 4400", "IT 4400"}) <= 3
        assert view.earned == view.applied + sum(u.hours for u in view.unused)


def test_higher_hour_course_and_two_ordinary_hours_fill_one_five_hour_slot():
    req = near(posted("BIOL 4400", 4), posted("BUSA 1000", 2))
    result = allocate(req)
    assert result.complete and result.validated
    assert {e.course: e.hours for e in free(result).evidence} == {"BIOL 4400": 3, "BUSA 1000": 2}
    assert any("2.13" in question and "Fall 2028" in question for question in result.review)


def test_waiver_replacement_cannot_create_a_second_directed_free_allowance():
    req = near(posted("MATH 4400"), posted("IT 4400", term="Spring 2029"), posted("BUSA 1000", 2))
    req.attempts = [a for a in req.attempts if a.course != "CS 4850"]
    req.approvals = [
        Approval(kind="waiver", rule="major.CS4850", status="documented", evidence="Synthetic")
    ]
    result = allocate(req)
    assert result.validated and not result.complete and result.remaining == 3
    charges = sum(
        e.hours
        for p in result.progress
        if p.rule.group == "free"
        for e in p.evidence
        if e.course in {"MATH 4400", "IT 4400"}
    )
    assert charges == 3


def test_replay_independently_detects_relabelled_directed_study_hours():
    req = near(posted("MATH 4400"), posted("STS 4400", term="Spring 2029"))
    view = allocate(req)
    assert view.complete
    req.attempts[-1].course = "PSYC 4401"
    for a in free(view).evidence:
        if a.course == "STS 4400":
            a.course = a.applied_as = "PSYC 4401"
    errors = check_audit(req, view.model_dump(mode="json"))
    assert any("directed study" in e.lower() for e in errors)


def test_ten_total_includes_approved_degree_substitutions():
    req = AuditRequest(as_of="Spring 2030")
    for i, (code, target) in enumerate(
        zip(
            ["IT 4400", "PHYS 4400", "CHEM 4400", "MATH 4400"],
            ["CS 4850", "CS 3305", "CS 3502", "CS 3410"],
            strict=True,
        )
    ):
        req.attempts.append(posted(code, term=f"Fall {2026 + i}"))
        req.approvals.append(
            Approval(
                kind="degree",
                courses=[code],
                substitutes_for=[target],
                status="documented",
                evidence="Synthetic approval",
                rule="major." + target.replace(" ", ""),
            )
        )
    result = allocate(req)
    assert result.validated and result.applied <= 10
    assert sum(p.applied for p in result.progress if p.rule.group == "major") == 9
