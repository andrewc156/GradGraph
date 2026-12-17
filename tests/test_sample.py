import pytest
from pydantic import ValidationError

from packages.planner.sample import SampleRequest, solve_sample
from packages.planner.sample_check import check_sample


def placements(result):
    return {row.course: row.term for row in result.assignments}


def test_earliest_finish_overrides_soft_morning_penalty():
    request = SampleRequest()
    result = solve_sample(request)
    assert result.status == "optimal" and result.validated
    assert result.finish == 2
    assert placements(result) == {
        "CS 3305": 0,
        "CS 3502": 1,
        "CS 4504": 1,
        "CS 4306": 2,
        "CS 4308": 2,
        "CS 4850": 2,
    }
    assert {row.course: row.section for row in result.assignments if row.section} == {
        "CS 3305": "MW 09:00"
    }
    assert "13:00" in result.explanation and "work" in result.explanation
    assert check_sample(request, result.model_dump(mode="json")) == []


@pytest.mark.parametrize("hard", [True, False])
def test_without_work_the_afternoon_section_preserves_fall(hard):
    result = solve_sample(SampleRequest(work=False, hard_mornings=hard))
    assert result.finish == 2 and result.validated
    assert (
        next(row.section for row in result.assignments if row.course == "CS 3305") == "TuTh 13:00"
    )


@pytest.mark.parametrize(
    "options,first,evidence",
    [
        ({"hard_mornings": True}, 1, ["09:00", "10:00", "13:00", "work"]),
        ({"pins": {"CS 3305": 1}}, 1, ["Summer 2027", "pinned"]),
        ({"summer": False}, 0, ["Summer 2027", "disabled"]),
    ],
)
def test_delay_follows_strict_prerequisite_chain(options, first, evidence):
    result = solve_sample(SampleRequest(**options))
    assert result.status == "optimal" and result.validated
    assert result.finish == 3
    terms = placements(result)
    assert [terms[c] for c in ("CS 3305", "CS 3502", "CS 4850")] == [first, 2, 3]
    assert result.rule_ids == ["prior-3305-3502", "prior-3502-4850"]
    for text in [
        *evidence,
        "Data Structures",
        "Operating Systems",
        "Senior Project",
        "Spring 2028",
    ]:
        assert text in result.explanation
    if not options.get("summer", True):
        assert 1 not in terms.values()


def test_pin_comparison_keeps_hard_mornings():
    result = solve_sample(SampleRequest(hard_mornings=True, pins={"CS 3305": 1}))
    assert result.finish == 3 and "same" in result.explanation


def test_infeasible_deadline_and_verified_repair_leave_request_intact():
    request = SampleRequest(hard_mornings=True, deadline=2)
    before = request.model_dump()
    result = solve_sample(request)
    assert result.status == "infeasible" and not result.validated
    assert result.finish is None and not result.assignments
    assert all(s in " ".join(result.conflicts) for s in ["10:00", "work", "Fall 2027"])
    assert result.repair_finish == 2
    assert request.model_dump() == before


@pytest.mark.parametrize(
    "options",
    [
        {"deadline": 1},
        {"summer": False, "pins": {"CS 3305": 1}},
        {"pins": {"CS 4850": 1}},
        {"pins": {"CS 3502": 2, "CS 4504": 1}},
        {"caps": [9, 6, 8, 9], "deadline": 2},
    ],
)
def test_softening_mornings_cannot_fix_unrelated_conflicts(options):
    result = solve_sample(SampleRequest(**options, hard_mornings=True))
    assert result.status == "infeasible" and result.conflicts
    assert result.repair_finish is None


def test_moving_only_algorithm_analysis_leaves_finish_unchanged():
    base = SampleRequest(caps=[9] * 4)
    original = solve_sample(base)
    moved = solve_sample(base.model_copy(update={"pins": {"CS 4306": 1}}))
    assert original.finish == moved.finish == 2
    assert placements(original)["CS 4306"] == 2
    assert placements(moved) == {**placements(original), "CS 4306": 1}
    assert "same" in moved.explanation


@pytest.mark.parametrize(
    "options",
    [
        {"pins": {"CS 9999": 1}},
        {"pins": {"CS 3305": -1}},
        {"deadline": 4},
        {"caps": [9, 6, 9]},
        {"caps": [9, -1, 9, 9]},
        {"hard_mornings": "false"},
    ],
)
def test_invalid_request(options):
    with pytest.raises(ValidationError):
        SampleRequest(**options)


@pytest.mark.parametrize(
    "course,changes",
    [
        ("CS 3305", {"section": None}),
        ("CS 3305", {"section": "TuTh 13:00"}),
        ("CS 3305", {"credits": 4}),
        ("CS 3305", {"course": "CS 4308"}),
        ("CS 3502", {"term": 2}),
        ("CS 4308", {"term": 0}),
        ("CS 4504", {"section": "MW 09:00"}),
        ("CS 4850", {"term": 1}),
    ],
)
def test_checker_rejects_corrupt_assignment(course, changes):
    request = SampleRequest()
    payload = solve_sample(request).model_dump(mode="json")
    next(row for row in payload["assignments"] if row["course"] == course).update(changes)
    assert check_sample(request, payload)


def test_checker_recomputes_finish_and_enforces_inputs():
    payload = solve_sample(SampleRequest()).model_dump(mode="json")
    for options in (
        {"summer": False},
        {"hard_mornings": True},
        {"deadline": 1},
        {"pins": {"CS 3305": 1}},
        {"caps": [9, 6, 8, 9]},
    ):
        assert check_sample(SampleRequest(**options), payload)
    payload["finish"] = 3
    assert check_sample(SampleRequest(), payload)
