"""A scheduled course can fill open hours while its independent prerequisites still apply."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.directory import load_directory
from packages.planner.enrollment import enrollment_check, rulebook
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

NOW = "Fall 2030"
NEXT = "Spring 2031"


def course(code, term="Fall 2026", grade="B"):
    return Attempt(
        id=code.replace(" ", ""),
        course=code,
        credits=rulebook().courses[code].credits,
        grade=grade,
        term=term,
    )


def opening(*codes, missing="PSYC 1101"):
    record = passing_record(CURRENT)
    record.attempts = [r for r in record.attempts if r.course != missing]
    return PlanRequest(
        record=record,
        settings={"start": NOW, "terms": len(codes), "strict_terms": [NOW, NEXT][: len(codes)]},
        snapshot={
            "source": "Synthetic single-section semesters",
            "synthetic": True,
            "snapshot_date": "2026-12-18",
            "sections": [
                {
                    "term": term,
                    "course": code,
                    "crn": str(i + 1),
                    "status": "open",
                    "delivery": "asynchronous",
                }
                for i, (code, term) in enumerate(zip(codes, [NOW, NEXT][: len(codes)], strict=True))
            ],
        },
    )


@pytest.mark.parametrize(
    ("code", "page"),
    [("ACCT 2101", 645), ("WELL 2000", 1143), ("IS 3020", 1181), ("MATH 3324", 1266)],
)
def test_an_unrequested_section_can_fill_the_last_three_hours(code, page):
    request = opening(code)
    plan = solve_plan(request, repairs=False)
    assert plan.validated and plan.finish == NOW, (plan.status, plan.diagnostic)
    (item,) = plan.assignments
    assert (item.attempt.course, item.crn, item.requirements) == (code, "1", ["free"])
    assert item.enrollment.source.url.endswith(f"#page={page}")
    assert not check_plan(request, plan.model_dump(mode="json"))


def test_same_free_hours_cannot_be_used_as_major_electives():
    request = opening("WELL 2000", missing="CS 4422")
    result = solve_plan(request, repairs=False)
    assert not result.validated and result.status == "incomplete"


def test_prerequisite_requires_an_earlier_qualifying_attempt_and_its_own_slot():
    blocked = opening("ACCT 2102")
    result = solve_plan(blocked, repairs=False)
    assert not result.validated and result.status in {"incomplete", "infeasible"}
    request = opening("ACCT 2101", "ACCT 2102")
    request.settings.requested = ["ACCT 2102"]
    result = solve_plan(request, repairs=False)
    assert result.validated and result.finish == NEXT
    first, second = result.assignments
    assert (first.attempt.course, first.attempt.term) == ("ACCT 2101", NOW)
    assert second.attempt.course == "ACCT 2102" and second.enrollment.used == ["ACCT 2101"]
    assert any("Exams" in note for note in second.enrollment.notes)
    assert not check_plan(request, result.model_dump(mode="json"))
    request.settings.grades = {"ACCT 2101": "D"}
    outcome = solve_plan(request, repairs=False)
    assert not outcome.validated and outcome.status in {"incomplete", "infeasible"}


def test_lecture_and_data_prerequisite_have_different_timing():
    def check(government, data):
        return enrollment_check("POLS 2280", NOW, [government, data], [])

    prior = course("POLS 1101")
    concurrent = course("DATA 1501", NOW)
    assert check(prior, concurrent).qualified
    assert check(prior, course("DATA 1501")).qualified
    assert not check(course("POLS 1101", NOW), concurrent).qualified
    assert not check(prior, course("DATA 1501", NEXT)).qualified
    assert not check(prior, course("DATA 1501", grade="D")).qualified
    for t, expected in [(NOW, True), ("Fall 2026", False), (NEXT, False)]:
        assert enrollment_check("TPS 3700", NOW, [course("TPS 1500", t)], []).qualified is expected


def test_engineering_standing_needs_separate_approval_but_cannot_reopen_posted_credit():
    inputs = [course(c) for c in ["CSE 1321", "CSE 1321L", "CPE 2200", "MATH 1190"]]
    decision = Approval(
        kind="permission", courses=["CPE 3000"], status="documented", evidence="College approval"
    )
    blocked = enrollment_check("CPE 3000", NOW, inputs, [])
    assert not blocked.qualified and any("2.70" in note for note in blocked.notes)
    assert {s.source_id for s in blocked.supplemental} >= {
        "engineering.standing.2026-2027",
        "engineering.advising",
    }
    standing = next(s for s in blocked.supplemental if s.format == "PDF")
    assert standing.url.endswith("#page=123")
    assert enrollment_check("CPE 3000", NOW, inputs, [decision]).qualified
    assert not enrollment_check("CPE 3000", NOW, inputs[:-1], [decision]).qualified
    alternate = [course("MATH 2345"), course("CPE 3000")]
    assert enrollment_check("CS 3305", NOW, alternate, []).qualified
    alternate[-1].grade = "C"
    assert not enrollment_check("CS 3305", NOW, alternate, []).qualified
    tech = enrollment_check("ECET 3400", NOW, [course("ECET 2300"), course("PHYS 2212")], [])
    assert tech.qualified and any("exempts" in note for note in tech.notes)
    assert enrollment_check("ENGR 3407", NOW, [course("IET 2227")], []).qualified


def test_ecore_chemistry_keeps_the_actual_lecture_condition_and_orientation():
    calc = course("MATH 1113")
    assert enrollment_check("CHEM 1211K", NOW, [course("MATH 1113", NOW)], []).qualified
    blocked = enrollment_check("CHEM 1212K", NOW, [calc, course("CHEM 1211K")], [])
    assert not blocked.qualified
    ok = enrollment_check("CHEM 1212K", NOW, [calc, course("CHEM 1211")], [])
    assert ok.qualified and any(s.source_id == "ecore.orientation" for s in ok.supplemental)


def test_an_earlier_major_needs_confirmation_before_auto_planning_restricted_courses():
    book = rulebook()
    directory = load_directory(CURRENT)
    assert book.courses.keys().isdisjoint(directory.manifest.non_stem)
    assert book.courses.keys().isdisjoint(directory.manifest.business_only)
    for code in ["ENED 2110", "HIED 2110", "HUED 2110", "BIOL 4500K", "MET 2124"]:
        assert not enrollment_check(code, NOW, [], []).qualified
    for code, row in book.courses.items():
        if row.coverage == "current":
            citation = directory.entries[code]
            assert sorted({row.credits, *row.variable}) == citation.hours
            assert row.title == citation.title
