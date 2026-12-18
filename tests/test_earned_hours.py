"""Hour prerequisites use the published unit and the start of the enrollment term."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.enrollment import enrollment_check
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TERM = "Fall 2030"


def credits(n, **changes):
    triples = [a for a in passing_record(CURRENT).attempts if a.credits == 3]
    assert n <= len(triples)
    return [a.model_copy(update=changes) for a in triples[:n]]


@pytest.mark.parametrize(
    "code,hours,page",
    [("HIST 3304", 30, 1086), ("HIST 3305", 30, 1086), ("HIST 4503", 45, 1104)],
)
def test_earned_credit_threshold_is_not_institutional_class_standing(code, hours, page):
    rows = credits(hours // 3, origin="transfer", accepted=True)
    proof = enrollment_check(code, TERM, rows, [])
    assert proof.qualified, proof.unmet
    assert proof.source.url.endswith(f"#page={page}")
    assert f"{hours} earned hours" in proof.condition
    rows[-1].accepted = False
    missed = enrollment_check(code, TERM, rows, [])
    assert not missed.qualified and f"{hours - 3} counted" in missed.unmet[0]


@pytest.mark.parametrize(
    "changes",
    [
        {"grade": "W"},
        {"grade": "F"},
        {"grade": "IP"},
        {"term": TERM},
        {"term": "Spring 2031"},
        {"credits": 7},
        {"origin": "exam", "accepted": None, "grade": "K"},
    ],
)
def test_unearned_unverified_or_concurrent_work_never_satisfies_an_hour_gate(changes):
    rows = credits(10)
    rows[-1] = rows[-1].model_copy(update=changes)
    result = enrollment_check("HIST 3304", TERM, rows, [])
    assert not result.qualified and "27 counted" in result.unmet[0]


def test_earned_hours_are_not_double_counted_for_a_repeat_or_a_shared_credit_group():
    rows = credits(9)
    rows.append(rows[0].model_copy(update={"id": "repeat", "grade": "A", "term": "Spring 2030"}))
    blocked = enrollment_check("HIST 3304", TERM, rows, [])
    assert not blocked.qualified and "27 counted" in blocked.unmet[0]
    rows = credits(8)
    for code in ("MATH 1179", "MATH 1190"):
        rows.append(Attempt(id=code[5:], course=code, grade="A", term="Spring 2030", credits=4))
    blocked = enrollment_check("HIST 3304", TERM, rows, [])
    assert not blocked.qualified and "28 counted" in blocked.unmet[0]


def test_junior_standing_is_earned_ksu_instruction_and_requires_sixty_hours():
    rows = credits(20)
    accepted = enrollment_check("IT 4493", TERM, rows, [])
    assert accepted.qualified and "60 earned institutional hours" in accepted.condition
    assert accepted.source.url.endswith("#page=1211")
    rows[-1].origin, rows[-1].accepted = "transfer", True
    result = enrollment_check("IT 4493", TERM, rows, [])
    assert not result.qualified and "57 counted" in result.unmet[0]
    assert enrollment_check("HIST 4503", TERM, rows, []).qualified


def test_verified_history_commitment_appears_in_the_plan_and_the_replay():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "CS 4850"]
    current = Attempt(
        id="history",
        course="HIST 3304",
        credits=3,
        grade="B",
        term=TERM,
        status="in_progress",
    )
    record.attempts.append(current)
    req = PlanRequest(record=record, settings={"start": TERM, "terms": 3})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.finish == TERM, (plan.status, plan.limits)
    assert plan.loads[TERM] == 6
    assert {a.attempt.course for a in plan.assignments} == {"CS 4850", "HIST 3304"}
    saved = plan.model_dump(mode="json")
    assert check_plan(req, saved) == []
    saved["assignments"] = [a for a in saved["assignments"] if a["attempt"]["id"] != "history"]
    saved["loads"][TERM] = 3
    assert "Plan omitted a fixed commitment" in check_plan(req, saved)


def test_projected_work_only_opens_next_term_and_must_earn_credit():
    record = passing_record(CURRENT)
    for a in [r for r in record.attempts if r.credits == 3][:21]:
        a.origin, a.accepted = "transfer", True
    assert sum(a.credits for a in record.attempts if a.instruction) == 57
    req = PlanRequest(
        record=record,
        settings={"start": TERM, "terms": 1, "requested": ["IT 4493"]},
    )
    assert solve_plan(req, repairs=False).status == "infeasible"
    req.settings.terms = 2
    plan = solve_plan(req, repairs=False)
    assert plan.validated, (plan.status, plan.limits)
    assert plan.loads == {TERM: 3, "Spring 2031": 3}
    assert plan.assignments[-1].attempt.course == "IT 4493"
    assert not check_plan(req, plan.model_dump(mode="json"))
