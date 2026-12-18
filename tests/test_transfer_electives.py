"""An elective posting establishes a level. It cannot name a major course by itself."""

from itertools import permutations

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT, upper_cs
from packages.planner.enrollment import enrollment_check
from packages.planner.gpa import posted_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import Section
from packages.planner.solve import solve_plan


def elective(key="elective", course="CS 3T00", **change):
    return Attempt.model_validate(
        {
            "id": key,
            "course": course,
            "term": "Fall 2026",
            "grade": "A",
            "credits": 3,
            "original_course": "External programming I",
            "origin": "transfer",
            "accepted": True,
            "evidence": "Synthetic posted evaluation",
            "credit_confirmed": True,
            **change,
        }
    )


@pytest.mark.parametrize("code", ["ELEC 1T00", "ART 2T16", "PSYC 3T01", "CS 3T00", "CS 4T99"])
def test_posted_elective_level_gives_no_specific_match_or_ksu_instruction(code):
    incoming = elective(course=code.lower().replace(" ", ""))
    assert incoming.course == code and incoming.level == int(code.split()[1][0]) * 1000
    assert not upper_cs(code)
    record = AuditRequest(attempts=[incoming])
    result = audit(record)
    assert result.posted.validated and result.posted.applied == result.posted.earned == 3
    assert result.posted.resident == 0
    assert {p.rule.group for p in result.posted.progress if p.evidence} == {"free"}
    checks = {c.id: c for c in result.checks}
    assert checks["upper_division"].detail.startswith("3 " if incoming.level >= 3000 else "0 ")
    assert sum("elective credit only" in note for note in result.posted.review) == 1
    assert "gpa_review" not in checks
    assert not check_audit(record, result.posted.model_dump(mode="json"))
    ledger = posted_gpa([incoming])
    assert ledger.cumulative.hours == ledger.institutional.hours == ledger.qualifying_hours == 0


@pytest.mark.parametrize(
    "bad", ["CS 0T00", "ELEC 5T00", "CS 305T", "CS 3T0", "ELEC 1T003", "CS 3T00L"]
)
def test_only_reviewed_transfer_number_shapes_are_accepted(bad):
    with pytest.raises(ValidationError):
        elective(course=bad)


def test_transfer_placeholder_cannot_represent_a_ksu_course_or_section():
    with pytest.raises(ValidationError, match="elective"):
        elective(origin="KSU")
    with pytest.raises(ValidationError, match="elective"):
        Section(
            course="CS 3T00", term="Fall 2026", crn="1010", status="open", delivery="asynchronous"
        )


def test_both_acceptance_and_the_posted_value_are_needed_to_apply_the_code():
    for row in (
        elective(accepted=None),
        elective(accepted=False),
        elective(credit_confirmed=False, evidence=""),
    ):
        result = audit(AuditRequest(attempts=[row]))
        assert result.posted.applied == result.posted.earned == 0
        if row.accepted is not False:
            assert result.posted.review


def test_distinct_posted_t00_awards_count_once_each_even_after_row_reordering():
    a = elective("ap", "ELEC 1T00", origin="exam", grade="K", original_course="AP-History")
    b = elective(
        "clep", "ELEC 1T00", origin="exam", grade="K", original_course="CLEP exam", credits=2
    )
    duplicate = elective(
        "dupe", "ELEC 1T00", origin="exam", grade="K", original_course=" ap  HISTORY ", credits=2
    )
    for order in permutations([a, b, duplicate]):
        record = AuditRequest(attempts=list(order))
        posted = audit(record).posted
        assert posted.validated and posted.earned == posted.applied == 5
        assert not check_audit(record, posted.model_dump(mode="json"))
        assert {a.attempt_id for p in posted.progress for a in p.evidence} == {"ap", "clep"}


def test_original_identity_is_required_for_a_distinct_t00_amount():
    for label in ("", "  ", "--"):
        with pytest.raises(ValidationError, match="original"):
            elective(original_course=label)


def test_a_suffixed_elective_number_does_not_create_repeat_credit():
    first = elective("a", "PSYC 3T55")
    again = elective("b", "PSYC 3T55", original_course="Other", term="Spring 2027")
    result = audit(AuditRequest(attempts=[first, again]))
    assert result.posted.applied == result.posted.earned == 3
    assert any("duplicate" in note.lower() for note in result.posted.review)


def test_specific_transfer_decisions_cannot_reach_the_wrong_posting():
    items = [
        elective("a", topic="Graphics"),
        elective("b", original_course="Second title", topic="Design"),
    ]
    approval = Approval(
        kind="degree",
        courses=["CS 3T00"],
        substitutes_for=["CS 3305"],
        rule="major.CS3305",
        status="documented",
        evidence="Synthetic evaluation",
    )
    with pytest.raises(ValidationError, match="topic"):
        AuditRequest(attempts=items, approvals=[approval])
    approval.topic = "DESIGN"
    record = AuditRequest(attempts=items, approvals=[approval])
    result = audit(record).posted
    rule = next(p for p in result.progress if p.rule.id == "major.CS3305")
    assert rule.state == "met" and rule.evidence[0].attempt_id == "b"
    assert not enrollment_check("CS 3502", "Spring 2027", items, [approval]).qualified
    assert not check_audit(record, result.model_dump(mode="json"))


def test_elective_review_respects_cutoff_and_documented_substitution():
    item = elective()
    before = audit(AuditRequest(as_of="Summer 2026", attempts=[item]))
    assert not any("elective credit only" in note for note in before.posted.review)
    approval = Approval(
        kind="degree",
        courses=["CS 3T00"],
        substitutes_for=["CS 3305"],
        rule="major.CS3305",
        status="documented",
        evidence="Synthetic evaluation",
    )
    after = audit(AuditRequest(attempts=[item], approvals=[approval]))
    assert any(p.rule.id == approval.rule and p.state == "met" for p in after.posted.progress)
    assert not any("elective credit only" in note for note in after.posted.review)


def test_generic_upper_level_cs_does_not_substitute_for_a_missing_cs_elective():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "CS 4422"]
    record.attempts.append(elective())
    posted = audit(record).posted
    assert posted.earned == 120 and posted.applied == 117 and not posted.complete
    major = next(p for p in posted.progress if p.rule.id == "electives.general")
    assert all(a.attempt_id != "elective" for a in major.evidence)
    settings = {"start": "Fall 2030", "terms": 1, "cap": 3, "requested": ["CS 4422"]}
    req = PlanRequest(record=record, settings=settings)
    solve = solve_plan(req, repairs=False)
    assert solve.validated and solve.audit.applied == 120
    assert not check_plan(req, solve.model_dump(mode="json"))
