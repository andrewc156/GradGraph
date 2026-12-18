"""Use explicit STEM exclusions and preserve the original posting."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT, YEARS, catalog
from packages.planner.directory import course_directory, stem_exclusion
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan
from scripts.course_directory import NON_STEM, publication, restrictions

CLOSED = {"BIOL 1011K": 4, "BIOL 1012K": 4, "ENVS 2202": 3}


def posting(code="ENVS 2202", term="Fall 2026", **kwargs):
    return Attempt(
        id="ecore", term=term, course=code, credits=CLOSED.get(code, 4), grade="A", **kwargs
    )


@pytest.mark.parametrize("year", [*YEARS[1:9], CURRENT])
def test_only_explicit_course_level_stem_exclusions_apply(year):
    book = course_directory(year)
    limits = book.manifest.non_stem
    assert set(limits) == (set(CLOSED) if year >= "2022-2023" else set())
    for code, page in limits.items():
        item = posting(code, "Fall " + year[:4])
        record = AuditRequest(attempts=[item])
        result = audit(record)
        assert result.posted.earned == result.posted.resident == item.credits
        assert result.posted.validated and not result.posted.applied
        assert any("STEM" in note and code in note for note in result.posted.review)
        assert result.credit_sources["ecore"].non_stem_url.endswith(f"#page={page}")
        assert not check_audit(record, result.posted.model_dump(mode="json"))


def test_course_boundaries_and_inclusive_stem_advice():
    pages = (
        "Kennesaw State University\n2026-2027 Undergraduate Catalog\n"
        "BIOL 1107: Principles\n4 Credit Hours\nDesigned for non-STEM students.\n"
        "BIOL 1011K: Biology\n4 Credit Hours\nThis course is not allowed for\f2\nSTEM majors.\n"
        "MATH 1190: Calculus\n4 Credit Hours\nRecommended for STEM majors.\n"
    )
    assert restrictions(pages, publication(catalog(CURRENT)), 1, 2, NON_STEM) == {"BIOL 1011K": 2}
    assert not stem_exclusion("BIOL 1011K", "Summer 2022")
    assert stem_exclusion("BIOL 1011K", "Summer 2023")


def test_distinct_course_suffix_and_an_independent_replay():
    record = AuditRequest(attempts=[posting("ENVS 2202K")])
    result = audit(record)
    assert result.posted.applied == 4 and not result.credit_sources["ecore"].non_stem_url
    free = next(r for r in result.posted.progress if r.rule.group == "free")
    for row in free.evidence:
        row.course = row.applied_as = "BIOL 1011K"
    record.attempts = [posting("BIOL 1011K")]
    errors = check_audit(record, result.posted.model_dump(mode="json"))
    assert any("STEM" in error for error in errors)


def test_accepted_transfer_and_registration_permission_do_not_grant_degree_use():
    item = posting(origin="transfer", accepted=True, credit_confirmed=True, evidence="Record")
    req = AuditRequest(attempts=[item])
    permission = Approval(
        kind="permission", courses=[item.course], status="documented", evidence="Section access"
    )
    req.approvals = [permission]
    view = audit(req).posted
    assert view.earned == 3 and view.resident == view.applied == 0
    decision = Approval(
        kind="degree",
        courses=[item.course],
        substitutes_for=["PSYC 1101"],
        evidence="Synthetic degree exception",
    )
    req.approvals.append(decision)
    assert not audit(req).posted.applied
    decision.status = "documented"
    result = audit(req)
    assert result.posted.applied == 3 and result.posted.validated
    assert not any("STEM" in q for q in result.posted.review)


@pytest.mark.parametrize("course", sorted(CLOSED))
def test_registration_is_not_suggested_for_excluded_courses(course):
    req = PlanRequest(
        record=passing_record(CURRENT),
        settings={"start": "Fall 2030", "terms": 1, "requested": [course]},
    )
    plan = solve_plan(req, repairs=False)
    assert plan.status == "incomplete" and not plan.assignments
    assert any(course in x and "STEM" in x for x in plan.limits)
