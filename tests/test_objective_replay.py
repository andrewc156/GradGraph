"""Validate the structure of a lexicographic claim independently of its solver."""

from copy import deepcopy

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


@pytest.fixture(scope="module", params=["earliest", "trips", "balanced"])
def proof(request):
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "CS 4850"]
    req = PlanRequest(
        record=record,
        settings={
            "start": "Fall 2030",
            "terms": 2,
            "deadline": "Spring 2031",
            "objective": request.param,
        },
    )
    plan = solve_plan(req, repairs=False)
    assert plan.status == "optimal" and plan.validated
    raw = plan.model_dump(mode="json")
    assert not check_plan(req, raw)
    return req, raw


def test_a_reordered_proof_cannot_certify_a_different_priority(proof):
    req, raw = proof
    assert check_plan(req, raw | {"objectives": raw["objectives"][::-1]})


def partial(raw):
    witness = deepcopy(raw)
    witness.update(status="feasible", label="Best plan found")
    witness["audit"]["status"] = "feasible"
    for item in witness["objectives"][1:]:
        item.update(proven=False, bound=0)
    return witness


def test_incomplete_proof_must_be_a_prefix(proof):
    req, raw = proof
    candidate = partial(raw)
    assert not check_plan(req, candidate)
    candidate["objectives"][2] = raw["objectives"][2]
    assert check_plan(req, candidate)


def test_later_proof_cannot_claim_a_positive_bound_before_earlier_stage_finishes(proof):
    req, raw = proof
    candidate = partial(raw)
    next(stage for stage in candidate["objectives"][2:] if stage["value"])["bound"] = 1
    assert check_plan(req, candidate)


def test_feasible_and_optimal_are_consistent_with_all_the_proof_flags(proof):
    req, raw = proof
    assert check_plan(req, raw | {"status": "feasible"})
    assert check_plan(req, raw | {"audit": raw["audit"] | {"status": "infeasible"}})


@pytest.mark.parametrize("field,value", [("value", "0"), ("proven", "true"), ("bound", False)])
def test_json_scalars_in_a_proof_cannot_be_coerced(proof, field, value):
    req, raw = proof
    data = deepcopy(raw)
    next(o for o in data["objectives"] if not o["value"])[field] = value
    assert check_plan(req, data)
