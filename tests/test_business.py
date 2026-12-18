"""Degree-specific usage restrictions coexist with earned credit and KSU instruction."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT, YEARS
from packages.planner.course_pages import PageDirectory
from packages.planner.directory import credit_directory
from packages.planner.gpa import posted_gpa
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def posted(code, term="Fall 2026", hours=3):
    return Attempt(
        id="work",
        course=code,
        credits=hours,
        grade="S",
        term=term,
        credit_confirmed=True,
        evidence="Synthetic posting",
    )


@pytest.mark.parametrize("year", YEARS)
def test_every_bba_only_statement_is_scoped_to_its_own_course_and_year(year):
    book = credit_directory(year)
    if year < "2023-2024":
        expected = {
            f"{subject} {number}"
            for subject in ["ACCT", "ECON", "FIN", "IS", "ISA", "MGT", "MKTG"]
            for number in [3396, 3398]
        }
    else:
        expected = {
            "ACCT 3397",
            "BUSA 3397",
            "ECON 3397",
            "FIN 3397",
            "ISA 3396",
            "ISA 3398",
            "MGT 3397",
            "MKTG 3397",
        }
    if isinstance(book, PageDirectory):
        assert {code for code, row in book.entries.items() if row.business_only} == expected
    else:
        assert set(book.manifest.business_only) == expected
    for code in sorted(expected):
        entry = book.entries[code]
        hours = 3 if 3 in entry.hours else max(entry.hours)
        record = AuditRequest(attempts=[posted(code, "Fall " + year[:4], hours)])
        result = audit(record)
        assert result.posted.earned == result.posted.resident == hours
        assert result.posted.validated and result.posted.applied == 0
        assert result.posted.unused[0].hours == hours
        assert "BBA" in result.posted.unused[0].reason
        assert any(
            "business electives" in question.lower() and code in question
            for question in result.posted.review
        )
        assert not check_audit(record, result.posted.model_dump(mode="json"))
        citation = result.credit_sources["work"]
        if isinstance(book, PageDirectory):
            assert citation.business_url == citation.url == entry.source.url
        else:
            page = book.manifest.business_only[code]
            assert 0 <= page - entry.page <= 1
            assert citation.business_url.endswith(f"#page={page}")
            assert citation.url.endswith(f"#page={entry.page}")


@pytest.mark.parametrize("code", ["IS 3397", "ISA 3397", "CYBR 3397", "CSE 4983"])
def test_a_similar_number_does_not_imply_the_same_degree_restriction(code):
    result = audit(AuditRequest(attempts=[posted(code)]))
    assert result.posted.applied == 3
    assert result.credit_sources["work"].business_url is None
    assert not any("BBA" in note for note in result.posted.review)


def test_restriction_follows_summer_instruction_and_review_flags_bypassed_credit():
    earlier = posted("IS 3398", "Summer 2023")
    later = posted("IS 3397", "Fall 2023")
    record = AuditRequest(attempts=[earlier])
    assert audit(record).posted.applied == 0
    other = audit(AuditRequest(attempts=[later])).posted
    assert other.applied == 3
    for unit in next(rule for rule in other.progress if rule.rule.group == "free").evidence:
        unit.course = unit.applied_as = earlier.course
    assert check_audit(record, other.model_dump(mode="json"))


def test_only_a_documented_specific_degree_exception_can_use_this_course():
    item = posted("ISA 3398")
    item.approved = True
    record = AuditRequest(attempts=[item])
    decision = Approval(
        kind="degree",
        courses=["ISA 3398"],
        substitutes_for=["CS 3305"],
        rule="major.CS3305",
        evidence="Synthetic degree approval",
        status="pending",
    )
    record.approvals = [decision]
    assert audit(record).posted.applied == 0
    decision.status = "documented"
    result = audit(record)
    assert result.posted.applied == 3
    assert any(a.substitution for p in result.posted.progress for a in p.evidence)
    assert not any("BBA" in note for note in result.posted.review)


def test_same_transcript_hours_different_degree_allocations_and_plan_lengths():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "PSYC 1101"]
    record.attempts.append(posted("ECON 3397"))
    base = posted_gpa(record.attempts)
    req = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 1})
    result = audit(record)
    assert (
        result.posted.earned == 120 and result.posted.applied == 117 and not result.posted.complete
    )
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads["Fall 2030"] == 3
    assert not check_plan(req, plan.model_dump(mode="json"))
    record.attempts[-1] = posted("IS 3397")
    assert posted_gpa(record.attempts).institutional == base.institutional
    assert audit(record).posted.complete
    solved = solve_plan(req, repairs=False)
    assert solved.validated and not solved.assignments


def test_business_phrase_needs_an_exclusive_rule_inside_the_same_course():
    from packages.planner.catalog import catalog
    from scripts.course_directory import business_restrictions, publication

    header = "Kennesaw State University\n2026-2027 Undergraduate Catalog\n"
    text = (
        "ACCT 3397: Internship\n3 Credit Hours\nCan be used in the Business Electives area of a BBA.\n"
        "ISA 3396: Co-op\n3 Credit Hours\nNotes: Co-op credit can be\nused only in the \n\f2\n“Business Electives” area of the BBA.\n"
        "ECON 3397: Internship\n3 Credit Hours\nThis course may only be used in the Business Electives area of the BBA.\n"
        "CS 3305: Data Structures\n3 Credit Hours\nA previous course may be used only in the\n"
        "BUSA 1000: Business Electives\n3 Credit Hours\n"
    )
    found = business_restrictions(header + text, publication(catalog(CURRENT)), 1, 2)
    assert found == {"ISA 3396": 2, "ECON 3397": 2}
