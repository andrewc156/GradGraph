"""Core T allows distinct one-hour labs as additional coursework in 2025 and 2026."""

from itertools import combinations

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.catalog import catalog
from packages.planner.records import Attempt

MODERN = ["2025-2026", "2026-2027"]
LABS = ["CHEM 1151L", "CHEM 1211L", "PHYS 1112L"]


def with_labs(year, first, extra):
    record = passing_record(year)
    record.attempts = [a for a in record.attempts if not a.course.startswith("BIOL")]
    for code in first + extra:
        hours = 1 if code.endswith("L") else 4 if code.endswith("K") else 3
        record.attempts.append(
            Attempt(
                id=code.replace(" ", ""), course=code, credits=hours, grade="C", term="Fall 2026"
            )
        )
    return record


def progress(result, rule_id):
    return next(p for p in result.progress if p.rule.id == rule_id)


@pytest.mark.parametrize("year", MODERN)
@pytest.mark.parametrize("first", [["GEOG 1112K"], ["BIOL 1107", "BIOL 1107L"]])
def test_a_full_lab_and_three_additional_one_hour_labs_meet_only_the_core(year, first):
    record = with_labs(year, first, LABS)
    view = allocate(record)
    assert view.validated and not view.complete and view.earned == 119
    science = progress(view, "core.science")
    assert science.applied == 7 and science.state == "met"
    assert {e.course for e in science.evidence} == set(first + LABS)
    assert not progress(view, "carry.science").applied and view.applied == 119
    assert not check_audit(record, view)


@pytest.mark.parametrize("year", MODERN)
@pytest.mark.parametrize(
    "first,extra",
    [
        (["BIOL 1107"], LABS + ["CHEM 1212L"]),
        (["BIOL 1107", "BIOL 1107L"], LABS[:2]),
        (["GEOG 1112K"], ["PHYS 1111L", "PHYS 2211L", "BIOL 1108L"]),
    ],
)
def test_additional_labs_do_not_replace_the_first_pair_or_override_exclusions(year, first, extra):
    view = allocate(with_labs(year, first, extra))
    assert view.validated and not view.complete
    assert progress(view, "core.science").state != "met"


def test_earlier_stem_core_still_needs_two_four_hour_labs():
    result = allocate(with_labs("2024-2025", ["BIOL 1107", "BIOL 1107L"], LABS))
    assert result.validated and progress(result, "core.science").state != "met"


@pytest.mark.parametrize("year", MODERN)
def test_all_ten_physical_and_biological_lab_choices_are_available(year):
    courses = [
        "BIOL 1107L",
        "BIOL 1108L",
        "CHEM 1151L",
        "CHEM 1152L",
        "CHEM 1211L",
        "CHEM 1212L",
        "PHYS 1111L",
        "PHYS 1112L",
        "PHYS 2211L",
        "PHYS 2212L",
    ]
    for extra in combinations(courses, 3):
        record = with_labs(year, ["GEOG 1112K"], list(extra))
        view = allocate(record)
        allowed = not any({f"PHYS 11{i}L", f"PHYS 22{i}L"} <= set(extra) for i in [11, 12])
        assert view.validated
        assert (progress(view, "core.science").state == "met") == allowed, extra
    route = next(r for r in catalog(year).rules if r.id == "core.science").lab_route
    assert ("CSE 1321L" in route.one_hour) == (year == "2026-2027")
