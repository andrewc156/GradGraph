"""Possible K credit prompts never constitute credit or permission."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.catalog import CURRENT
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def entry(code, origin="transfer", grade="C", **kw):
    return Attempt.model_validate(
        {
            "id": code.replace(" ", ""),
            "course": code,
            "term": "Fall 2026",
            "grade": grade,
            "origin": origin,
            "accepted": True,
            "credits": 4 if code in {"MATH 1179", "MATH 1190", "MATH 2202"} else 3,
            **kw,
        }
    )


def review(*rows, **kw):
    return audit(AuditRequest(attempts=list(rows), **kw)).k_credit


@pytest.mark.parametrize(
    ("code", "targets"),
    [
        ("MATH 1113", ["MATH 1111"]),
        ("MATH 1160", ["MATH 1111"]),
        ("MATH 1179", ["MATH 1113"]),
        ("MATH 1190", ["MATH 1113"]),
        ("MATH 2202", ["MATH 1113", "MATH 1190"]),
        ("ENGL 1102", ["ENGL 1101"]),
        ("CHIN 1002", ["CHIN 1001"]),
        ("SPAN 2002", ["SPAN 1001", "SPAN 1002", "SPAN 2001"]),
    ],
)
def test_initial_evaluation_never_assumes_a_posting(code, targets):
    row = entry(code)
    result = audit(AuditRequest(attempts=[row]))
    assert result.posted.earned == row.credits and result.posted.applied <= row.credits
    assert result.posted.resident == 0
    (lead,) = result.k_credit
    assert lead.course == code and lead.targets == targets and "transfer" in lead.detail.lower()
    assert lead.source in result.sources
    page = 104 if code.startswith("MATH") else 106
    assert lead.source.url.endswith(f"#page={page}")
    assert lead.source.edition == CURRENT and lead.source.review_state == "checked"


@pytest.mark.parametrize("grade", ["A", "D", "F", "W", "V", "I", "NA", "K"])
@pytest.mark.parametrize(
    ("advanced", "prior"),
    [("ENGL 1102", "ENGL 1101"), ("MATH 1190", "MATH 1113"), ("CHIN 1002", "CHIN 1001")],
)
def test_any_attempt_in_the_target_closes_the_lead(grade, advanced, prior):
    old = entry(prior, "KSU", grade, term="Spring 2026")
    assert all(prior not in lead.targets for lead in review(old, entry(advanced)))


@pytest.mark.parametrize("origin", ["transfer", "KSU", "other", "exam"])
@pytest.mark.parametrize("code", ["ENGL 1102", "MATH 2202", "MATH 1190", "SPAN 2002"])
def test_only_the_corresponding_credit_route_applies(origin, code):
    expected = (
        origin == "transfer"
        or origin == "KSU"
        and code in {"MATH 1190", "SPAN 2002"}
        or origin == "exam"
        and code == "MATH 1190"
    )
    result = review(entry(code, origin, "K" if origin == "exam" else "B"))
    assert bool(result) == expected
    if origin == "KSU" and expected:
        assert "placement" in result[0].detail.lower()
    if origin == "exam" and expected:
        assert "exam" in result[0].detail.lower()


@pytest.mark.parametrize("code", ["MATH 1190", "ENGL 1102", "SPAN 2002"])
def test_a_projection_including_a_does_not_prompt_or_award_k_credit(code):
    rows = [entry(code, "transfer", "A", status="in_progress")]
    result = audit(AuditRequest(attempts=rows))
    assert result.conditional.earned == rows[0].credits
    assert result.posted.earned == 0 and result.k_credit == []
    assert not review(entry(code, term="Summer 2027"))
    assert not review(entry(code, "transfer", "D"))
    assert not review(entry(code, "transfer", "C", accepted=None))
    assert not review(entry(code, "transfer", "C", accepted=False))
    assert not review(entry(code, "KSU", "K"))
    assert not review(entry(code, "transfer", "T", approved=True, evidence="Synthetic evaluation"))


def test_lower_math_credit_and_an_attempt_are_distinct_for_transfer_exam_and_placement():
    earlier = entry("MATH 1001", "KSU", "W", term="Summer 2026")
    transfer = entry("MATH 1190")
    exam = entry("MATH 1190", "exam", "K")
    placed = entry("MATH 1190", "KSU")
    assert review(earlier, transfer)[0].targets == ["MATH 1113"]
    assert not review(earlier, exam)
    earlier.grade = "D"
    assert not review(earlier, transfer)
    assert review(earlier, placed)[0].targets == ["MATH 1113"]


def test_individual_target_attempts_and_course_completion_determine_scope():
    assert review(entry("MATH 1160", "KSU"))[0].targets == ["MATH 1111"]
    assert not review(entry("MATH 1160", "exam", "K"))
    leads = review(entry("SPAN 2002", "KSU"), entry("SPAN 1002", "KSU", "V"))
    assert leads[0].targets == ["SPAN 1001", "SPAN 2001"]
    assert "World Languages" in leads[0].detail
    assert not review(entry("CS 2002", "KSU"))
    assert not review(entry("ASL 2002", "KSU"))
    assert not review(entry("MATH 2202", "KSU"))


def test_one_prompt_per_target_and_language_is_stable_across_record_order():
    rows = [
        entry("MATH 1113", "KSU"),
        entry("MATH 1160", "KSU"),
        entry("SPAN 2002", "KSU"),
        entry("SPAN 1002", "KSU"),
    ]
    leads = review(*rows)
    targets = [c for lead in leads for c in lead.targets]
    assert sorted(targets) == ["MATH 1111", "SPAN 1001", "SPAN 2001"]
    assert leads == review(*reversed(rows))


def test_plan_replay_keeps_possible_credit_out_of_the_allocation_until_posted():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "ENGL 1101"]
    english = next(a for a in record.attempts if a.course == "ENGL 1102")
    english.origin, english.accepted = "transfer", True
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    assert audit(record).posted.applied == 117
    plan = solve_plan(req, repairs=False)
    assert plan.validated and [a.attempt.course for a in plan.assignments] == ["ENGL 1101"]
    assert any(q.targets == ["ENGL 1101"] for q in plan.k_credit)
    data = plan.model_dump(mode="json")
    assert not check_plan(req, data)
    data["k_credit"] = []
    assert any("K credit" in p for p in check_plan(req, data))
    record.attempts.append(
        entry("ENGL 1101", "KSU", "K", approved=True, evidence="Synthetic posted C minimum")
    )
    result = audit(record)
    assert not any(q.course == "ENGL 1102" for q in result.k_credit)
    assert result.posted.complete and result.posted.resident == 114
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not plan.assignments


@pytest.mark.parametrize(
    "subject",
    [
        "ARAB",
        "ASL",
        "CHIN",
        "FREN",
        "GRMN",
        "HEBR",
        "ITAL",
        "JAPN",
        "KOR",
        "LATN",
        "PORT",
        "RUSS",
        "SPAN",
        "WLC",
    ],
)
def test_advice_only_lists_published_same_language_sequences(subject):
    from packages.planner.directory import course_directory

    entries = course_directory(CURRENT).entries
    expected = [f"{subject} 1001"]
    for level in ["1002", "2001", "2002"]:
        code = f"{subject} {level}"
        item = entry(code, "KSU")
        if code not in entries:
            assert not review(item)
            continue
        (lead,) = review(item)
        assert lead.targets == expected
        assert all(entries[c].hours == [3] for c in lead.targets)
        expected.append(code)


def test_exam_credit_cannot_trigger_a_chain_of_assumed_awards():
    higher = entry("MATH 1190", "exam", "K")
    result = review(higher)
    assert [q.targets for q in result] == [["MATH 1113"]]
    assert not review(higher, entry("MATH 1113", "KSU", "K"))
    assert not review(higher, entry("MATH 1113", "KSU", None, status="in_progress"))
    assert review(higher, entry("MATH 1113", "KSU", None, status="planned")) == result


def test_math_lead_survives_a_short_horizon_and_uses_the_student_record():
    record = AuditRequest(attempts=[entry("MATH 2202")])
    plan = solve_plan(
        PlanRequest(record=record, settings={"start": "Fall 2027", "terms": 1}), repairs=False
    )
    assert not plan.validated and plan.status in {"infeasible", "incomplete"}
    assert plan.k_credit == audit(record).k_credit and len(plan.k_credit) == 1
