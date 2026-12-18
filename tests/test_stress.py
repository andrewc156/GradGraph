"""The long sweep has a fast integrity check in the standard suite."""

from collections import Counter

import pytest

from packages.planner.scenario import PlanRequest
from scripts.stress_plans import CASE_COUNT, problem, run_case


def test_all_scenarios_fit_the_public_api_and_cover_every_degree_pathway():
    assert CASE_COUNT == 256
    counts = Counter()
    for case in range(CASE_COUNT):
        req = PlanRequest.model_validate_json(problem(case).model_dump_json())
        counts[req.record.year, req.record.branch] += 1
        assert req.settings.seed == case
    assert len(counts) == 32
    assert len({y for y, _ in counts}) == 11
    assert set(counts.values()) == {8}


def test_synthetic_variants_are_reproducible_and_replay_a_complete_solve():
    req = problem(31)
    assert (req.record.year, req.record.branch) == ("2026-2027", "cyber")
    assert len(req.record.attempts) - len(problem(255).record.attempts) == 7
    before = req.model_dump_json()
    row = run_case(31)
    assert row["case"] == 31 and row["status"] in {"optimal", "feasible"}
    assert row["replayed"] and row["finish"]
    assert problem(31).model_dump_json() == before
    assert all(x not in row for x in ("record", "attempts", "approvals"))


@pytest.mark.parametrize("case", [-1, 256])
def test_reject_out_of_range_seeds(case):
    with pytest.raises(ValueError, match="case"):
        problem(case)
