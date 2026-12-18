from collections import Counter
from itertools import pairwise

import pytest

from fixtures.transcripts import CASES, PATHS, passing_record
from packages.planner.audit import audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import YEARS, catalog
from packages.planner.history import difference
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

PATHWAYS = [
    (year, path)
    for year in CASES
    for path in (["general"] if year < "2020" else ["general", *PATHS])
]


@pytest.mark.parametrize(("year", "path"), PATHWAYS)
def test_independent_transcript_has_all_120_applied_hours(year, path):
    req = passing_record(year, path)
    view = audit(req).posted
    assert view.complete and view.validated
    assert view.earned == view.applied == 120 and not view.unused
    assert not check_audit(req, view.model_dump(mode="json"))
    hours = Counter()
    for line in view.progress:
        assert line.state == "met" and not line.missing
        hours[line.rule.group] += sum(a.hours for a in line.evidence)
    classic = year < "2020"
    assert hours == Counter(
        core=42,
        field=18,
        major=31 if classic else 40,
        additional=12 if classic else 0,
        electives=12 if classic else 15,
        free=5,
    )


@pytest.mark.parametrize(("year", "path"), PATHWAYS)
def test_no_new_enrollment_needed_for_a_complete_exact_allocation(year, path):
    req = PlanRequest(
        record=passing_record(year, path), settings={"terms": 1, "start": "Fall 2030"}
    )
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated and plan.audit.complete
    assert not plan.assignments and plan.finish is None and plan.audit.applied == 120


@pytest.mark.parametrize("year", CASES)
def test_missing_senior_project_is_never_repaired_with_unrelated_hours(year):
    req = passing_record(year)
    next(a for a in req.attempts if a.course == "CS 4850").course = "HIST 2112"
    view = audit(req).posted
    assert view.earned == 120 and view.remaining == 3 and not view.complete
    assert [p.rule.id for p in view.progress if p.state == "unmet"] == ["major.CS4850"]


@pytest.mark.parametrize("year", CASES)
def test_grade_exactly_at_and_below_published_minimum(year):
    req = passing_record(year)
    choice = "CS 1302" if year < "2018" else "CSE 1322L"
    course = next(a for a in req.attempts if a.course == choice)
    course.grade = CASES[year][-1]
    assert audit(req).posted.complete
    course.grade = "C" if course.grade == "B" else "D"
    assert not audit(req).posted.complete
    intro = next(
        a for a in req.attempts if a.course == ("CS 1301" if year < "2018" else "CSE 1321")
    )
    course.grade = "B"
    intro.grade = "C"
    assert audit(req).posted.complete is not ("2020" <= year < "2026")


@pytest.mark.parametrize("year", CASES)
def test_original_edition_anchors(year):
    degree = catalog(year)
    expected = {"general"} if year < "2020" else {"general", *PATHS}
    assert set(degree.pathways) == expected
    assert (degree.framework == "core_impacts") is (year >= "2024")
    assert all(s.edition == year and s.content_hash and s.retrieved_at for s in degree.sources)
    rules = {r.id: r for r in degree.rules}
    assert ("MATH 1179" in rules["core.applied"].courses) is (year >= "2023")
    assert rules["carry.applied"].group == ("field" if year < "2020" else "major")
    assert ("CS 4472" in degree.pathways["general"][0].courses) is (year == "2016-2017")
    assert ("major.CS3305L" in rules) is ("2018" <= year < "2020")
    assert ("additional.choice" in rules) is (year < "2020")
    assert bool(degree.progression) is ("2018" <= year < "2026")
    if "2018" <= year < "2020":
        assert rules["core.math"].courses == ["MATH 1113"]
        assert rules["core.applied"].courses == ["MATH 1190"]


@pytest.mark.parametrize("year", list(CASES)[:4])
def test_science_sequence_and_additional_science_are_distinct(year):
    req = passing_record(year)
    for row in req.attempts:
        if row.course.startswith("BIOL 1108"):
            row.course = row.course.replace("BIOL 1108", "PHYS 2212")
    assert not audit(req).posted.complete
    req = passing_record(year)
    req.attempts = [a for a in req.attempts if not a.course.startswith("CHEM")]
    view = audit(req).posted
    assert not view.complete and view.remaining == 4


