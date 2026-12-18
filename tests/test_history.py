import pytest
from pydantic import ValidationError

from packages.planner.catalog import CURRENT, YEARS, catalog
from packages.planner.history import Timeline, difference, eligibility

FIRST = "2024-2025"
NEXT = "2025-2026"
OLD = "2019-2020"


def screen(as_of="Spring 2027", record=CURRENT, **kwargs):
    return {row.year: row for row in eligibility(record, Timeline(**kwargs), as_of)}


def test_missing_partial_and_explicitly_empty_attendance_are_distinct():
    for result in [screen(), screen(attended=["Fall 2024", "Spring 2027"])]:
        assert tuple(result) == YEARS
        assert result[CURRENT].label == "Current record"
        assert all(result[y].label == "Needs confirmation" for y in YEARS[:-1])
    empty = screen(complete=True)
    assert empty[FIRST].label == "Hypothetical only"
    assert empty[CURRENT].label == "Current record"
    assert "No KSU attendance" in " ".join(empty[CURRENT].reasons)


@pytest.mark.parametrize(
    "attendance",
    [
        ["Spring 2027", "Summer 2026", "Fall 2024", "Spring 2025"],
        [FIRST, NEXT, CURRENT],
        ["fall2024", NEXT, "Spring 2027"],
    ],
)
def test_academic_years_include_summer_only_and_spring_only(attendance):
    rows = screen(complete=True, attended=attendance, record=NEXT)
    assert rows[OLD].label == "Hypothetical only"
    assert rows[FIRST].label == rows[CURRENT].label == "Potentially eligible"
    assert rows[NEXT].label == "Current record"


def test_whole_year_gap_breaks_continuity_even_for_the_record():
    rows = screen(complete=True, attended=[FIRST, CURRENT], record=FIRST)
    assert rows[FIRST].label == "Current record"
    assert NEXT in " ".join(rows[FIRST].reasons)
    assert rows[NEXT].label == "Hypothetical only"
    assert rows[CURRENT].label == "Potentially eligible"


@pytest.mark.parametrize("event", ["major_change", "readmission", "reinstatement"])
def test_return_or_change_resets_the_window(event):
    rows = screen(complete=True, attended=[FIRST, NEXT, CURRENT], **{event: "Summer 2026"})
    assert rows[FIRST].label == "Hypothetical only"
    assert event.replace("_", " ") in " ".join(rows[FIRST].reasons)
    assert rows[NEXT].label == "Potentially eligible"


def test_latest_effective_bound_wins_and_future_terms_do_not_count():
    rows = screen(
        complete=True,
        attended=[FIRST, NEXT, "Summer 2027"],
        major_change=NEXT,
        readmission="Fall 2026",
        reinstatement="Summer 2027",
        record=OLD,
    )
    assert rows[NEXT].label == "Hypothetical only"
    assert rows[CURRENT].label == "Needs confirmation"
    earlier = screen(
        as_of="Spring 2026", complete=True, attended=[FIRST, NEXT], readmission="Fall 2026"
    )
    assert earlier[FIRST].label == "Potentially eligible"
    assert earlier[CURRENT].label == "Current record"
    assert "not yet" in " ".join(earlier[CURRENT].reasons)


def test_completion_does_not_hide_a_missed_year_after_last_attendance():
    assert screen(complete=True, attended=[FIRST])[FIRST].label == "Hypothetical only"


def test_scoped_exception_requires_review_and_cannot_revive_a_terminated_program():
    kwargs = {
        "complete": True,
        "attended": [CURRENT],
        "exceptions": {OLD: "Registrar letter", FIRST: ""},
    }
    rows = screen(**kwargs)
    assert rows[OLD].label == rows[FIRST].label == "Needs confirmation"
    assert "Registrar letter" in " ".join(rows[OLD].reasons)
    assert rows[NEXT].label == "Hypothetical only"
    assert screen(terminated=None, record=OLD, **kwargs)[CURRENT].label == "Needs confirmation"
    closed = screen(terminated=True, **kwargs)
    assert closed[OLD].label == "Hypothetical only"
    assert closed[CURRENT].label == "Current record"
    assert "terminated" in " ".join(closed[CURRENT].reasons)


@pytest.mark.parametrize(
    "bad",
    [
        {"attended": ["2024-2026"]},
        {"major_change": "Autumn 2024"},
        {"exceptions": {"2024-25": "letter"}},
        {"complete": "yes"},
    ],
)
def test_ambiguous_or_malformed_history_is_rejected(bad):
    with pytest.raises(ValidationError):
        Timeline(**bad)


def previous_edition():
    degree = catalog(CURRENT).model_copy(deep=True)
    degree.year = NEXT
    for source in degree.sources:
        source.edition = NEXT
    return degree


def test_diff_ignores_order_and_evidence_metadata():
    previous = previous_edition()
    previous.rules.reverse()
    for rule in previous.rules:
        rule.courses.reverse()
        rule.bundles.reverse()
        rule.locator = "Earlier source"
    previous.exclusions[0].reverse()
    assert difference(previous, catalog(CURRENT)).changes == []


