"""Cross-check the grade estimator against the available letter-grade combinations."""

from itertools import product

import pytest
from pydantic import ValidationError

from packages.planner.gpa import GpaRequest, compute_gpa, posted_gpa
from packages.planner.records import Approval, Attempt


def row(key, course, grade, hours=3, term="Fall 2026", **kw):
    return Attempt(id=key, course=course, credits=hours, grade=grade, term=term, **kw)


def test_average_is_a_threshold_and_the_next_reachable_score_is_discrete():
    result = compute_gpa(
        GpaRequest(
            attempts=[row("past", "ENGL 1101", "B")],
            projected=[row("new", "ENGL 1102", "B", term="Spring 2027")],
            target=3.10,
        )
    )
    assert result.needed_average == 3.2
    for goal in [result.institutional_target, result.cumulative_target]:
        assert goal.graded_hours == 3
        assert goal.minimum_points == 10
        assert goal.attainable_points == 12


@pytest.mark.parametrize("target", [0, 1.5, 2.67, 3, 3.51, 4])
@pytest.mark.parametrize("external", [True, False])
def test_minimum_points_match_exact_enumeration_under_all_a_exclusions(target, external):
    attempts = [row("old", "CS 3305", "B"), row("math", "MATH 1190", "C", 4)]
    if external:
        attempts.append(
            row("away", "CS 3305", "A", term="Spring 2027", origin="transfer", accepted=True)
        )
    future = [
        row("repeat1", "CS 3305", None, term="Summer 2027", status="planned"),
        row("repeat2", "CS 3305", None, term="Fall 2027", status="planned"),
        row("lab", "CHEM 1211L", "B", 1, "Fall 2027"),
    ]
    result = compute_gpa(GpaRequest(attempts=attempts, projected=future, target=target))
    ids = {r.id for r in future}
    winners = {line.attempt_id for line in result.all_a.ledger if line.institutional}
    actual = {"institutional": [], "cumulative": []}
    for grades in product("ABCDF", repeat=len(future)):
        scenario = [
            a.model_copy(update={"grade": g, "status": "completed"})
            for a, g in zip(future, grades, strict=True)
        ]
        snapshot = posted_gpa(attempts + scenario)
        for basis, values in actual.items():
            included = [line for line in snapshot.ledger if getattr(line, basis)]
            if basis == "institutional" and {line.attempt_id for line in included} != winners:
                continue
            if getattr(snapshot, basis).gpa >= target:
                values.append(
                    sum(line.quality_points for line in included if line.attempt_id in ids)
                )
    for basis, values in actual.items():
        goal = getattr(result, f"{basis}_target")
        assert goal.attainable_points == min(values, default=None)
        assert goal.graded_hours == (4 if basis == "institutional" else 7)


def test_does_not_suggest_quality_points_from_ungraded_work():
    result = compute_gpa(GpaRequest(projected=[row("su", "CS 4491", "S")], target=3.3))
    assert result.institutional_target is None and result.cumulative_target is None


def test_published_programming_minimum_triggers_recheck_separately_from_gpa():
    lab = row("lab", "CSE 1322L", "C", 1)
    req = GpaRequest(year="2025-2026", projected=[lab])
    past = compute_gpa(req)
    assert past.recheck_attempt_ids == ["lab"]
    assert any("2025-2026" in note and "B" in note for note in past.notes)
    current = compute_gpa(GpaRequest(year="2026-2027", projected=[lab]))
    assert not current.recheck_attempt_ids
    assert past.projected == current.projected
    req.approvals = [
        Approval(kind="progression", courses=[lab.course], status="documented", evidence="Example")
    ]
    assert not compute_gpa(req).recheck_attempt_ids
    req.approvals[0].until = "Summer 2026"
    assert compute_gpa(req).recheck_attempt_ids == ["lab"]


def test_projection_cannot_create_a_topic_identity_apart_from_the_original_record():
    original = row("past", "AMST 4490", "A", term="Fall 2024")
    new = row("next", "AMST 4490", "B", repeatable=True, topic="New", evidence="Syllabus")
    with pytest.raises(ValidationError, match="repeatable"):
        GpaRequest(attempts=[original], projected=[new])