def test_major_choice_cannot_also_inflate_elective_count():
    req = passing_record("2019-2020")
    next(a for a in req.attempts if a.course == "CS 4265").course = "GEOG 1110"
    assert not audit(req).posted.complete
    next(a for a in req.attempts if a.course == "GEOG 1110").course = "CS 4720"
    view = audit(req).posted
    assert view.complete
    allocated = [a.attempt_id for p in view.progress for a in p.evidence]
    assert allocated.count("CS4504") == allocated.count("CS4265") == 1


def test_2025_progression_can_only_be_changed_by_scoped_decision():
    req = passing_record("2025-2026")
    next(a for a in req.attempts if a.course == "CSE 1321").grade = "C"
    ex = Approval(kind="progression", courses=["CSE 1321"], evidence="Synthetic approval")
    req.approvals = [ex]
    assert not audit(req).posted.complete
    ex.status = "documented"
    assert audit(req).posted.complete
    ex.until = "Spring 2026"
    assert not audit(req).posted.complete
    assert catalog(req.year).progression[0] == "CSE 1321"


def test_mathematics_and_statistics_are_not_interchangeable_by_number():
    req = passing_record("2021-2022")
    next(a for a in req.attempts if a.course == "STAT 2332").course = "MATH 2332"
    result = audit(req).posted
    assert not result.complete
    assert any(p.state == "review" and p.rule.id == "major.STAT2332" for p in result.progress)


def test_adjacent_changes_cover_all_ten_transitions():
    assert YEARS == tuple(CASES)
    changes = [difference(catalog(a), catalog(b)).changes for a, b in pairwise(YEARS)]
    assert all(changes)
    assert any(d.subject == "CS 4472" and d.after is None for d in changes[0])
    assert any(
        d.subject == "Additional hours" and d.before == "12" and d.after == "0" for d in changes[3]
    )
    assert any(d.kind == "framework" for d in changes[7])
    assert any(
        d.kind == "prefix" and d.before == "CS 3642" and d.after == "AI 3642" for d in changes[-1]
    )
    assert any(d.kind == "progression" and d.after is None for d in changes[-1])


@pytest.mark.parametrize("year", list(CASES)[:4])
def test_field_accepts_an_unused_introductory_physics_pair_with_review(year):
    req = passing_record(year)
    for row in req.attempts:
        if row.course.startswith("CHEM 1211"):
            row.course = row.course.replace("CHEM 1211", "PHYS 1111")
    result = audit(req)
    assert result.posted.complete
    assert any("PHYS 1111" in n for n in result.notes)


@pytest.mark.parametrize("year", list(CASES)[:4])
def test_directed_studies_credits_can_be_free_but_one_is_not_a_three_hour_course(year):
    req = passing_record(year)
    short = next(a for a in req.attempts if a.course == "ARCH 1000")
    short.course = "CS 4400"
    assert audit(req).posted.complete
    required = next(a for a in req.attempts if a.course == "CS 4412")
    required.course = "ARCH 1000"
    required.credits = 2
    assert not audit(req).posted.complete


@pytest.mark.parametrize(
    "year,original,new,slot",
    [
        ("2016-2017", "CS 1301", "CSE 1321", "field.CS1301"),
        ("2017-2018", "CS 3304", "CS 3305", "major.CS3304"),
        ("2018-2019", "CS 4265", "CS 4365", "electives.general"),
        ("2019-2020", "MATH 1113", "MATH 1112", "core.math"),
    ],
)
def test_uncertain_matches_show_questions_instead_of_posting_credit(year, original, new, slot):
    req = passing_record(year)
    changed = next(a for a in req.attempts if a.course == original)
    changed.course = new
    changed.credits = 3
    result = audit(req).posted
    rule = next(s for s in result.progress if s.rule.id == slot)
    assert rule.state == "review" and rule.issues
    assert not result.complete


