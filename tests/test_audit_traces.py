"""The audit preserves stated grades and reconciles waived and replacement hours."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, allocate, audit
from packages.planner.audit_check import check_audit
from packages.planner.records import Approval, Attempt


@pytest.mark.parametrize("grade", ["NA", "W", "W#", "WM", "V", "U", "WF", "F"])
def test_a_recorded_nonpass_never_turns_into_a_conditional_b(grade):
    row = Attempt(
        id="withdraw",
        course="CS 3502",
        term="Fall 2026",
        credits=3,
        status="in_progress",
        grade=grade,
    )
    result = audit(AuditRequest(attempts=[row]))
    assert not result.posted.applied
    assert not result.conditional.earned and not result.conditional.applied
    assert row.grade == grade


@pytest.mark.parametrize("grade", [None, "IP", "NR", "I"])
def test_only_ungraded_unposted_work_is_assumed_to_pass(grade):
    row = Attempt(
        id="active",
        course="CS 3502",
        term="Fall 2026",
        credits=3,
        status="in_progress",
        grade=grade,
    )
    result = audit(AuditRequest(attempts=[row]))
    assert not result.posted.applied
    assert result.conditional.earned == result.conditional.applied == 3
    assert row.grade == grade


def test_unevaluated_nonletter_pass_earns_credit_without_clearing_the_major_minimum():
    row = Attempt(
        id="pending",
        course="CS 3502",
        term="Fall 2026",
        credits=3,
        status="planned",
        origin="transfer",
        accepted=True,
        grade="T",
    )
    result = audit(AuditRequest(attempts=[row]))
    item = next(p for p in result.conditional.progress if p.rule.id == "major.CS3502")
    assert item.state == "review"
    assert result.conditional.earned == 3 and not result.posted.earned
    assert any("whether T meets" in issue for issue in item.issues)


def test_waived_rule_trace_identifies_the_documented_decision_without_adding_hours():
    req = passing_record("2026-2027")
    key = "major.CS4850"
    req.approvals = [
        Approval(kind="waiver", rule=key, status="pending"),
        Approval(kind="waiver", rule=key, status="documented", evidence="Synthetic decision"),
    ]
    view = allocate(req)
    assert view.complete and view.applied == 120
    stat = {p.rule.id: p for p in view.progress}
    waiver = stat[key]
    assert waiver.waiver_approval == 2
    assert waiver.state == "waived" and waiver.missing == waiver.applied == 0
    assert stat["free"].applied == 8 and stat["free"].rule.waiver_hours == {key: 3}
    assert sum(p.rule.hours for p in view.progress if p.state != "waived") == 120
    waiver.waiver_approval = 1
    assert any("waiver" in e for e in check_audit(req, view.model_dump(mode="json")))
