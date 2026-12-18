import pytest

from packages.planner.__main__ import run
from scripts.benchmark import WORKLOADS, verify


def test_sample_trial_requires_a_verified_six_course_solution():
    body = run(*WORKLOADS["sample"])
    assert verify("sample", body)["proof"] == "optimal"
    with pytest.raises(ValueError, match="Unverified"):
        verify("sample", body | {"validated": False})
    with pytest.raises(ValueError, match="six-course"):
        verify("sample", body | {"assignments": []})
    with pytest.raises(ValueError, match="six-course"):
        verify(
            "sample", body | {"assignments": [a | {"section": None} for a in body["assignments"]]}
        )


def test_first_year_trial_cannot_hide_an_unproven_bound_or_short_audit():
    body = run(*WORKLOADS["first_year"])
    proof = verify("first_year", body)
    assert proof["hours"] == 120
    assert proof["capacity_before_finish"] == 5 * 18 + 2 * 13 == 116
    assert proof["capacity_with_peak_16"] == 5 * 16 + 3 * 13 == 119
    assert proof["peak"] == 17
    assert body["loads"]["Spring 2029"] > 0 and body["loads"]["Summer 2029"] > 0
    assert max(body["loads"].values()) == 17
    assert proof["finish"] == "Summer 2029"
    for update in (
        {"status": "feasible"},
        {"finish_index": 6},
        {"loads": body["loads"] | {"Summer 2029": 0, "Fall 2029": body["loads"]["Summer 2029"]}},
        {
            "loads": body["loads"]
            | {
                "Summer 2027": 17,
                "Spring 2027": body["loads"]["Spring 2027"] + body["loads"]["Summer 2027"] - 17,
            }
        },
        {"objectives": [{"proven": False}]},
        {"audit": {"applied": 119}},
        {"loads": {}},
        {"loads": {str(i): 15 for i in range(8)}},
    ):
        with pytest.raises(ValueError):
            verify("first_year", body | update)


def test_comparison_requires_all_audits_and_a_separate_count_of_incomplete_projections():
    body = run(*WORKLOADS["comparison"])
    proof = verify("comparison", body)
    assert proof["proofs"] == {"optimal": 6, "incomplete": 5}
    rows = body["rows"]
    assert list(proof["applied"].values()) == [67, 67, 81, 81, 87, 90, 93, 93, 93, 93, 93]
    old_numbers = ["CS 1301", "CS 1302", "CS 3304", "CS 3501", "CS 4305"]
    labs = ["CS 3305L", "CS 3503L"]
    for row, missing in zip(
        rows[:5], [old_numbers, old_numbers, labs, labs, ["MATH 2332"]], strict=True
    ):
        for course in missing:
            assert any(f"{course} has no current offering" in q for q in row["questions"])
    assert all(r["eligibility"]["label"] == "Needs confirmation" for r in rows[:-1])
    assert rows[-1]["eligibility"]["label"] == "Current record"
    with pytest.raises(ValueError, match="Missing catalog"):
        verify("comparison", {"rows": rows[1:]})
    for update in (
        {"finish": "Fall 2027"},
        {"questions": []},
        {"status": "infeasible"},
        {"applied": None},
        {"applied": 93},
        {"delta": 0},
        {"remaining_load": 53},
        {"version_used": None},
    ):
        with pytest.raises(ValueError):
            verify("comparison", {"rows": [rows[0] | update, *rows[1:]]})
    for update in (
        {"validated": False},
        {"finish": "Fall 2027"},
        {"applied": 93, "remaining_load": 27, "delta": 0},
        {"remaining_load": 29},
    ):
        with pytest.raises(ValueError):
            verify("comparison", {"rows": [*rows[:5], rows[5] | update, *rows[6:]]})
    with pytest.raises(ValueError):
        verify("comparison", {"rows": [*rows[:-1], rows[-1] | {"validated": False}]})