def test_diff_reports_structure_thresholds_and_new_branch():
    previous = previous_edition()
    previous.framework = "areas_a_to_e"
    previous.pathways.pop("cyber")
    previous.progression = ["CSE 1322L"]
    for rule in previous.rules:
        if rule.id == "field.CSE1322L":
            rule.grade = "B"
        if rule.id in {"major.CS3305", "major.CS3502", "major.CS3503", "major.CS4850"}:
            rule.group = "additional"
    report = difference(previous, catalog(CURRENT))
    assert (report.before, report.after) == (NEXT, CURRENT)
    assert ("Additional hours", "12", "0") in {
        (c.subject, c.before, c.after) for c in report.changes if c.kind == "group"
    }
    assert ("Major hours", "28", "40") in {
        (c.subject, c.before, c.after) for c in report.changes if c.kind == "group"
    }
    assert any(c.kind == "framework" and c.after == "Core IMPACTS" for c in report.changes)
    assert any(
        c.kind == "pathway" and c.branch == "cyber" and c.before is None for c in report.changes
    )
    assert any(
        c.kind == "progression" and c.before == "CSE 1322L" and c.after is None
        for c in report.changes
    )
    assert any(
        c.rule_id == "field.CSE1322L" and "grade B" in c.before and "grade C" in c.after
        for c in report.changes
    )


def test_diff_keeps_course_identity_separate_from_prefix_leads():
    previous = previous_edition()
    course = previous.courses.pop("AI 3642")
    course.code = "CS 3642"
    previous.courses[course.code] = course
    for rule in previous.pathways["ai"]:
        if rule.id == "electives.AI3642":
            rule.id = "electives.CS3642"
            rule.courses = [course.code]
            rule.title = course.title
    previous.courses["CS 3305"].credits = 2
    report = difference(previous, catalog(CURRENT))
    courses = {c.subject: c for c in report.changes if c.kind == "course"}
    assert courses["AI 3642"].before is None and courses["CS 3642"].after is None
    assert "2 credits" in courses["CS 3305"].before and "3 credits" in courses["CS 3305"].after
    assert [
        (c.before, c.after)
        for c in report.changes
        if c.kind == "prefix" and "unconfirmed" in c.subject
    ] == [("CS 3642", "AI 3642")]


def test_changed_course_lists_without_inventory_delta_and_shared_rule_ids():
    previous = previous_edition()
    for branch in ("data", "ai"):
        previous.pathways[branch][-1].id = "choice"
    newer = previous.model_copy(deep=True)
    choice = newer.pathways["ai"][-1]
    removed = choice.courses.pop()
    choice.courses.append("CS 3305")
    newer.pathways["data"][-1].grade = "B"
    changes = difference(previous, newer).changes
    assert len(changes) == 2
    assert any(
        c.branch == "ai" and c.kind == "candidates" and c.before == removed and c.after == "CS 3305"
        for c in changes
    )
    assert any(c.branch == "data" and c.kind == "rule" and "grade B" in c.after for c in changes)


def test_diff_reports_sequences_even_when_same_candidates_remain():
    previous = previous_edition()
    rule = next(r for r in previous.rules if r.id == "core.science")
    rule.bundles.remove(["BIOL 1107", "BIOL 1107L", "BIOL 1108", "BIOL 1108L"])
    changes = difference(previous, catalog(CURRENT)).changes
    assert len(changes) == 1
    assert changes[0].kind == "sequence" and changes[0].before is None
    assert changes[0].after == "BIOL 1107 + BIOL 1107L + BIOL 1108 + BIOL 1108L"


def test_quota_topic_carryover_and_exclusion_changes():
    previous = previous_edition()
    quota = previous.pathways["general"][0]
    quota.min_cs, quota.max_other, quota.count = 0, 0, 5
    previous.pathways["ai"][-1].topic_for = ["CS 4491"]
    next(r for r in previous.rules if r.id == "carry.science").donor = "core.applied"
    previous.exclusions.remove(["PHYS 1112L", "PHYS 2212L"])
    changes = difference(previous, catalog(CURRENT)).changes
    old = {c.rule_id: c.before for c in changes if c.kind == "rule"}
    assert (
        "at most 0 other hours" in old["electives.general"]
        and "5 courses" in old["electives.general"]
    )
    assert "CS 4491" in old["electives.ai"]
    assert "core.applied" in old["carry.science"]
    assert any(c.kind == "exclusions" and c.after == "PHYS 1112L + PHYS 2212L" for c in changes)


def test_rule_renames_do_not_create_prefix_leads_for_unchanged_courses():
    previous = previous_edition()
    for rule in previous.rules:
        if rule.group == "core":
            rule.id = "old." + rule.id
        if rule.donor:
            rule.donor = "old." + rule.donor
    assert not any(c.kind == "prefix" for c in difference(previous, catalog(CURRENT)).changes)


def test_title_only_leads_are_bidirectional_and_separate_from_number_matches():
    older, newer = catalog("2017-2018"), catalog("2018-2019")
    for left, right in [(older, newer), (newer, older)]:
        changes = difference(left, right).changes
        titles = {c.before: c.after for c in changes if c.kind == "title"}
        expected = {"CS 3304": "CS 3305", "CS 3501": "CS 3503"}
        if left == newer:
            expected = {v: k for k, v in expected.items()}
        assert titles == expected
        assert all("Equivalence unconfirmed" in c.subject for c in changes if c.kind == "title")
        language = next(c for c in changes if {c.before, c.after} == {"HEBR 1002", "CHIN 1002"})
        assert language.kind == "prefix"
        assert all(
            s in language.subject
            for s in ("Hebrew", "Chinese", "Shared number only", "unconfirmed")
        )


def test_a_credit_restriction_is_distinct_from_a_title_match():
    changes = difference(catalog("2017-2018"), catalog("2019-2020")).changes
    language = next(c for c in changes if c.before == "CHNS 1002" and c.after == "CHIN 1002")
    assert language.kind == "prefix" and "Credit counts once" in language.subject
    assert "Check the requirement in each edition" in language.subject
