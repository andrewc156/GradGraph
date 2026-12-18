"""Transcribed controls for the programming route. Each position is one course, never a year range."""

import pytest

from packages.planner.catalog import catalog
from packages.planner.semester import compare_credits, programming_reviews
from scripts.programming_grades import semester_grade, stated

OLD = ("CS 1302", "CS 3304", "CS 3501")
PAIRS = ("CSE 1322", "CSE 1322L", "CS 3305", "CS 3410", "CS 3503", "SWE 3313")
# In course descriptions a dash means no explicit grade on the named route.
CONTROLS = {
    "2016-2017": (OLD, "CCC", "---", "CCC"),
    "2017-2018": (OLD, "CCC", "---", "CCC"),
    "2018-2019": (PAIRS, "CCBBBB", "BB-B--", "BBCBCC"),
    "2019-2020": (PAIRS, "CCBBBB", "BB-B--", "BBCCCC"),
    "2020-2021": (PAIRS, "BBBBBB", "BBBBB-", "BBBCBC"),
    "2021-2022": (PAIRS, "BBBBBB", "BBBBB-", "BBBBBC"),
    "2022-2023": (PAIRS, "BBBBBB", "BBBBB-", "BBBBBC"),
    "2023-2024": (PAIRS, "BBBBBB", "BBBBB-", "BBBBBC"),
    "2024-2025": (PAIRS, "BBBBBB", "BBBBB-", "BBBBBC"),
    "2025-2026": (PAIRS, "BBBBBB", "BBBBB-", "BBBBBC"),
    "2026-2027": (PAIRS, "CCCCCC", "------", "CCCCCC"),
}


@pytest.mark.parametrize("year", CONTROLS)
def test_every_course_and_component_has_independently_reviewed_grade_evidence(year):
    codes, minimums, printed, registration = CONTROLS[year]
    check = compare_credits(year)
    snapshots = programming_reviews()[year]
    assert (
        set(snapshots)
        == set(codes)
        == {code for code, item in check.courses.items() if item.programming}
    )
    for code, degree, description, semester in zip(
        codes, minimums, printed, registration, strict=True
    ):
        curr = check.courses[code]
        evidence = curr.programming
        assert evidence == snapshots[code]
        assert evidence.degree_minimum == degree
        assert (evidence.stated_in_course or "-") == description
        spring, summer = semester, semester
        if year == "2018-2019" and code == "CS 3410":
            spring, summer = "C", "C"
        if year == "2020-2021" and code == "CS 3410":
            spring, summer = "B", "B"
        assert evidence.listings == {
            "Fall " + year[:4]: semester,
            "Spring " + year[5:]: spring,
            "Summer " + year[5:]: summer,
        }
        assert [s.effective_from for s in [curr.semester, *curr.later_terms]] == list(
            evidence.listings
        )
        if codes == OLD:
            pair = ["CS 1301" if code == "CS 1302" else "CS 1302"]
        else:
            name = "CSE 1321" if code.startswith("CSE") else "CSE 1322"
            pair = [name, name + "L"]
        assert evidence.applies_to == pair
        assert curr.course.detail_url and curr.captured and curr.content_hash
        assert curr.semester.effective_from == curr.semester.effective_until == "Fall " + year[:4]
        assert curr.semester.content_hash


def test_b_on_an_engineering_route_does_not_raise_the_programming_minimum():
    pair = ["CSE 1322", "CSE 1322L"]
    line = (
        "Prerequisite: (MATH 2345 or CSE 2300) and ((CSE 1322 and CSE 1322L), "
        'or MTRE 2710 with a "B" or higher, or CPE 3000 with a "B" or higher) Description'
    )
    assert stated(line, pair) is None
    assert stated(line.replace("1322L", '1322L each with a "B" or higher'), pair) == "B"
    for change in ("1322", '1322L with a "B"', '1322L each with an "A" or higher'):
        with pytest.raises(ValueError):
            stated(line.replace("1322L", change), pair)


def test_fall_grade_check_does_not_use_a_different_lab_or_omit_one_side():
    pair = ["CSE 1321", "CSE 1321L"]
    first = "Undergraduate Semester level CSE 1321 Minimum Grade of B"
    second = first.replace("1321", "1321L")
    intro = "Test Prerequisites: "
    assert semester_grade(intro + first + " and " + second, pair) == "B"
    for row in (
        first,
        second,
        first + " and " + second[:-1] + "C",
        first + " or " + second,
        first + " and " + second + " or " + second[:-1] + "D",
        first + " and " + first + " and " + second,
        first + " and " + second.replace("1321L", "1322L"),
        first[:-1] + "B+" + " and " + second,
    ):
        with pytest.raises(ValueError):
            semester_grade(intro + row, pair)


def test_the_historical_grade_evidence_is_bound_to_both_publications():
    year = "2019-2020"
    code = "CS 3410"
    check = compare_credits(year).courses[code]
    values = check.programming
    hashes = {s.effective_from: s.content_hash for s in [check.semester, *check.later_terms]}
    assert values.version == values.fingerprint(year, code, check.content_hash, hashes)
    assert values.version != values.fingerprint(year, code, "0" * 64, hashes)
    for term in hashes:
        wrong = hashes | {term: "0" * 64}
        assert values.version != values.fingerprint(year, code, check.content_hash, wrong)
        altered = values.model_copy(update={"listings": values.listings | {term: "B"}})
        assert altered.fingerprint(year, code, check.content_hash, hashes) != values.version
    assert catalog(year).progression == ["CSE 1322", "CSE 1322L"]


def test_partial_or_misplaced_evidence_cannot_be_displayed_as_an_annual_grade_rule():
    from packages.planner.semester import _primary

    year, code = "2018-2019", "CS 3410"
    degree = catalog(year)
    check = compare_credits(year).courses[code]
    source = _primary(degree)[code]
    row = check.programming
    fall, spring, summer = check.semester, *check.later_terms
    assert row.supported_by(degree, code, source, [fall, spring, summer])
    for substitute in [
        [fall, spring],
        [fall, summer, spring],
        [fall, spring, spring],
        [fall, spring, summer.model_copy(update={"content_hash": "0" * 64})],
        [fall, spring, summer.model_copy(update={"review_state": "unavailable"})],
    ]:
        assert not row.supported_by(degree, code, source, substitute)
    bad = row.model_dump()
    bad["listings"].pop("Spring 2019")
    with pytest.raises(ValueError, match="listings"):
        type(row).model_validate(bad)
