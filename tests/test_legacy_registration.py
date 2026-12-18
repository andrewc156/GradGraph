"""Historical requirements still use current enrollment rules when a code survives."""

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT, YEARS, catalog
from packages.planner.directory import course_directory
from packages.planner.enrollment import enrollment_check, rulebook
from packages.planner.explain import ExplainRequest, explain
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def prior(code, credits=3, grade="C", term="Fall 2026"):
    return Attempt(id=code.replace(" ", ""), course=code, term=term, grade=grade, credits=credits)


@pytest.mark.parametrize("year", YEARS)
def test_all_degree_choices_still_printed_in_the_current_book_have_checked_rules(year):
    directory = course_directory(CURRENT)
    active = set(catalog(year).courses) & directory.entries.keys()
    book = rulebook()
    assert not active - book.courses.keys()
    for code in active:
        rule = book.courses[code]
        assert rule.coverage == "current"
        assert sorted({rule.credits, *rule.variable}) == directory.entries[code].hours
        assert rule.title == directory.entries[code].title


@pytest.mark.parametrize(
    "course,inputs,page",
    [
        ("ENGL 2111", ["ENGL 1102"], 969),
        ("ENGL 2112", ["ENGL 1102"], 970),
        ("ENGL 2131", ["ENGL 1102"], 971),
        ("ENGL 2132", ["ENGL 1102"], 971),
        ("MATH 3261", ["MATH 3260", "CSE 1321", "CSE 1321L"], 1265),
        ("MATH 3272", ["MATH 3260"], 1265),
        ("MATH 3332", ["MATH 2203"], 1266),
        ("CGDD 3103", ["CGDD 2014"], 791),
        ("CGDD 4003", ["CGDD 3103"], 791),
        ("CGDD 4203", ["CGDD 4003"], 792),
    ],
)
def test_old_options_have_current_grade_evidence_and_strict_order(course, inputs, page):
    rows = [
        prior(c, 1 if c in ("CSE 1321L", "CGDD 2014") else 4 if c == "MATH 2203" else 3)
        for c in inputs
    ]
    proof = enrollment_check(course, "Spring 2027", rows, [])
    assert proof.qualified, proof.notes
    assert proof.source.edition == CURRENT and proof.source.url.endswith(f"#page={page}")
    assert proof.used == inputs
    if course.startswith("ENGL"):
        assert "eCore" in " ".join(proof.notes)
    for r in rows:
        r.grade = "D"
        assert not enrollment_check(course, "Spring 2027", rows, []).qualified
        r.grade, r.term = "C", "Spring 2027"
        assert not enrollment_check(course, "Spring 2027", rows, []).qualified
        r.term = "Fall 2026"


def test_archived_game_elective_uses_an_actual_four_term_path():
    concurrent = prior("CSE 1322", term="Spring 2027")
    start = enrollment_check("CGDD 2014", "Spring 2027", [concurrent], [])
    assert start.qualified and start.matches[0].timing == "prior_or_same"
    assert not enrollment_check("CGDD 2014", "Fall 2026", [concurrent], []).qualified
    record = passing_record("2019-2020")
    record.attempts = [r for r in record.attempts if r.course != "CS 4412"]
    req = PlanRequest(
        record=record,
        settings={"start": "Fall 2030", "terms": 4, "requested": ["CGDD 4203"]},
    )
    solved = solve_plan(req, repairs=False)
    assert solved.validated, (solved.status, solved.limits)
    assert [(p.attempt.course, p.attempt.credits) for p in solved.assignments] == [
        ("CGDD 2014", 1),
        ("CGDD 3103", 3),
        ("CGDD 4003", 3),
        ("CGDD 4203", 3),
    ]
    assert solved.assignments[-1].requirements == ["electives.general"]
    assert not check_plan(req, solved.model_dump(mode="json"))
    req.settings.terms = 3
    assert not solve_plan(req, repairs=False).validated


def test_special_topics_and_independent_introductory_lab_use_different_evidence():
    for code, credits in [("BUSA 1000", 2), ("CSE 1101", 2), ("CSE 1101L", 1)]:
        entry = rulebook().courses[code]
        assert entry.credits == credits and enrollment_check(code, "Spring 2027", [], []).qualified
    decision = Approval(
        kind="permission",
        status="documented",
        courses=["CS 2290"],
        topic="An approved topic",
        evidence="Synthetic instructor, committee and chair decision",
    )
    assert not enrollment_check("CS 2290", "Spring 2027", [], [decision], topic="Other").qualified
    assert enrollment_check(
        "CS 2290", "Spring 2027", [], [decision], topic=decision.topic
    ).qualified


def test_archived_degree_is_kept_but_the_registration_snapshot_has_an_earliest_term():
    record = passing_record("2019-2020")
    record.attempts = [r for r in record.attempts if r.course != "CS 4850"]
    for term in ("Fall 2025", "Summer 2026"):
        old = enrollment_check("CS 4850", term, record.attempts, [])
        assert old.coverage == "unconfirmed" and not old.qualified
        assert "Fall 2026" in " ".join(old.unmet)
        req = PlanRequest(record=record, settings={"start": term, "terms": 2})
        result = solve_plan(req, repairs=False)
        assert result.status == "incomplete" and not result.validated
        assert "Fall 2026" in " ".join(result.conflicts)
        assert not result.assignments and not result.finish
    req = PlanRequest(record=record, settings={"start": "Fall 2026", "terms": 1})
    result = solve_plan(req, repairs=False)
    assert result.validated and result.finish == "Fall 2026"
    assert result.assignments[0].enrollment.coverage == "current"
    assert result.version.degree == catalog("2019-2020").version
    assert not check_plan(req, result.model_dump(mode="json"))
    later = enrollment_check("CS 4850", "Fall 2027", record.attempts, [])
    assert later.qualified and any("Assumes" in message for message in later.notes)


