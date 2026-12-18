"""Record which grade exception applied, then check its year, term, rule and enrollment boundaries."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import allocate
from packages.planner.audit_check import check_audit
from packages.planner.comparison import CatalogComparison, compare_catalogs
from packages.planner.enrollment import enrollment_check
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

YEAR = "2025-2026"
PRIOR = "2024-2025"
COURSE = "CSE 1322"
RULE = "field.CSE1322"


def exception(**changes):
    return Approval.model_validate(
        {
            "kind": "progression",
            "courses": [COURSE],
            "rule": RULE,
            "status": "documented",
            "evidence": "Synthetic permission for degree progression",
        }
        | changes
    )


def base():
    record = passing_record(YEAR)
    row = next(a for a in record.attempts if a.course == COURSE)
    row.grade = "C"
    record.approvals = [exception(status="pending"), exception()]
    return record


def item(view):
    return next(p for p in view.progress if p.rule.id == RULE)


def test_active_exception_is_traceable_independently_of_the_published_rule():
    record = base()
    view = allocate(record)
    assert view.validated and view.complete
    line = item(view)
    assert line.rule.grade == "B" and line.progression_approval == 2
    assert all(not p.progression_approval for p in view.progress if p.rule.id != RULE)
    assert not enrollment_check("CS 3622", "Fall 2030", record.attempts, record.approvals).qualified
    line.progression_approval = 1
    assert any(
        "progression" in issue for issue in check_audit(record, view.model_dump(mode="json"))
    )


def test_minimum_below_the_exception_must_explain_the_remaining_shortfall():
    record = base()
    next(a for a in record.attempts if a.course == COURSE).grade = "D"
    line = item(allocate(record))
    assert line.state == "unmet" and line.progression_approval == 2
    assert any("D" in s and "minimum C" in s for s in line.issues)


def test_an_edition_specific_decision_cannot_reduce_a_different_catalogs_minimum():
    record = base()
    record.approvals = [exception(catalog_year=YEAR)]
    report = compare_catalogs(CatalogComparison(record=record))
    current, prior = [
        next(x for x in report.rows if x.eligibility.year == y) for y in [YEAR, PRIOR]
    ]
    assert current.applied == 120 and prior.applied == 117
    assert any("CSE 1322" in question and YEAR in question for question in prior.questions)
    assert record.year == YEAR and allocate(record).complete
    record.year = PRIOR
    line = item(allocate(record))
    assert line.state == "unmet" and line.progression_approval is None
    proposal = solve_plan(
        PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 2}), repairs=False
    )
    assert proposal.validated and [a.attempt.course for a in proposal.assignments] == [COURSE]


@pytest.mark.parametrize(
    "change",
    [
        {"until": "Spring 2026"},
        {"start": "Fall 2030"},
        {"rule": "field.CSE1322L"},
        {"courses": ["CSE 1322L"]},
        {"status": "hypothetical"},
        {"catalog_year": PRIOR},
    ],
)
def test_audit_and_gpa_require_the_same_scope(change):
    record = base()
    record.approvals = [exception(**change)]
    line = item(allocate(record))
    assert line.state == "unmet" and line.progression_approval is None
    row = next(a for a in record.attempts if a.course == COURSE)
    projected = row.model_copy(update={"status": "planned", "term": record.as_of})
    result = compute_gpa(GpaRequest(year=YEAR, projected=[projected], approvals=record.approvals))
    assert result.recheck_attempt_ids == [row.id]


@pytest.mark.parametrize("kind", ["waiver", "degree"])
def test_waiver_and_substitution_respect_the_approved_catalog(kind):
    record = base()
    row = next(a for a in record.attempts if a.course == COURSE)
    row.grade = "B"
    row.course = "CSE 1999"
    row.credit_confirmed = True
    row.evidence = "Synthetic transcript confirms the three hours independent of the waiver"
    details = {"courses": [row.course], "substitutes_for": [COURSE]} if kind == "degree" else {}
    record.approvals = [
        Approval(
            kind=kind,
            rule=RULE,
            catalog_year=YEAR,
            status="documented",
            evidence="Synthetic record",
            **details,
        )
    ]
    assert allocate(record).complete
    record.year = PRIOR
    assert not allocate(record).complete


@pytest.mark.parametrize(
    "change",
    [
        {"catalog_year": "2024-2027"},
        {"catalog_year": "2024"},
        {"credits": 1},
        {"topic": "Private classification"},
        {"substitutes_for": ["AI 4267"]},
        {"kind": "prerequisite", "catalog_year": YEAR, "substitutes_for": ["CSE 1322L"]},
    ],
)
def test_decisions_cannot_carry_ignored_scope_fields(change):
    with pytest.raises(ValidationError):
        exception(**change)