@pytest.mark.parametrize("year", CASES)
def test_check_graduation_policy_and_specific_cumulative_language_separately(year):
    result = audit(passing_record(year))
    by_id = {c.id: c for c in result.checks}
    assert ("program_gpa" in by_id) == (year >= "2024")
    assert "university_gpa" in by_id
    assert any(s.source_id == "graduation.2026-2027" for s in result.sources)


@pytest.mark.parametrize("year", CASES)
def test_reviewed_facts_match_the_edition_url_and_locators(year):
    from scripts.catalogs import SOURCES
    from scripts.import_catalog import validate_facts

    assert validate_facts((SOURCES / (year + ".json")).read_bytes(), year).year == year


@pytest.mark.parametrize("year", CASES)
def test_every_grade_threshold_has_evidence_in_its_own_edition(year):
    degree = catalog(year)
    sources = {source.source_id: source for source in degree.sources}
    for branch in degree.pathways:
        for rule in degree.requirements(branch):
            source = sources[rule.grade_source_id]
            assert source.edition == year and source.review_state == "checked"
            if rule.grade == "B":
                assert source.source_id == f"degree.{year}"
            elif rule.grade == "C":
                key = "graduation" if year == "2026-2027" else "historical.grades"
                assert source.source_id == f"{key}.{year}"
            else:
                key = "grading" if year == "2026-2027" else "historical.passing"
                assert source.source_id == f"{key}.{year}"
    assert degree.coverage["grades"] == "checked"
    record = audit(passing_record(year))
    assert len({s.source_id for s in record.sources}) == len(record.sources)


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("shift", [0, 1, 13])
def test_required_major_choice_precedes_the_elective_pool_when_credit_totals_tie(reverse, shift):
    req = passing_record("2018-2019")
    next(a for a in req.attempts if a.course == "CS 4265").course = "CS 4365"
    req.attempts = req.attempts[shift:] + req.attempts[:shift]
    if reverse:
        req.attempts.reverse()

    def slots():
        result = audit(req).posted
        assert result.validated and result.applied == 117 and not result.complete
        return {p.rule.id: p for p in result.progress}

    normal = slots()
    assert [a.course for a in normal["major.choice"].evidence] == ["CS 4504"]
    assert any("CS 4365" in note for note in normal["electives.general"].issues)
    req.allocation_pins = {"CS4504": "electives.general"}
    pinned = slots()
    assert pinned["major.choice"].missing == 3
    assert pinned["electives.general"].state == "met"
    assert "CS 4365" not in {a.course for a in pinned["electives.general"].evidence}


@pytest.mark.parametrize(
    "year,pair,expected",
    [
        ("2016-2017", "111", True),
        ("2017-2018", "111", False),
        ("2017-2018", "221", True),
        ("2018-2019", "111", False),
        ("2018-2019", "221", True),
        ("2019-2020", "111", False),
        ("2019-2020", "221", True),
    ],
)
def test_bscs_can_narrow_a_general_stem_physics_sequence_without_losing_the_field_option(
    year, pair, expected
):
    record = passing_record(year)
    for row in record.attempts:
        row.course = row.course.replace("BIOL 1107", f"PHYS {pair}1").replace(
            "BIOL 1108", f"PHYS {pair}2"
        )
    result = audit(record)
    view = result.posted
    slots = {p.rule.id: p for p in view.progress}
    area = slots["core.science"]
    assert view.validated and view.earned == 120
    assert view.complete is expected
    assert (area.state == "met") is expected
    assert (slots["carry.science"].state == "met") is expected
    assert not check_audit(record, view.model_dump(mode="json"))
    if year in ("2018-2019", "2019-2020"):
        for id in ("core.math", "core.applied", "core.science"):
            rule = slots[id].rule
            assert rule.program_source_id == f"degree.{year}"
            assert rule.source_id == f"core.{year}"
        if not expected:
            assert area.state == "review"
            assert any("PHYS 2211" in issue and "Area D" in issue for issue in area.issues)
    if year == "2017-2018":
        evidence = {s.source_id: s for s in result.sources}
        assert "catoid=34&poid=3897" in evidence[area.rule.program_source_id].url
        assert "PHYS 1111" in slots["field.science"].rule.candidates
        if not expected:
            assert area.state == "review"
            assert any("PHYS 2211" in issue and "Area D" in issue for issue in area.issues)