def test_upper_math_choice_cannot_bypass_a_low_linear_algebra_grade():
    # Stress case 99. The 2019–20 upper math options are MATH 3260, 3261 and 3272.
    record = passing_record("2019-2020")
    record.attempts = [
        row for row in record.attempts if row.course not in {"ENGL 1101", "ARCH 1000"}
    ]
    current = next(row for row in record.attempts if row.course == "MATH 3260")
    current.term, current.status, current.grade = "Fall 2030", "in_progress", "D"
    request = PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3, "cap": 9})
    result = solve_plan(request, repairs=False)
    assert result.validated and result.status == "optimal" and result.finish == "Spring 2031"
    assert [
        (a.attempt.course, a.attempt.term)
        for a in result.assignments
        if "additional.choice" in a.requirements
    ] == [("MATH 3260", "Spring 2031")]
    request.settings.terms = 1
    assert solve_plan(request, repairs=False).status == "infeasible"
    current.grade = "C"
    sooner = solve_plan(request, repairs=False)
    assert sooner.validated and sooner.loads == {"Fall 2030": 8}


def test_unmatched_degree_codes_retain_the_last_bscs_description_without_granting_eligibility():
    named = {code: (year, spec) for year in YEARS for code, spec in catalog(year).courses.items()}
    book = rulebook()
    missing = named.keys() - course_directory(CURRENT).entries.keys()
    assert len(missing) == 30
    unknown = 0
    for code in sorted(missing):
        year, spec = named[code]
        entry = book.courses[code]
        assert entry.coverage in {"unconfirmed", "prior_edition"}
        if entry.coverage == "prior_edition":
            continue
        unknown += 1
        assert (entry.title, entry.credits, entry.variable) == (
            spec.title,
            spec.credits,
            spec.variable,
        )
        proof = enrollment_check(code, "Spring 2027", [], [])
        assert proof.qualified is None
        assert "unconfirmed" in proof.condition
        assert proof.source.edition == year and proof.source.url == spec.detail_url
        assert not proof.used and not proof.matches
    assert unknown == 25


def archived_request(course, **changes):
    record = passing_record("2016-2017")
    record.attempts = [a for a in record.attempts if a.course != course]
    return PlanRequest(
        record=record,
        settings={"start": "Fall 2030", "terms": 2, **changes},
    )


@pytest.mark.parametrize("course", ["CS 1301", "CS 3501", "CS 4305"])
def test_one_assumed_offering_cannot_make_the_archived_course_available_earlier(course):
    request = archived_request(course, assume_offered=[{"course": course, "term": "Spring 2031"}])
    result = solve_plan(request, repairs=False)
    assert result.validated and result.finish == "Spring 2031"
    (placement,) = result.assignments
    assert placement.offering.state == "assumed" and placement.enrollment.qualified is None
    wire = result.model_dump(mode="json")
    assert not check_plan(request, wire)
    wire["assignments"][0]["enrollment"]["qualified"] = True
    assert "Missing or incorrect registration evidence" in check_plan(request, wire)
    original = archived_request(course)
    assert solve_plan(original, repairs=False).status == "incomplete"
    info = explain(
        ExplainRequest(scenario=request, course=course, term="Fall 2030", action="why_not")
    )
    assert (
        info.enrollment.qualified is None and info.enrollment.source == placement.enrollment.source
    )
    assert any("current registration" in issue for issue in info.issues)
    assert any("offering" in issue and "Fall 2030" in issue for issue in info.issues)
    assert "Unsupported offering" in check_plan(original, result.model_dump(mode="json"))


@pytest.mark.parametrize("status", ["open", "full", "canceled"])
def test_a_partial_section_list_can_establish_an_archived_offering_only_in_its_term(status):
    code = "CS 1301"
    req = archived_request(code)
    req = PlanRequest.model_validate(
        req.model_dump()
        | {
            "snapshot": {
                "source": "Synthetic archived section",
                "synthetic": True,
                "snapshot_date": "2026-12-17",
                "sections": [
                    {
                        "course": code,
                        "crn": "A",
                        "term": "Spring 2031",
                        "status": status,
                        "delivery": "asynchronous",
                    }
                ],
            }
        }
    )
    result = solve_plan(req, repairs=False)
    if status == "canceled":
        assert not result.validated and result.status == "incomplete"
        return
    assert result.validated and result.finish == "Spring 2031"
    (assignment,) = result.assignments
    assert assignment.enrollment.qualified is None
    assert assignment.crn == ("A" if status == "open" else None)
    assert not check_plan(req, result.model_dump(mode="json"))
    if status == "full":
        assert assignment.offering.state == "unknown"
        earlier = archived_request(code)
        assert "Unsupported offering" in check_plan(earlier, result.model_dump(mode="json"))
