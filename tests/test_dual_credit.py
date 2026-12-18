"""Count allowed combinations, distinguish GPA, and honor explicit credit decisions."""

from itertools import combinations, product

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT, credit_conflicts, policy_sources
from packages.planner.enrollment import enrollment_check
from packages.planner.gpa import posted_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

LEAN = ("ENGR 3407", "IET 3407", "ISYE 3407")
MGT = ("MGT 4001", "MGT 4002", "MGT 4160", "MGT 4170")
GLOBAL = ("MGT 4476", "MKTG 4476")


def grade(code, mark="B", **changes):
    return Attempt.model_validate(
        {
            "id": code.replace(" ", ""),
            "course": code,
            "credits": 4 if code.startswith("MATH 11") else 3,
            "term": "Fall 2022" if code in LEAN[1:] else "Fall 2026",
            "grade": mark,
        }
        | changes
    )


def retain(first, other):
    return Approval(
        kind="duplicate",
        courses=[first, other],
        status="documented",
        evidence="Synthetic registrar decision",
    )


def counted(snapshot):
    return {line.course for line in snapshot.ledger if line.earned_hours}


def test_active_policy_for_explicit_course_exclusions_is_checked_and_dated():
    pairs = {(a[0], b[0]) for a, b in credit_conflicts()}
    expected = {GLOBAL, *product(LEAN[:1], LEAN[1:]), *product(MGT[:2], MGT[2:])}
    assert expected <= pairs
    assert LEAN[1:] not in pairs
    for pair in expected:
        (source,) = (s for s in policy_sources() if pair in s.exclusions)
        assert source.edition == CURRENT and source.review_state == "checked"
        assert source.content_hash and "#page=" in source.url


@pytest.mark.parametrize(("codes", "boundary"), [(LEAN, 1), (MGT, 2), (GLOBAL, 1)])
def test_every_absent_failed_and_passing_combination_against_exhaustive_credit_subsets(
    codes, boundary
):
    # A grade can differ from its neighbor. The best individual grade
    # need not belong to the best simultaneous set.
    for values in product((None, "F", "C", "A"), repeat=len(codes)):
        rows = [grade(code, mark) for code, mark in zip(codes, values, strict=True) if mark]
        points = {a.course: {"F": 0, "C": 2, "A": 4}[a.grade] for a in rows}
        valid = []
        for length in range(len(rows) + 1):
            for choice in combinations(sorted(c for c in points if points[c]), length):
                if any(
                    x in choice and y in choice for x in codes[:boundary] for y in codes[boundary:]
                ):
                    continue
                valid.append((length, sum(points[c] for c in choice), choice))
        best = max(valid)
        for ordered in (rows, rows[::-1]):
            snapshot = posted_gpa(ordered)
            assert counted(snapshot) == set(best[2]), (codes, values)
            assert snapshot.earned_hours == snapshot.qualifying_hours == best[0] * 3
            assert snapshot.institutional == snapshot.cumulative
            assert snapshot.institutional.quality_points == 3 * sum(points.values())
            assert snapshot.institutional.hours == 3 * len(rows)


def test_overlapping_credits_are_not_transitive_and_prompt_review_for_the_remaining_titles():
    rows = [grade(c, mark) for c, mark in zip(LEAN, ("A", "B", "C"), strict=True)]
    result = audit(AuditRequest(attempts=rows))
    assert result.posted.earned == 6
    assert any("ENGR 3407" in note and "Omitted" in note for note in result.posted.review)
    assert any(
        c.id == "dual_credit" and "IET 3407" in c.detail and "ISYE 3407" in c.detail
        for c in result.checks
    )
    snapshot = posted_gpa(rows, approvals=[retain(LEAN[0], LEAN[1])])
    assert counted(snapshot) == {LEAN[0]} and snapshot.institutional.hours == 9


@pytest.mark.parametrize(("first", "second"), [GLOBAL, ("MATH 1179", "MATH 1190"), LEAN[:2]])
def test_a_documented_retention_supersedes_the_models_grade_preference(first, second):
    rows = [grade(first, "C"), grade(second, "A")]
    assert counted(posted_gpa(rows)) == {second}
    decision = retain(first, second)
    snapshot = posted_gpa(rows, approvals=[decision])
    assert counted(snapshot) == {first}
    assert not snapshot.ambiguities
    assert "Documented duplicate" in snapshot.ledger[1].reason
    assert snapshot.institutional.hours == sum(a.credits for a in rows)
    decision.status = "pending"
    assert counted(posted_gpa(rows, approvals=[decision])) == {second}


def test_credit_decision_on_physics_preserves_matching_labs():
    rows = [
        grade("PHYS 1111", "C"),
        grade("PHYS 1111L", "C", credits=1),
        grade("PHYS 2211", "A"),
        grade("PHYS 2211L", "A", credits=1),
    ]
    snapshot = posted_gpa(rows, approvals=[retain("PHYS 1111", "PHYS 2211")])
    assert counted(snapshot) == {"PHYS 1111", "PHYS 1111L"}
    assert snapshot.institutional.hours == 8