def test_online_2020_math_minimums_allow_higher_placements_without_reusing_calculus():
    record = passing_record("2020-2021")
    baseline = audit(record).posted
    assert baseline.applied == 120 and not baseline.review
    record.allocation_pins = {"MATH1190": "core.math", "MATH2202": "core.applied"}
    result = audit(record)
    view = result.posted
    assert view.validated and not view.complete
    assert (view.earned, view.applied) == (120, 116)
    slots = {p.rule.id: p for p in view.progress}
    for name, code, hours in (
        ("core.math", "MATH 1190", 3),
        ("core.applied", "MATH 2202", 3),
        ("carry.applied", "MATH 2202", 1),
    ):
        assert [(a.course, a.hours) for a in slots[name].evidence] == [(code, hours)]
    assert slots["field.MATH2202"].missing == 4
    assert len(view.review) == 2
    for key in ("core.math", "core.applied"):
        slot = slots[key]
        assert slot.state == "met" and slot.rule.program_source_id == "live.2020-2021"
        assert len(slot.issues) == 1 and slot.issues[0] in view.review
        assert "BSCS PDF" in slot.issues[0]
    assert any(
        s.source_id == "live.2020-2021" and s.review_state == "conflict" and "poid=5943" in s.url
        for s in result.sources
    )
    serialized = view.model_dump(mode="json")
    assert not check_audit(record, serialized)
    serialized["review"] = []
    assert check_audit(record, serialized)

    record.allocation_pins.pop("MATH1190")
    d1_only = audit(record).posted
    assert d1_only.review == slots["core.applied"].issues


@pytest.mark.parametrize(
    "year,conflict",
    [("2020-2021", True), ("2021-2022", False), ("2022-2023", True), ("2023-2024", True)],
)
def test_using_the_same_higher_math_placement_can_require_different_review_by_year(year, conflict):
    record = passing_record(year)
    assert not audit(record).posted.review
    record.allocation_pins = {"MATH1190": "core.math"}
    result = audit(record)
    slot = next(p for p in result.posted.progress if p.rule.id == "core.math")
    assert slot.state == "met" and slot.rule.program_source_id == "live." + year
    assert [a.course for a in slot.evidence] == ["MATH 1190"]
    questions = [q for q in slot.issues if "MATH 1190 count in A2" in q]
    assert len(questions) == int(conflict)
    if conflict:
        assert questions[0] in result.posted.review
    assert not check_audit(record, result.posted.model_dump(mode="json"))


@pytest.mark.parametrize("code", ["CHNS 1002", "CHIN 1002", "FL 1002", "HEBR 1002"])
def test_area_b2_in_2018_uses_the_approved_chinese_prefix_and_distinguishes_hebrew(code):
    req = passing_record("2018-2019")
    next(a for a in req.attempts if a.course == "COM 1100").course = code
    view = audit(req).posted
    assert view.validated
    areas = {s.rule.id: s for s in view.progress}
    b2 = areas["core.choice"]
    assert b2.rule.source_id == "live.core.2018-2019"
    assert areas["electives.general"].rule.source_id == "live.2018-2019"
    if code == "HEBR 1002":
        assert not view.complete and b2.state == "review"
        assert any("FL 1002" in issue and code in issue for issue in b2.issues)
    else:
        assert view.complete and b2.state == "met"
        assert [a.course for a in b2.evidence] == [code]


def test_prefix_change_does_not_create_three_additional_credits():
    req = passing_record("2018-2019")
    language = next(a for a in req.attempts if a.course == "COM 1100")
    language.course = "CHNS 1002"
    language.term = "Fall 2018"
    req.attempts.append(
        language.model_copy(update={"id": "new", "course": "CHIN 1002", "term": "Spring 2019"})
    )
    view = audit(req).posted
    assert view.validated and view.complete and view.earned == view.applied == 120
    assert any("CHIN 1002" in note and "CHNS 1002" in note for note in view.review)
    assert not check_audit(req, view.model_dump(mode="json"))
