import pytest

from fixtures.transcripts import passing_record
from packages.planner.enrollment import Predicate, enrollment_check, rulebook, strict_cycles
from packages.planner.records import Approval, Attempt


def record(*codes, term="Fall 2026", grade="C"):
    # Independently transcribed from the 2026-27 archive pp. 838, 1261 and 1328.
    values = {"CPE 3000": 4, "MTRE 2710": 2, "MATH 1179": 4, "MATH 1189": 1, "MATH 1190": 4}
    return [
        Attempt(
            id=code.replace(" ", ""),
            course=code,
            credits=values.get(code, 1 if code.endswith("L") else 3),
            term=term,
            grade=grade,
        )
        for code in codes
    ]


def check(code, rows, approvals=None):
    return enrollment_check(code, "Spring 2027", rows, approvals or [])


@pytest.mark.parametrize("route", ["MTRE 2710", "CPE 3000"])
def test_alternate_programming_route_requires_B_and_separate_discrete_math(route):
    rows = record(route, grade="B")
    assert not check("CS 3305", rows).qualified
    rows += record("CSE 2300")
    assert check("CS 3305", rows).qualified and not check("CS 3503", rows).qualified
    rows[0].grade = "C"
    assert not check("CS 3305", rows).qualified


def test_2026_course_can_retain_stricter_minimum_than_degree():
    rows = record("CSE 1322", "CSE 1322L", "MATH 2345")
    assert check("CS 3305", rows).qualified
    evidence = check("CS 3622", rows)
    assert evidence.coverage == "current" and not evidence.qualified
    assert len(evidence.unmet) == 2 and evidence.source.url.endswith("coid=136758")
    rows[0].grade = "A"
    assert not check("CS 3622", rows).qualified
    rows[1].grade = "B"
    assert check("CS 3622", rows).qualified


def test_concurrent_vs_strict_and_corequisite():
    rows = record("CS 3305", "CS 3503", "SWE 3313") + record("CS 3502", term="Spring 2027")
    assert check("CS 4504", rows).qualified and not check("CS 4850", rows).qualified
    rows[-1].term = "Fall 2026"
    assert check("CS 4850", rows).qualified
    base = rulebook().courses["CSE 1321"]
    same = base.model_copy(update={"rule": Predicate(operator="same_term", course="CSE 1321L")})
    assert not enrollment_check("CSE 1321", "Spring 2027", record("CSE 1321L"), [], same).qualified
    assert enrollment_check(
        "CSE 1321", "Spring 2027", record("CSE 1321L", term="Spring 2027"), [], same
    ).qualified


def test_first_time_pair_repeat_and_transfer_status():
    assert not check("CSE 1321", []).qualified
    assert check("CSE 1321", record("CSE 1321L", term="Spring 2027")).qualified
    rows = record("CSE 1321L")
    assert check("CSE 1321", rows).qualified
    rows[0].origin = "transfer"
    assert not check("CSE 1321", rows).qualified
    rows[0].accepted = True
    assert check("CSE 1321", rows).qualified
    assert not check("CSE 1322", rows).qualified


def test_calculus_alternative_is_nested():
    assert check("MATH 2202", record("MATH 1190")).qualified
    assert not check("MATH 2202", record("MATH 1179")).qualified
    assert check("MATH 2202", record("MATH 1179", "MATH 1189")).qualified


def test_approved_substitution_is_directional_and_term_scoped():
    rows = record("CS 3999", "CS 3503")
    ex = Approval(
        kind="degree",
        courses=["CS 3999"],
        substitutes_for=["CS 3305"],
        status="documented",
        evidence="Fixture decision",
    )
    assert not check("CS 3502", rows, [ex]).qualified
    ex.kind = "prerequisite"
    assert check("CS 3502", rows, [ex]).qualified
    ex.until = "Fall 2026"
    assert not check("CS 3502", rows, [ex]).qualified


def test_distinguish_permitted_concurrency_and_strict_cycles():
    book = rulebook()
    assert not strict_cycles(book.courses)
    courses = {c: book.courses[c].model_copy(deep=True) for c in ("CSE 1321", "CSE 1321L")}
    assert not strict_cycles(courses)
    courses["CSE 1321"].rule = Predicate(operator="prior", course="CSE 1321L")
    assert strict_cycles(courses) == [["CSE 1321", "CSE 1321L"]]
    courses["CSE 1321"].rule = Predicate(
        operator="any_of",
        children=[courses["CSE 1321"].rule, Predicate(operator="prior", course="CS 3305")],
    )
    assert not strict_cycles(courses)


def test_current_ai_entry_accepts_an_alternative_without_rewriting_the_degree():
    for code in ("AI 2000", "CS 3305"):
        proof = check("AI 3642", record(code))
        assert proof.qualified and proof.used == [code]
        assert proof.source.url.endswith("coid=136124")
    assert not check("AI 3642", record("CS 3642")).qualified


def test_internship_needs_standing_and_documented_eligibility():
    codes = [r.course for r in passing_record("2026-2027").attempts if r.credits == 3][:30]
    rows = record(*codes, grade="B")
    assert sum(r.credits for r in rows) == 90
    ex = Approval(
        kind="permission",
        courses=["CSE 4983"],
        status="documented",
        evidence="Synthetic department clearance",
    )
    assert not check("CSE 4983", rows).qualified
    assert not check("CSE 4983", rows[:-1], [ex]).qualified
    evidence = check("CSE 4983", rows, [ex])
    assert evidence.qualified
    assert {s.source_id for s in evidence.supplemental} == {
        "ccse.internship",
        "standing",
        "grading.2026-2027",
        "owl.202701.CSE4983",
    }
    assert "2.5 GPA" in evidence.notes[0] and "150 hours" in evidence.notes[0]
