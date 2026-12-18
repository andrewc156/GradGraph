"""Learning Support uses a registration slot and never inflates usable degree credit."""

from itertools import product

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.audit import audit
from packages.planner.catalog import CURRENT, catalog, policy_sources
from packages.planner.directory import published_hours
from packages.planner.enrollment import enrollment_check, rulebook
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.graduation import graduation_checks
from packages.planner.plan_check import check_plan
from packages.planner.records import Attempt, Record
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

PAIRS = {
    "ENGL 0999": "ENGL 1101",
    "MATH 0997": "MATH 1001",
    "MATH 0999": "MATH 1111",
    "STAT 0996": "STAT 1401",
}
TERM = "Fall 2026"


def row(code, grade="A", **opts):
    return Attempt(id="ls", course=code, grade=grade, credits=1, term=TERM, **opts)


@pytest.mark.parametrize("code,grade", list(product(PAIRS, ["A", "D", "F", "S", "U", "W"])))
def test_learning_support_marks_are_visible_without_points_credit_or_residence(code, grade):
    value = row(code.lower().replace(" ", ""), grade)
    assert value.course == code and value.shows_enrollment
    assert published_hours(value) == [1]
    assert not value.earned
    result = compute_gpa(GpaRequest(attempts=[value]))
    gpa = result.posted
    assert gpa.institutional.hours == gpa.cumulative.hours == gpa.terms[TERM].hours == 0
    assert gpa.qualifying_hours == gpa.earned_hours == 0
    assert gpa.institutional.display is gpa.cumulative.display is None
    (line,) = gpa.ledger
    assert not line.cumulative and not line.institutional
    assert line.quality_points == line.earned_hours == line.instruction_hours == 0
    assert line.grade == grade and line.credits == 1 and "Learning Support" in line.reason
    assert not any(r.accepts(code) for r in catalog(CURRENT).requirements("general"))


def test_learning_support_cannot_help_or_hurt_gpa_or_a_target():
    before = Attempt(id="earlier", course="CS 3305", term="Fall 2026", credits=3, grade="C")
    future = Attempt(id="later", course="CS 3503", term="Spring 2027", credits=3, grade="B")
    support = row("STAT 0996", "F")
    repeat = support.model_copy(update={"id": "again", "term": "Spring 2027", "grade": "A"})
    result = compute_gpa(
        GpaRequest(attempts=[before, support], projected=[future, repeat], target=3)
    )
    assert result.projected.institutional.display == result.projected.cumulative.display == "2.50"
    assert result.all_a.institutional.display == result.all_a.cumulative.display == "3.00"
    assert result.institutional_target.graded_hours == result.cumulative_target.graded_hours == 3
    assert (
        result.institutional_target.minimum_points == result.cumulative_target.minimum_points == 12
    )
    assert result.repeat_range is None


@pytest.mark.parametrize("code,hours", [("MATH 0989", 3), ("MATH 0998", 1)])
def test_archived_support_remains_visible_without_projecting_a_new_offering(code, hours):
    course = Attempt(id="archived", course=code, grade="A", credits=hours, term="Fall 2022")
    assert published_hours(course) == [hours]
    posted = compute_gpa(GpaRequest(attempts=[course])).posted
    assert posted.earned_hours == posted.cumulative.hours == posted.institutional.hours == 0
    assert code not in rulebook().courses


@pytest.mark.parametrize("code", ["ENGL 0989", "STAT 0999", "CS 0997", "MATH 0999L", "CS 6900"])
def test_unknown_codes_cannot_evade_grade_validation(code):
    with pytest.raises(ValidationError):
        row(code)


def test_support_cannot_flip_the_graduation_gpa_branch_or_meet_residence():
    courses = [
        "ENGL 1101",
        "ENGL 1102",
        "MATH 1113",
        "MATH 2345",
        "HIST 2111",
        "POLS 1101",
        "CS 3305",
        "CS 3502",
        "CS 3503",
        "CSE 3801",
    ]
    grades = [
        Attempt(id=f"r{i}", course=c, grade="C", credits=2 if i == 9 else 3, term=TERM)
        for i, c in enumerate(courses)
    ]
    result = graduation_checks(Record(attempts=[*grades, row("ENGL 0999")]), {}, TERM)
    details = {check.id: check for check in result}
    assert details["residence"].detail.startswith("29 ") and details["residence"].state == "unmet"
    assert "select cumulative GPA" in details["university_gpa"].detail


def test_support_load_can_establish_a_return_without_adding_gpa_points():
    failed = Attempt(id="failed", course="CS 3305", term="Fall 2025", credits=3, grade="F")
    improved = failed.model_copy(
        update={
            "id": "away",
            "origin": "transfer",
            "accepted": True,
            "grade": "B",
            "term": "Spring 2026",
        }
    )
    result = compute_gpa(GpaRequest(attempts=[failed, improved], projected=[row("ENGL 0999")]))
    assert result.posted.institutional.display == "0.00"
    assert result.projected.institutional.display is None
    assert result.projected.cumulative.display == "0.00"


def test_support_evidence_includes_grading_and_the_companion_conflict():
    sources = {item.source_id: item for item in policy_sources()}
    assert "6.9" in sources["support.2026-2027"].locator
    assert "1001" in sources["support.2026-2027"].finding
    assert "1101" in sources["support.2026-2027"].finding


@pytest.mark.parametrize("code,companion", PAIRS.items())
def test_support_requires_concurrent_registration_and_identifies_the_section_check(code, companion):
    enrollment = Attempt(id="course", course=companion, term=TERM, credits=3, grade="F")
    assert not enrollment_check(code, TERM, [], []).qualified
    earlier = enrollment.model_copy(update={"term": "Summer 2026", "grade": "A"})
    assert not enrollment_check(code, TERM, [earlier], []).qualified
    assert enrollment_check(code, TERM, [enrollment], []).qualified
    entry = rulebook().courses[code]
    assert "section" in entry.note and entry.supplemental


def test_explicit_support_uses_the_cap_but_supplies_no_free_credit():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course != "ENGL 1101"]
    record.attempts.append(row("ENGL 0999").model_copy(update={"term": "Fall 2025"}))
    assert audit(record).posted.earned == 117

    def request(cap):
        return PlanRequest(
            record=record,
            settings={"start": "Fall 2030", "terms": 1, "requested": ["ENGL 0999"], "cap": cap},
        )

    req = request(4)
    result = solve_plan(req, repairs=False)
    assert result.validated, (result.status, result.diagnostic)
    assert not check_plan(req, result.model_dump(mode="json"))
    assert {a.attempt.course for a in result.assignments} == {"ENGL 1101", "ENGL 0999"}
    assert result.audit.earned == result.audit.applied == 120
    assert solve_plan(request(3), repairs=False).status == "infeasible"
