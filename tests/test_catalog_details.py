"""Independent routing, credit, evidence and grade checks against KSU's course entries."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.catalog import CURRENT, catalog
from packages.planner.enrollment import enrollment_check, rulebook, strict_cycles
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def attempt(code, credits=3, grade="B", term="Fall 2026"):
    return Attempt(id=code.replace(" ", ""), course=code, credits=credits, term=term, grade=grade)


def test_two_calculus_grades_earn_four_hours_and_cannot_fill_two_slots():
    rows = [attempt("MATH 1179", 4), attempt("MATH 1190", 4)]
    gpa = compute_gpa(GpaRequest(attempts=rows)).posted
    assert gpa.earned_hours == gpa.qualifying_hours == 4
    assert gpa.institutional.hours == gpa.cumulative.hours == 8
    assert any("MATH 1179" in note and "MATH 1190" in note for note in gpa.ambiguities)
    record = passing_record(CURRENT)
    record.attempts = [r for r in record.attempts if r.course != "MATH 1113"] + [rows[0]]
    view = audit(record).posted
    assert view.validated and not view.complete
    assert view.earned == 117
    assert (
        sum(
            a.hours
            for p in view.progress
            for a in p.evidence
            if a.course in {"MATH 1179", "MATH 1190"}
        )
        == 4
    )


def test_do_not_plan_a_duplicate_calculus_course_or_reject_a_bridge():
    record = passing_record(CURRENT)
    req = PlanRequest(
        record=record, settings={"start": "Fall 2030", "terms": 2, "requested": ["MATH 1179"]}
    )
    assert solve_plan(req, repairs=False).status == "infeasible"
    record.attempts = [a for a in record.attempts if a.course not in {"MATH 1190", "MATH 2202"}]
    record.attempts.append(attempt("MATH 1179", 4))
    req.settings.requested = []
    plan = solve_plan(req, repairs=False)
    assert plan.validated, (plan.status, plan.diagnostic)
    assert [r.attempt.course for r in plan.assignments] == ["MATH 1189", "MATH 2202"]
    assert plan.finish == "Spring 2031"


def test_current_program_entries_are_supported_by_current_course_details():
    degree = catalog(CURRENT)
    book = rulebook()
    for key, course in degree.courses.items():
        entry = book.courses[key]
        assert entry.coverage == "current", key
        assert entry.credits == course.credits and entry.variable == course.variable
    assert not strict_cycles(book.courses)
    for code in ("ARAB 1001", "ARAB 1002", "ASL 1001", "ASL 1002"):
        entry = book.courses[code]
        assert entry.credits == 3 and "PDF p." in entry.locator
        assert book.sources[entry.source_id].edition == CURRENT
    for v in book.courses.values():
        assert all(p.course in book.courses for p in v.rule.leaves() if p.course)


@pytest.mark.parametrize(
    "code,needed",
    [
        ("ARAB 1002", ["ARAB 1001"]),
        ("ASL 1002", ["ASL 1001"]),
        ("WLC 1002", ["WLC 1001"]),
        ("SCI 1102", ["SCI 1101K"]),
        ("MTRE 2710", ["CSE 1321", "CSE 1321L", "MATH 1111"]),
        ("MUSI 1110", ["MUTC 2100"]),
        ("AI 2000", ["CSE 1321", "CSE 1321L"]),
        ("IT 4323", ["CS 3503"]),
        ("ECET 3400", ["ECET 2300", "PHYS 2212"]),
        ("CS 4512", ["CS 3305", "CS 3502"]),
        ("CS 4514", ["CS 3502"]),
        ("IT 3123", ["IT 1114", "IT 1114L"]),
        ("ECON 2106", ["MATH 1001"]),
    ],
)
def test_current_prerequisite_routes_have_positive_and_negative_evidence(code, needed):
    rows = [attempt(c, rulebook().courses[c].credits) for c in needed]
    for i in range(len(rows)):
        assert not enrollment_check(code, "Spring 2027", rows[:i] + rows[i + 1 :], []).qualified
    result = enrollment_check(code, "Spring 2027", rows, [])
    assert result.qualified and result.coverage == "current"
    assert set(result.used) == set(needed)
    assert code in result.source.locator and "#page=" in result.source.url


def test_earliest_archive_mentions_both_program_and_general_university_totals():
    degree = catalog("2016-2017")
    assert any("navoid=2337" in s.url for s in degree.sources)
    assert any("123" in n and "WELL 1000" in n for n in degree.notes)
    assert all(sum(r.hours for r in degree.requirements(path)) == 120 for path in degree.pathways)


@pytest.mark.parametrize("year", ["2016-2017", "2017-2018", "2018-2019"])
@pytest.mark.parametrize("code", ["WELL 1000", "KSU 1101"])
def test_summer_2019_retroactive_change_supersedes_the_original_requirement(year, code):
    request = passing_record(year)
    student = next(r for r in request.attempts if r.course == "PSYC 1101")
    student.course = code
    student.grade = "D"
    request.allocation_pins = {student.id: "free"}
    result = audit(request)
    original = next(s for s in result.sources if s.source_id == f"historical.entry.{year}")
    change = next(s for s in result.sources if s.source_id == f"amendment.entry.{year}")
    assert "WELL 1000" in original.finding and "Spring 2019" in original.effective_until
    assert "Summer 2019" in change.effective_from and "retroactive" in change.finding
    assert result.posted.validated and result.posted.complete and result.posted.applied == 120
    progress = next(r for r in result.posted.progress if r.rule.id == "free")
    assert any(a.course == code and a.hours == 3 for a in progress.evidence)


@pytest.mark.parametrize(
    "code, prerequisites",
    [
        ("CS 3642", ["CS 3305"]),
        ("CS 4267", ["CS 3642"]),
        ("CS 4277", ["CS 3642", "CS 4267"]),
        ("CS 4732", ["CS 3642"]),
        ("CS 4742", ["CS 3642"]),
    ],
)
def test_last_cs_prefixed_ai_entries_keep_their_own_historical_requirements(code, prerequisites):
    prior = [attempt(c) for c in prerequisites]
    if code == "CS 4277":
        prior[-1].term = "Spring 2027"
    historical = enrollment_check(code, "Spring 2027", prior, [])
    assert historical.qualified and historical.coverage == "prior_edition"
    assert historical.source.edition == "2025-2026"
    assert "catoid=79&coid=" in historical.source.url
    assert historical.source.review_state == "checked"
    assert historical.source.effective_until == "Summer 2026"
    assert set(historical.used) == set(prerequisites)
    assert not enrollment_check(code, "Spring 2027", prior[1:], []).qualified
    active = enrollment_check(code.replace("CS ", "AI "), "Spring 2027", prior, [])
    assert active.source.edition == CURRENT and active.coverage == "current"
    assert active.qualified == (code == "CS 3642")


def test_only_the_current_ai_prefix_offers_the_ai_programming_entry_route():
    prior = [attempt("AI 2000")]
    assert enrollment_check("AI 3642", "Spring 2027", prior, []).qualified
    assert not enrollment_check("CS 3642", "Spring 2027", prior, []).qualified


@pytest.mark.parametrize("year", ["2023-2024", "2024-2025", "2025-2026", "2026-2027"])
def test_accepted_calculus_credit_and_course_selection_guidance_are_independent(year):
    degree = catalog(year)
    assert ["MATH 1179", "MATH 1190"] in degree.exclusions
    entry = next(s for s in degree.sources if s.source_id == f"calculus.{year}")
    assert "1190" in entry.finding
    cautions = [s for s in degree.recommendations if "cautions against" in s]
    assert bool(cautions) == (year >= "2024")
    record = passing_record(year)
    next(a for a in record.attempts if a.course == "MATH 1190").course = "MATH 1179"
    result = audit(record)
    assert result.posted.validated and result.posted.complete
    assert bool([s for s in result.posted.review if "cautions against" in s]) == bool(cautions)


def test_current_course_caution_preserves_the_bridge_and_the_specific_program_warning():
    admission = enrollment_check("MATH 1179", "Spring 2027", [attempt("MATH 1113")], [])
    assert admission.qualified and admission.advising_caution
    assert any("advises against" in n and "CS" in n for n in admission.notes)
    assert not enrollment_check(
        "MATH 1190", "Spring 2027", [attempt("MATH 1113")], []
    ).advising_caution
