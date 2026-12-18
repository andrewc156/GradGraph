"""A passing grade and the published course credit must describe the same work."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def grade(code, hours, term="Fall 2026", **kwargs):
    return Attempt(
        id=code.replace(" ", ""), course=code, term=term, credits=hours, grade="A", **kwargs
    )


@pytest.mark.parametrize(
    "target,first,hours,others",
    [
        ("CSE 1321", "CSE 1321L", 1, []),
        ("MATH 2202", "MATH 1190", 4, []),
        ("MATH 2202", "MATH 1189", 1, [("MATH 1179", 4)]),
        ("CS 3502", "CS 3305", 3, [("CS 3503", 3)]),
    ],
)
def test_unverified_amount_cannot_supply_an_enrollment_route(target, first, hours, others):
    row = grade(first, 14)
    rows = [row] + [grade(code, cr) for code, cr in others]
    bad = enrollment_check(target, "Spring 2027", rows, [])
    assert not bad.qualified
    assert any(first in note and "credit" in note for note in bad.notes)
    row.credits = hours
    control = enrollment_check(target, "Spring 2027", rows, [])
    assert control.qualified and first in control.used


def test_approval_for_an_unlisted_input_is_not_an_override_of_published_hours():
    other = grade("HIST 3304", 5)
    partner = grade("CS 3503", 3)
    ex = Approval(
        kind="prerequisite",
        courses=[other.course],
        substitutes_for=["CS 3305"],
        status="documented",
        evidence="Synthetic approval",
        credits=3,
    )

    def check():
        return enrollment_check("CS 3502", "Spring 2027", [other, partner], [ex]).qualified

    assert not check()
    other.credits = 3
    assert check()
    other.course = "TEST 3121"
    ex.courses = [other.course]
    assert check()
    ex.credits = 4
    assert not check()


def internship(row):
    record = passing_record(CURRENT)
    for a in [r for r in record.attempts if r.credits == 3][:11]:
        a.origin, a.accepted = "transfer", True
    record.attempts.append(row)
    record.approvals = [
        Approval(
            kind="permission",
            courses=["CSE 4983"],
            status="documented",
            evidence="Synthetic department permission",
        )
    ]
    return PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 1, "requested": ["CSE 4983"]}
    )


@pytest.mark.parametrize("code,amount", [("HIST 3304", 16), ("XTRA 3000", 3)])
def test_standing_cannot_come_from_invented_credit(code, amount):
    row = grade(code, amount, "Spring 2030")
    req = internship(row)
    blocked = enrollment_check("CSE 4983", "Fall 2030", req.record.attempts, req.record.approvals)
    assert not blocked.qualified
    assert any("87 counted" in text for text in blocked.unmet)
    assert any(code in text for text in blocked.notes)
    first = solve_plan(req, repairs=False)
    assert first.status == "incomplete" and not first.assignments
    if code.startswith("HIST"):
        row.credits = 3
    else:
        row.credit_confirmed = True
        row.evidence = "Synthetic transcript with three hours"
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {"Fall 2030": 3}
    row.credits = amount
    row.credit_confirmed = False
    assert check_plan(req, plan.model_dump(mode="json"))


def test_an_exact_code_from_another_edition_is_a_visible_credit_assumption():
    # The old CS prefix exists in the 2025–26 registration entry only.
    earlier = grade("CS 3642", 3, "Fall 2026")
    proof = enrollment_check("CS 4267", "Spring 2027", [earlier], [])
    assert proof.qualified
    assert any(
        "CS 3642" in note and "2025-2026" in note and "Fall 2026" in note for note in proof.notes
    )
    earlier.credits = 13
    assert not enrollment_check("CS 4267", "Spring 2027", [earlier], []).qualified
    earlier.term = "Spring 2026"
    earlier.credits = 3
    match = enrollment_check("CS 4267", "Spring 2027", [earlier], [])
    assert match.qualified and not any("CS 3642" in note for note in match.notes)


def test_documenting_a_mismatch_does_not_expand_a_published_prerequisite():
    lab = grade("CSE 1321L", 10, credit_confirmed=True, evidence="Synthetic transcript")
    proof = enrollment_check("CSE 1321", "Spring 2027", [lab], [])
    assert not proof.qualified and any("10 credits" in note for note in proof.notes)
