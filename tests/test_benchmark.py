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


def test_first_year_trial_cannot_hide_an_unproven_bound_or_short_audit():
    body = run(*WORKLOADS["first_year"])
    proof = verify("first_year", body)
    assert proof["hours"] >= 120
    assert proof["finish"] == "Summer 2029"
    for update in (
        {"status": "feasible"},
        {"objectives": [{"proven": False}]},
        {"audit": {"applied": 119}},
        {"loads": {}},
    ):
        with pytest.raises(ValueError):
            verify("first_year", body | update)


def test_comparison_requires_all_audits_and_a_separate_count_of_incomplete_projections():
    body = run(*WORKLOADS["comparison"])
    proof = verify("comparison", body)
    assert proof["proofs"] == {"optimal": 6, "incomplete": 5}
    rows = body["rows"]
    with pytest.raises(ValueError, match="Missing catalog"):
        verify("comparison", {"rows": rows[1:]})
    for update in (
        {"finish": "Fall 2027"},
        {"questions": []},
        {"status": "infeasible"},
        {"applied": None},
        {"version_used": None},
    ):
        with pytest.raises(ValueError):
            verify("comparison", {"rows": [rows[0] | update, *rows[1:]]})
    with pytest.raises(ValueError):
        verify("comparison", {"rows": [*rows[:-1], rows[-1] | {"validated": False}]})