def test_confirmed_external_c_beats_a_d_without_creating_quality_points():
    rows = [
        grade(
            GLOBAL[0], "T", origin="transfer", accepted=True, approved=True, evidence="Synthetic"
        ),
        grade(GLOBAL[1], "D"),
    ]
    result = posted_gpa(rows)
    assert counted(result) == {GLOBAL[0]}
    assert result.institutional.hours == 3 and result.institutional.quality_points == 3
    rows[-1].grade = "C"
    assert counted(posted_gpa(rows)) == {GLOBAL[1]}


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("BIOL 3720", "ENVS 3720"),
        ("ENVS 4200", "GEOG 4200"),
        ("PH 3330", "NURS 3330"),
        ("PHE 3330", "NURS 3330"),
        ("PHE 3330", "PH 3330"),
        ("BLCK 3510", "ENGL 3510"),
        ("HS 3850", "POLS 3850"),
        ("MATH 2345", "MATH 2390"),
        ("MATH 2335", "MATH 3261"),
        ("MGT 4004", "MGT 4120"),
        ("WLC 3309", "ASIA 3309"),
    ],
)
def test_possible_cross_listing_prior_codes_and_program_specific_notes_require_review(left, right):
    rows = [grade(left), grade(right)]
    result = posted_gpa(rows)
    assert result.earned_hours == 6
    assert any(left in n and right in n and "duplicate credit" in n for n in result.ambiguities)
    assert not posted_gpa(rows[:1]).ambiguities
    assert posted_gpa(rows, approvals=[retain(right, left)]).earned_hours == 3


def test_duplicate_award_cannot_unlock_a_thirty_hour_requirement():
    credits = [
        grade(f"TEST {1000 + i}", credit_confirmed=True, evidence="Synthetic posting")
        for i in range(8)
    ]
    rows = [*credits, *(grade(code) for code in GLOBAL)]
    result = enrollment_check("HIST 3304", "Fall 2027", rows, [])
    assert not result.qualified and "27 counted" in result.unmet[0]


def test_duplicate_award_never_creates_a_finished_degree_and_replay_detects_inflated_hours():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course not in {"PSYC 1101", "ARCH 1000"}]
    assert sum(a.credits for a in record.attempts) == 115
    record.attempts.extend(grade(c) for c in GLOBAL)
    result = audit(record)
    assert result.posted.earned == 118 and result.posted.validated
    warning = next(c for c in result.checks if c.id == "dual_credit")
    assert "Omitted MGT 4476" in warning.detail and "navoid=9273" in warning.source
    assert not any(c.id == "gpa_review" and "4476" in c.detail for c in result.checks)
    before = result.posted.model_dump(mode="json")
    before["earned"] = 121
    assert check_audit(record, before)
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    solved = solve_plan(req, repairs=False)
    assert solved.validated and sum(solved.loads.values()) == 2
    assert not check_plan(req, solved.model_dump(mode="json"))


@pytest.mark.parametrize("status", ["planned", "in_progress"])
@pytest.mark.parametrize("mark", ["C", "F"])
def test_keep_a_real_commitment_even_when_it_cannot_earn_new_credit(status, mark):
    record = passing_record(CURRENT)
    record.attempts.append(grade("MATH 1179", mark, term="Fall 2030", status=status))
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads["Fall 2030"] == 4 and plan.finish == "Fall 2030", (
        plan.status
    )
    assert plan.audit.earned == plan.audit.applied == 120
    assert not check_plan(req, plan.model_dump(mode="json"))
    # An enrollment the student already supplied is different from the
    # planner creating the redundant course itself.
    record.attempts.pop()
    req.settings.requested = ["MATH 1179"]
    assert solve_plan(req, repairs=False).status == "infeasible"
    assert "New enrollment conflicts with existing credit" in check_plan(
        req, plan.model_dump(mode="json")
    )


def test_standing_counts_the_retained_calculus_award_at_each_term_boundary():
    from ortools.sat.python import cp_model

    from packages.planner.domain import domain
    from packages.planner.prior_credit import PriorCredit

    rows = [
        grade(f"TEST {1000 + i}", credit_confirmed=True, evidence="Synthetic") for i in range(8)
    ]
    rows.extend(
        [
            grade("MATH 1190", "C", origin="transfer", accepted=True),
            grade("MATH 1179", "A", term="Fall 2030", status="in_progress"),
        ]
    )
    req = PlanRequest(
        record=AuditRequest(attempts=rows, as_of="Fall 2030"),
        settings={"start": "Fall 2030", "terms": 2},
    )
    data = domain(req)
    model = cp_model.CpModel()
    counts = PriorCredit(model, data, {o.row.id: {} for o in data.options}, req.settings.calendar)
    assert [counts.count(i, False).total for i in range(2)] == [28, 28]
    assert [counts.count(i, True).total for i in range(2)] == [24, 28]
    rows[-1].status = "completed"
    check = enrollment_check("HIST 3304", "Spring 2031", rows, [])
    assert not check.qualified and "28 counted" in check.unmet[0]
