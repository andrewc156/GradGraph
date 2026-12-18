"""A balanced ledger is insufficient proof that a placement is allowed."""

import os
from copy import deepcopy
from itertools import combinations, islice, product

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.records import Approval
from scripts.stress_plans import PATHWAYS

FULL = os.getenv("GRADGRAPH_ALL_CREDITS") == "1"


def invalid_exchanges(ledger):
    """Only exchange the same number of hours and leave the numerical totals intact."""
    for (i, left), (j, right) in combinations(enumerate(ledger.progress), 2):
        for (u, first), (v, second) in product(enumerate(left.evidence), enumerate(right.evidence)):
            if first.hours != second.hours or first.course == second.course:
                continue
            if left.rule.accepts(second.course) and right.rule.accepts(first.course):
                continue
            yield (i, u), (j, v)


def variants(items):
    return items if FULL else islice(items, 1)


@pytest.mark.parametrize(("year", "branch"), PATHWAYS)
def test_balanced_exchanges_do_not_prove_correct_placement(year, branch):
    request = passing_record(year, branch)
    result = allocate(request)
    assert result.validated and result.complete and result.applied == 120
    wire = result.model_dump(mode="json")
    assert not check_audit(request, wire)
    selected = list(variants(invalid_exchanges(result)))
    assert selected
    for (i, u), (j, v) in selected:
        changed = deepcopy(wire)
        a = changed["progress"][i]["evidence"][u]
        b = changed["progress"][j]["evidence"][v]
        for key in ("attempt_id", "course", "applied_as"):
            a[key], b[key] = b[key], a[key]
        assert check_audit(request, changed), (a, b)


@pytest.mark.parametrize(("year", "branch"), PATHWAYS)
def test_credit_totals_carryovers_and_waivers_are_replayed(year, branch):
    request = passing_record(year, branch)
    ledger = allocate(request)
    wire = ledger.model_dump(mode="json")
    for key in (
        "attempted",
        "earned",
        "resident",
        "applied",
        "remaining",
        "in_progress",
        "complete",
    ):
        forged = not wire[key] if key == "complete" else wire[key] + 1
        assert check_audit(request, wire | {key: forged}), key
    for item in ledger.progress:
        if item.rule.donor:
            downgraded = request.model_copy(deep=True)
            (part,) = item.evidence
            next(a for a in downgraded.attempts if a.id == part.attempt_id).grade = "D"
            assert check_audit(downgraded, wire), item.rule.id
        if item.rule.donor or item.rule.group == "free" or FULL:
            waived = request.model_copy(deep=True)
            waived.approvals.append(
                Approval(
                    kind="waiver",
                    status="documented",
                    rule=item.rule.id,
                    evidence="Synthetic waiver",
                )
            )
            assert check_audit(waived, wire), item.rule.id
            if item.rule.donor or item.rule.group == "free":
                updated = allocate(waived)
                assert updated.validated and updated.applied <= 120
                alternative = updated.model_dump(mode="json")
                assert not check_audit(waived, alternative)
                assert check_audit(request, alternative), item.rule.id


@pytest.mark.parametrize(("year", "branch"), PATHWAYS)
def test_authorities_and_pins_are_bound_to_the_specific_attempt(year, branch):
    request = passing_record(year, branch)
    ledger = allocate(request)
    wire = ledger.model_dump(mode="json")
    for pos, item in enumerate(ledger.progress):
        for index, allocation in variants(enumerate(item.evidence)):
            changed = deepcopy(wire)
            changed["progress"][pos]["evidence"][index]["authorization"] = "No such decision"
            assert check_audit(request, changed), item.rule.id
            wrong = next(
                p.rule.id
                for p in ledger.progress
                if not p.rule.donor
                and p.rule.id not in {item.rule.id, item.rule.donor}
                and not any(a.attempt_id == allocation.attempt_id for a in p.evidence)
            )
            locked = request.model_copy(deep=True)
            locked.allocation_pins[allocation.attempt_id] = wrong
            assert check_audit(locked, wire), (allocation.attempt_id, wrong)
