"""Course eligibility and proof of placement are separate from receiving academic credit."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check, rulebook
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan
from scripts.placement_evidence import check_catalog, check_college

TERM = "Spring 2027"
ROUTES = [
    ("MATH 1113", 280, 23, 570, 540, 61),
    ("MATH 1160", 320, 26, 620, 600, 61),
    ("MATH 1179", 320, 26, 620, 600, 76),
    ("MATH 1190", 320, 26, 620, 600, 76),
    ("MATH 1501", 320, 26, 620, 600, None),
]


def decision(code, term=TERM, **changes):
    return Approval.model_validate(
        {
            "kind": "permission",
            "courses": [code],
            "start": term,
            "until": term,
            "status": "documented",
            "evidence": "Synthetic confirmed placement",
        }
        | changes
    )


@pytest.mark.parametrize("code,gpa,act,sat,old,aleks", ROUTES)
def test_no_placement_inferred_from_course_eligibility_guidance(code, gpa, act, sat, old, aleks):
    entry = rulebook().courses[code]
    profile = entry.placement
    assert (
        profile.high_school_gpa,
        profile.act,
        profile.sat,
        profile.earlier_sat,
        profile.aleks,
    ) == (gpa, act, sat, old, aleks)
    for decisions in (
        [],
        [decision(code, status="pending")],
        [decision(code, term="Fall 2026")],
        [decision(code, crn="12")],
        [decision("MATH 2202")],
    ):
        result = enrollment_check(code, TERM, [], decisions)
        assert not result.qualified
        assert any(
            f"{gpa / 100:.2f} and either ACT Math {act}+ or SAT Math {sat}+" in n
            for n in result.notes
        )
    eligible = enrollment_check(code, TERM, [], [decision(code)])
    assert eligible.qualified and eligible.clearances == [1] and not eligible.matches
    assert {"math.placement", "math.start", "math.results"} <= {
        s.source_id for s in eligible.supplemental
    }
    assert any(
        (f"ALEKS {aleks}" if aleks else "does not name MATH 1501") in n for n in eligible.notes
    )
    completed = Attempt(
        id="prior",
        course="MATH 1111" if code == "MATH 1113" else "MATH 1113",
        term="Fall 2026",
        credits=3,
        grade="C",
    )
    direct = enrollment_check(code, TERM, [completed], [decision(code)])
    assert direct.qualified and not direct.clearances and direct.used == [completed.course]
    assert not any("ACT Math" in note for note in direct.notes)


def test_ecore_calculus_placement_neither_generates_precalculus_nor_eliminates_the_quiz():
    record = passing_record(CURRENT)
    for row in record.attempts:
        if row.course == "MATH 1113":
            row.course = "MATH 1001"
    assert audit(record).posted.complete
    req = PlanRequest(
        record=record,
        settings={
            "start": "Fall 2030",
            "terms": 1,
            "requested": ["MATH 1501"],
            "assume_offered": [{"term": "Fall 2030", "course": "MATH 1501"}],
        },
    )
    assert not solve_plan(req, repairs=False).validated
    record.approvals.append(decision("MATH 1501", term="Fall 2030"))
    result = solve_plan(req, repairs=False)
    assert result.validated and result.audit.earned == 124 and result.loads == {"Fall 2030": 4}
    assert audit(record).posted.earned == 120
    assert [p.attempt.course for p in result.assignments] == ["MATH 1501"]
    proof = result.assignments[0].enrollment
    assert proof.clearances == [1] and not proof.used
    assert any("quiz" in n and "§6.10" in n for n in proof.notes)
    assert not check_plan(req, result.model_dump(mode="json"))
    record.approvals.clear()
    assert any(
        "registration evidence" in n for n in check_plan(req, result.model_dump(mode="json"))
    )


def publication():
    groups = [
        ("MATH 1113", 2.8, 23, 570, 540),
        ("MATH 1190, MATH 1179, and MATH 1501", 3.2, 26, 620, 600),
        ("MATH 1160", 3.2, 26, 620, 600),
    ]
    return (
        "6.10 Mathematics Placement Policy Students seeking to enroll in the following courses "
        "without taking prerequisite courses may do so under the following conditions: "
        + " ".join(
            f"{codes} High school GPA ≥ {gpa} AND ACT math score ≥ {act} or SAT math score ≥ {sat} ({early} if taken prior to March 2016) OR By Placement Exam"
            for codes, gpa, act, sat, early in groups
        )
        + " 6.11 Example"
    )


@pytest.mark.parametrize(
    "old,new",
    [
        ("without taking", "after taking"),
        ("may do so", "may not do so"),
        ("AND", "OR"),
        (" or SAT", " and SAT"),
        ("3.2", "3.0"),
        ("23", "22"),
        ("620", "610"),
        ("600", "620"),
        (", and MATH 1501", ""),
        ("MATH 1179", "MATH 1190"),
        ("By Placement Exam", "By Placement Exam with permission"),
    ],
)
def test_change_in_either_placement_route_needs_review(old, new):
    pages = [""] * 103 + [publication()]
    check_catalog(pages, rulebook())
    pages[-1] = pages[-1].replace(old, new, 1)
    with pytest.raises(ValueError):
        check_catalog(pages, rulebook())


def test_score_table_cannot_extend_a_level_to_an_unlisted_class():
    guide = "Example valid for 6 months after college-level math. " + " ".join(
        f"{code} Course: You can start here if you have a SAT MATH score of {sat} or above (ACT MATH {act} or above) AND a high school GPA of {gpa / 100} or above"
        for code, gpa, act, sat, _, _ in ROUTES
        if code in {"MATH 1113", "MATH 1160", "MATH 1190"}
    )
    rows = b"<table><tr><td>61+ MATH 1113, MATH 1160</td></tr><tr><td>76+ MATH 1179, MATH 1190</td></tr></table>"
    check_college(guide.encode(), rows, rulebook())
    for changed in [
        rows.replace(b"76+", b"70+"),
        rows.replace(b"1190", b"1501"),
        rows.replace(b"61+", b"61-"),
    ]:
        with pytest.raises(ValueError):
            check_college(guide.encode(), changed, rulebook())
    for changed in [guide.replace("6 months", "12 months"), guide.replace("23", "25")]:
        with pytest.raises(ValueError):
            check_college(changed.encode(), rows, rulebook())
