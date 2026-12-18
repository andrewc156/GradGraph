"""Complete the credit proof before consuming an open elective or a residency hour."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate, audit
from packages.planner.audit_check import check_audit
from packages.planner.audit_types import AuditRequest
from packages.planner.catalog import CURRENT
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

ELECTIVES = {"CS 4412", "SWE 3633", "SWE 3643", "CS 4265", "CS 4422"}
FREE = {"PSYC 1101", "ARCH 1000"}


def extra(code, hours, term="Fall 2026", **kwargs):
    return Attempt(id="other", course=code, term=term, grade="A", credits=hours, **kwargs)


def replace(codes, row):
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course not in codes] + [row]
    return record


def find(view, rule):
    return next(p for p in view.progress if p.rule.id == rule)


def test_unidentified_upper_cs_cannot_replace_five_electives_by_prefix():
    record = replace(ELECTIVES, extra("CS 4999", 15))
    result = audit(record)
    view = result.posted
    assert view.validated and not view.complete
    assert view.earned == 120 and view.applied == 105 and view.remaining == 15
    assert find(view, "electives.general").state == "review"
    assert any("CS 4999" in question for question in view.review)
    assert "CS 4999" in next(u for u in view.unused if u.attempt_id == "other").reason
    checks = {check.id: check for check in result.checks}
    assert checks["earned_hours"].state == "review"
    assert checks["major_residence"].state == "met"


@pytest.mark.parametrize(
    "code,amount,applicable",
    [
        ("HIST 3304", 3, 3),
        ("HIST 3304", 5, 0),
        ("MATH 1189", 1, 1),
        ("MATH 1189", 5, 0),
        ("CYBR 3397", 3, 3),
        ("CYBR 3397", 4, 0),
        ("CYBR 3397", 6, 5),
        ("CYBR 3397", 7, 0),
        ("CYBR 3397", 9, 5),
        ("IS 3397", 1, 0),
        ("IS 3397", 3, 3),
        ("FILM 2290", 3, 0),
        ("XTRA 1111", 7, 0),
    ],
)
def test_only_published_options_fill_a_free_elective(code, amount, applicable):
    record = replace(FREE, extra(code, amount))
    view = allocate(record)
    assert view.validated and view.earned == 115 + amount
    assert view.applied == 115 + applicable
    if not applicable:
        assert any(code in item for item in view.review)
        assert find(view, "free").state == "review"
        assert code in next(u for u in view.unused if u.attempt_id == "other").reason
    else:
        assert not any(code in item for item in view.review)


@pytest.mark.parametrize(
    "term,amount,applied",
    [
        ("Fall 2024", 3, 3),
        ("Spring 2025", 2, 0),
        ("Summer 2025", 3, 3),
        ("Fall 2026", 3, 0),
        ("Summer 2027", 2, 2),
        ("Fall 2030", 2, 2),
        ("Spring 2012", 2, 0),
        ("Spring 2026", 2, 0),
        ("Spring 2026", 3, 3),
        ("Fall 2016", 3, 3),
        ("Summer 2017", 2, 0),
    ],
)
def test_open_list_credits_follow_instruction_year_and_expose_a_gap(term, amount, applied):
    row = extra("BUSA 1000", amount, term)
    for year in ("2017-2018", CURRENT):
        view = allocate(AuditRequest(year=year, attempts=[row], as_of="Fall 2030"))
        assert view.applied == applied and view.earned == amount
        if not applied:
            assert any("BUSA 1000" in item and term in item for item in view.review)


def test_confirmation_needs_a_source_and_cannot_cross_a_named_limit():
    data = extra("XTRA 2010", 3).model_dump()
    for bad in [True, "true", 1]:
        with pytest.raises(ValidationError):
            Attempt.model_validate(data | {"credit_confirmed": bad})
    with pytest.raises(ValidationError):
        Attempt.model_validate(data | {"credit_confirmed": "yes", "evidence": "Synthetic note"})
    verified = Attempt.model_validate(
        data | {"credit_confirmed": True, "evidence": "Synthetic KSU transcript"}
    )
    assert allocate(AuditRequest(attempts=[verified])).applied == 3
    verified.course = "MATH 1190"
    assert allocate(AuditRequest(attempts=[verified])).applied == 0
    verified.course = "HIST 3304"
    verified.credits = 5
    assert allocate(AuditRequest(attempts=[verified])).applied == 0
    verified.course = "XTRA 2010"
    verified.origin = "transfer"
    assert allocate(AuditRequest(attempts=[verified])).earned == 0
    verified.accepted = True
    assert allocate(AuditRequest(attempts=[verified])).applied == 5


def test_substitution_is_a_separate_path_and_confirms_only_its_own_target():
    row = extra("EXAM 3100", 3)
    rec = AuditRequest(
        attempts=[row],
        approvals=[
            Approval(
                kind="degree",
                courses=[row.course],
                substitutes_for=["CS 3305"],
                rule="major.CS3305",
                status="documented",
                evidence="Synthetic crosswalk",
            )
        ],
    )
    view = allocate(rec)
    assert view.applied == 3 == find(view, "major.CS3305").applied
    rec.allocation_pins = {"other": "free"}
    assert allocate(rec).status == "infeasible"
    rec.allocation_pins = {}
    row.course = "HIST 3304"
    row.credits = 5
    rec.approvals[0].courses = [row.course]
    assert allocate(rec).applied == 0


def test_replay_rejects_an_elective_with_no_evidence_even_if_all_totals_match():
    record = replace({"PSYC 1101"}, extra("HIST 3304", 3))
    plan_request = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    view = allocate(record)
    plan = solve_plan(plan_request, repairs=False)
    assert view.complete and plan.validated and not plan.assignments
    record.attempts[-1].term = "Spring 2012"
    assert check_audit(record, view.model_dump(mode="json"))
    assert check_plan(plan_request, plan.model_dump(mode="json"))
    new = solve_plan(plan_request, repairs=False)
    assert new.validated and sum(new.loads.values()) == 3
    assert any("HIST 3304" in item for item in new.assumptions)


def test_invalid_five_credit_claim_is_withheld_during_planning():
    record = replace(FREE, extra("HIST 3304", 5))
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1, "cap": 4})
    result = solve_plan(req, repairs=False)
    assert result.status == "incomplete" and not result.validated
    assert any("HIST 3304" in message for message in result.limits)
    req.settings.cap = 5
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {"Fall 2030": 5}
    assert not check_plan(req, plan.model_dump(mode="json"))


@pytest.mark.parametrize("origin", ["KSU", "transfer"])
def test_unknown_upper_division_or_resident_credit_does_not_clear_a_threshold(origin):
    record = passing_record(CURRENT)
    # Exactly 30 reported residence hours. Only 27 have support.
    kept = 0
    for a in record.attempts:
        if kept < 9 and a.credits == 3 and a.level >= 3000:
            kept += 1
        else:
            a.origin = "transfer"
            a.accepted = True
    record.attempts.append(extra("MOCK 4500", 3, origin=origin, accepted=True))
    result = audit(record)
    check = next(c for c in result.checks if c.id == "residence")
    assert check.state == ("review" if origin == "KSU" else "unmet")
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {"Fall 2030": 3}, plan.diagnostic
    assert not check_plan(req, plan.model_dump(mode="json"))


def test_unavailable_credit_source_breaks_a_saved_version_without_removing_its_degree(monkeypatch):
    from packages.planner import directory, planning_data

    record = replace({"PSYC 1101"}, extra("HIST 3304", 3))
    other = next(row for row in record.attempts if row.course == "ARCH 1000")
    other.evidence = "Synthetic confirmation of the other independent free elective"
    other.credit_confirmed = True
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not plan.assignments
    monkeypatch.setattr(directory, "course_directory", lambda _: None)
    assert planning_data.versions(req).policies != plan.version.policies
    assert check_plan(req, plan.model_dump(mode="json"))
    replay = solve_plan(req, repairs=False)
    assert replay.validated and replay.loads == {"Fall 2030": 3}


def test_losing_an_individual_page_invalidates_that_term_even_when_the_degree_is_unchanged(
    monkeypatch,
):
    from packages.planner import directory, planning_data

    record = replace({"PSYC 1101"}, extra("BUSA 1000", 3, "Fall 2025"))
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not plan.assignments
    monkeypatch.setattr(directory, "course_pages", lambda _: None)
    changed = planning_data.versions(req)
    assert changed.degree == plan.version.degree and changed.policies != plan.version.policies
    assert check_plan(req, plan.model_dump(mode="json"))
    assert allocate(record).remaining == 3


def test_record_and_audit_cite_the_credit_value_from_the_actual_instruction_year():
    report = audit(
        AuditRequest(
            attempts=[
                extra("BUSA 1000", 3, "Fall 2024").model_copy(update={"id": "old"}),
                extra("BUSA 1000", 2, "Fall 2026").model_copy(update={"id": "new"}),
                extra("CS 3642", 3, "Spring 2026").model_copy(update={"id": "prefix"}),
                extra("XTRA 1111", 3),
            ]
        )
    )
    references = report.credit_sources
    assert references["old"].hours == [3] and references["new"].hours == [2]
    assert references["old"].edition == "2024-2025"
    assert references["old"].url.endswith("#page=833")
    assert references["new"].edition == CURRENT and references["new"].url.endswith("#page=778")
    assert references["prefix"].url.endswith("catoid=79&coid=128041")
    assert "other" not in references


def test_only_confirmed_hours_can_clear_the_institutional_gpa_switch():
    record = passing_record(CURRENT)
    local = [a for a in record.attempts if a.credits == 3][:9]
    record.attempts = [*local, extra("XTRA 3000", 3)]
    result = {item.id: item for item in audit(record).checks}
    assert result["university_gpa"].state == "review"
    assert "27" in result["university_gpa"].detail
    assert "30" in result["university_gpa"].detail
    assert "institutional" in result["university_gpa"].detail
    assert result["program_gpa"].state == "review"
    assert "gpa_conflict" not in result
    record.attempts[-1].credit_confirmed = True
    record.attempts[-1].evidence = "Synthetic transcript"
    confirmed = {item.id: item for item in audit(record).checks}
    assert confirmed["university_gpa"].state == confirmed["program_gpa"].state == "met"


def test_bad_hours_cannot_clear_reported_english_or_legislative_work():
    record = passing_record(CURRENT)
    record.legislative = []
    for row in record.attempts:
        if row.course in {"ENGL 1101", "HIST 2111", "HIST 2112", "POLS 1101"}:
            row.credits = 11
    tentative = {item.id: item for item in audit(record).checks}
    assert tentative["engl_1101"].state == "review"
    assert tentative["engl_1102"].state == "met"
    assert tentative["legislative_us_history"].state == "review"
    assert tentative["legislative_georgia_constitution"].state == "review"
    record.legislative = ["Georgia Constitution"]
    answered = {item.id: item for item in audit(record).checks}
    assert answered["legislative_georgia_constitution"].state == "met"


def test_projected_gpa_rechecks_which_attempts_can_move_the_threshold():
    from packages.planner.gpa import GpaRequest, compute_gpa

    record = passing_record(CURRENT)
    local = [a for a in record.attempts if a.credits == 3][:9]
    row = extra("XTRA 3000", 3, "Fall 2030")
    row.status = "planned"
    row.grade = "S"
    result = compute_gpa(GpaRequest(attempts=local, projected=[row]))
    assert result.posted.credit_review is None
    assert result.projected.institutional == result.posted.institutional
    assert result.projected.qualifying_hours == 30
    assert "27" in result.projected.credit_review.university
    assert not result.projected.credit_review.program
    assert result.all_a.credit_review == result.projected.credit_review
    row.grade = "F"
    gpa = compute_gpa(GpaRequest(attempts=local, projected=[row]))
    assert gpa.projected.cumulative.hours == 30 and gpa.projected.qualifying_hours == 27
    assert gpa.projected.credit_review.program
    assert "27" in gpa.all_a.credit_review.university
    row.origin, row.accepted = "transfer", True
    assert compute_gpa(GpaRequest(attempts=local, projected=[row])).projected.credit_review is None
