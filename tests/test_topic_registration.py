"""Current registration for the courses with reviewed distinct-topic credit."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.enrollment import enrollment_check, rulebook
from packages.planner.plan_check import check_plan
from packages.planner.records import REPEATS, Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

TERM = "Spring 2027"
CYBR = "CYBR 4490"
TOPIC = "Synthetic topic"


def decision(code, topic=""):
    return Approval(
        kind="permission",
        courses=[code],
        status="documented",
        evidence="Synthetic verification of registration conditions",
        topic=topic,
    )


def test_every_current_repeatable_topic_has_independent_enrollment_conditions():
    entries = rulebook().courses
    for code, policy in REPEATS["2026-2027"].items():
        entry = entries[code]
        assert entry.repeatable and entry.coverage == "current"
        assert sorted({entry.credits, *entry.variable}) == policy.hours


@pytest.mark.parametrize(
    "code,prior",
    [
        ("ASIA 3780", "ENGL 1102"),
        ("BLCK 4040", "ENGL 1102"),
        ("BLCK 4490", "ENGL 1101"),
        ("LALS 4490", "LALS 1102"),
        ("TPS 3223", "TPS 2203"),
        ("TPS 3243", "TPS 3223"),
    ],
)
def test_prior_course_cannot_be_replaced_by_permission(code, prior):
    row = Attempt(id="past", course=prior, term="Fall 2026", grade="C", credits=3)
    assert enrollment_check(code, TERM, [row], []).qualified
    assert not enrollment_check(
        code, TERM, [row.model_copy(update={"term": TERM})], [decision(code)]
    ).qualified
    row.grade = "D"
    assert not enrollment_check(code, TERM, [row], [decision(code)]).qualified


@pytest.mark.parametrize("code", ["PAX 3780", "PAX 4490", "RELS 3780", "RELS 4490", "ISD 3002"])
def test_open_course_has_no_extra_clearance(code):
    assert enrollment_check(code, TERM, [], []).qualified


@pytest.mark.parametrize("code", ["TPS 1500", "TPS 2203", "LDRS 4490", "LDT 4490", "TPS 4490"])
def test_restriction_requires_specific_clearance(code):
    assert not enrollment_check(code, TERM, [], []).qualified
    assert enrollment_check(code, TERM, [], [decision(code)]).qualified


@pytest.mark.parametrize("code,prior", [("TPS 3403", "TPS 1500"), ("TPS 4323", "TPS 3403")])
def test_theatre_major_clearance_and_course_both_required(code, prior):
    row = Attempt(id="past", course=prior, term="Fall 2026", grade="C", credits=3)
    assert not enrollment_check(code, TERM, [], [decision(code)]).qualified
    assert not enrollment_check(code, TERM, [row], []).qualified
    assert enrollment_check(code, TERM, [row], [decision(code)]).qualified


@pytest.mark.parametrize("local", [True, False])
def test_cybersecurity_uses_institutional_standing_philosophy_uses_total_hours(local):
    rows = []
    for a in passing_record("2020-2021").attempts:
        rows.append(a)
        if a.course == "SWE 3313":
            break
    assert sum(r.credits for r in rows) == 59
    clear = [decision(CYBR, TOPIC)]
    assert not enrollment_check(CYBR, TERM, rows, clear, topic=TOPIC).qualified
    assert not enrollment_check("PHIL 4450", TERM, rows, []).qualified
    rows.append(
        Attempt(
            id="sixty",
            course="MUSI 1144",
            credits=1,
            term="Fall 2024",
            grade="A",
            origin="KSU" if local else "transfer",
            accepted=True,
        )
    )
    assert enrollment_check("PHIL 4450", TERM, rows, []).qualified
    assert enrollment_check(CYBR, TERM, rows, clear, topic=TOPIC).qualified == local
    for approvals in [[], [decision(CYBR)], [decision(CYBR, "Different")]]:
        proof = enrollment_check(CYBR, TERM, rows, approvals, topic=TOPIC)
        assert not proof.qualified and "Cybersecurity major" in " ".join(proof.unmet)


def test_two_confirmed_variable_topics_fill_a_five_hour_gap_only_with_both_clearances():
    record = passing_record("2020-2021")
    record.attempts = [a for a in record.attempts if a.course not in {"ARCH 1000", "PSYC 1101"}]
    assert sum(r.credits for r in record.attempts) == 115
    record.as_of = "Fall 2026"
    for i, (topic, term, hours) in enumerate([("One", TERM, 2), ("Two", "Summer 2027", 3)]):
        record.attempts.append(
            Attempt(
                id="special" + str(i),
                course=CYBR,
                term=term,
                credits=hours,
                status="planned",
                topic=topic,
                repeatable=True,
                evidence="Distinct content on file",
            )
        )
        record.approvals.append(decision(CYBR, topic))
    req = PlanRequest(
        record=record,
        settings={
            "start": TERM,
            "terms": 2,
            "assume_offered": [{"course": CYBR, "term": t} for t in [TERM, "Summer 2027"]],
        },
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated and sum(plan.loads.values()) == 5 and plan.audit.earned == 120
    assert not check_plan(req, plan.model_dump(mode="json"))
    record.approvals.pop()
    assert not solve_plan(req, repairs=False).validated
