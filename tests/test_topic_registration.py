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
        assert sorted({entry.credits, *entry.variable} - {0}) == policy.hours
        if 0 in entry.variable:
            assert code == "IS 3397" and entry.variable == [0, 3]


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


def topic_record(second):
    record = passing_record("2020-2021")
    record.attempts = [a for a in record.attempts if a.course not in {"ARCH 1000", "PSYC 1101"}]
    assert sum(r.credits for r in record.attempts) == 115
    record.as_of = "Fall 2026"
    for i, (topic, term, hours) in enumerate([("One", TERM, 2), ("Two", second, 3)]):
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
    return record


def test_two_confirmed_variable_topics_fill_a_five_hour_gap_only_with_both_clearances():
    record = topic_record("Summer 2027")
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


def repeated_term(**changes):
    record = topic_record(TERM)
    values = {
        "kind": "repeat",
        "courses": [CYBR],
        "start": TERM,
        "until": TERM,
        "topic": "Two",
        "status": "documented",
        "evidence": "Synthetic department repeat override",
    }
    record.approvals.append(Approval(**(values | changes)))
    return PlanRequest(
        record=record,
        settings={
            "start": TERM,
            "terms": 1,
            "pins": {CYBR: TERM},
            "assume_offered": [{"course": CYBR, "term": TERM}],
        },
    )


def test_registered_topics_need_distinct_credit_and_a_term_specific_override():
    req = repeated_term()
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {TERM: 5} and plan.audit.earned == 120
    assert len(plan.assignments) == 2 and not check_plan(req, plan.model_dump(mode="json"))
    proof = next(x.enrollment for x in plan.assignments if x.attempt.topic == "Two")
    assert 3 in proof.clearances
    assert any(s.source_id == "registration.duplicate" for s in proof.supplemental)
    req.record.approvals.pop()
    violations = check_plan(req, plan.model_dump(mode="json"))
    assert any("repeat override" in v for v in violations)
    blocked = solve_plan(req, repairs=False)
    assert blocked.status == "incomplete" and any("repeat override" in e for e in blocked.conflicts)


@pytest.mark.parametrize(
    "changes",
    [
        {"start": None},
        {"until": None},
        {"topic": "Other"},
        {"topic": ""},
        {"courses": ["AMST 3740"]},
        {"status": "hypothetical"},
        {"status": "pending"},
        {"start": "Summer 2027", "until": "Summer 2027"},
    ],
)
def test_broad_or_unrelated_repeat_override_cannot_unlock_an_extra_registration(changes):
    req = repeated_term(**changes)
    result = solve_plan(req, repairs=False)
    assert result.status == "incomplete" and any(CYBR in e and TERM in e for e in result.conflicts)


def test_repeat_override_neither_substitutes_for_course_permission_nor_earns_a_topic_twice():
    req = repeated_term()
    req.record.approvals.pop(1)
    assert not solve_plan(req, repairs=False).validated
    req = repeated_term()
    req.record.attempts[-1].topic = "ONE"
    assert not solve_plan(req, repairs=False).validated


def with_sections(complete=True, locked=False):
    from packages.planner.schedule import SectionSnapshot

    req = repeated_term()
    req.settings.assume_offered.clear()
    if locked:
        req.settings.section_locks[CYBR] = "12"
    req.snapshot = SectionSnapshot.model_validate(
        {
            "source": "Synthetic simultaneous topics",
            "snapshot_date": "2026-12-17",
            "synthetic": True,
            "coverage": [{"term": TERM, "subject": "CYBR", "complete": complete}],
            "sections": [
                {
                    "course": CYBR,
                    "term": TERM,
                    "crn": crn,
                    "topic": topic,
                    "credits": hrs,
                    "status": "open",
                    "delivery": "in_person",
                    "meetings": [
                        {
                            "days": [0],
                            "campus": "Marietta",
                            "first": "2027-01-11",
                            "last": "2027-04-26",
                            "start": start,
                            "end": start + 60,
                        }
                    ],
                }
                for topic, crn, hrs, start in [("Two", "12", 3, 720), ("One", "11", 2, 540)]
            ],
        }
    )
    return req


def test_distinct_same_term_sections_must_match_by_topic_and_credit_not_just_code():
    req = with_sections(locked=True)
    req.settings.strict_terms = [TERM]
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {TERM: 5}
    assert {(a.attempt.topic, a.crn) for a in plan.assignments} == {("One", "11"), ("Two", "12")}
    assert len(plan.weeks[0].sections) == 2
    assert not check_plan(req, plan.model_dump(mode="json"))
    bad = plan.model_dump(mode="json")
    first, second = bad["assignments"]
    first["crn"], second["crn"] = second["crn"], first["crn"]
    assert any("Section" in e for e in check_plan(req, bad))
    req.snapshot.sections[0].meetings[0].start = 540
    req.snapshot.sections[0].meetings[0].end = 600
    assert not solve_plan(req, repairs=False).validated


@pytest.mark.parametrize("locked", [True, False])
def test_a_missing_topic_does_not_erase_the_known_section_from_a_partial_schedule(locked):
    req = with_sections(complete=False, locked=locked)
    req.snapshot.sections.pop()
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.loads == {TERM: 5}
    assert {(a.attempt.topic, a.crn) for a in plan.assignments} == {("One", None), ("Two", "12")}
    assert not check_plan(req, plan.model_dump(mode="json"))
    req.snapshot.coverage[0].complete = True
    assert not solve_plan(req, repairs=False).validated


def test_waitlisted_topic_does_not_make_both_sections_uncertain():
    req = with_sections()
    req.snapshot.sections[0].status = "waitlisted"
    req.settings.waitlist = True
    plan = solve_plan(req, repairs=False)
    assert plan.validated and not check_plan(req, plan.model_dump(mode="json"))
    assert next(o.value for o in plan.objectives if o.metric == "uncertain_courses") == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_registered_topic_occupies_the_first_place_and_each_extra_needs_its_own_override(reverse):
    req = repeated_term()
    rows = req.record.attempts
    rows[-2].status = "in_progress"
    other = rows[-1].model_copy(update={"topic": "Three", "id": "third"})
    rows.append(other)
    req.record.approvals.append(decision(CYBR, other.topic))
    if reverse:
        rows.reverse()
    blocked = solve_plan(req, repairs=False)
    assert blocked.status == "incomplete" and "repeat override" in blocked.conflicts[0]
    req.record.approvals.append(req.record.approvals[2].model_copy(update={"topic": "Three"}))
    accepted = solve_plan(req, repairs=False)
    assert accepted.validated and accepted.loads == {TERM: 8}
    assert not check_plan(req, accepted.model_dump(mode="json"))


def test_existing_enrollments_do_not_require_a_new_repeat_override():
    req = repeated_term()
    req.record.approvals.pop()
    for row in req.record.attempts[-2:]:
        row.status = "in_progress"
    accepted = solve_plan(req, repairs=False)
    assert accepted.validated and accepted.loads == {TERM: 5}
    assert all(a.attempt.status == "in_progress" for a in accepted.assignments)
    assert not check_plan(req, accepted.model_dump(mode="json"))


def test_is_course_routes_preserve_english_math_and_each_of_the_five_b_minimums():
    def prior(code):
        return Attempt(
            id=code.replace(" ", ""), course=code, term="Fall 2026", grade="B", credits=3
        )

    english, math = prior("ENGL 1101"), prior("MATH 1113")
    assert enrollment_check("IS 2200", TERM, [english, math], []).qualified
    for rows in [[english], [math], [english, math.model_copy(update={"grade": "D"})]]:
        assert not enrollment_check("IS 2200", TERM, rows, []).qualified

    foundation = [prior(c) for c in ["ACCT 2101", "ACCT 2102", "ECON 2105", "ECON 2106", "IS 2200"]]
    assert enrollment_check("IS 3100", TERM, foundation, []).qualified
    for row in foundation:
        row.grade = "C"
        assert not enrollment_check("IS 3100", TERM, foundation, []).qualified
        row.grade = "B"
    assert enrollment_check("IS 3100", TERM, [], [decision("IS 3100")]).qualified


def test_field_experience_needs_prior_course_and_matching_advisor_clearance():
    code = "IS 3397"
    before = Attempt(id="before", course="IS 3100", term="Fall 2026", grade="C", credits=3)
    approval = decision(code, "Project")
    assert enrollment_check(code, TERM, [before], [approval], topic="Project").qualified
    for rows, approvals in [
        ([], [approval]),
        ([before.model_copy(update={"term": TERM})], [approval]),
        ([before.model_copy(update={"grade": "D"})], [approval]),
        ([before], []),
        ([before], [decision(code)]),
        ([before], [decision(code, "Other project")]),
    ]:
        assert not enrollment_check(code, TERM, rows, approvals, topic="Project").qualified


def test_solver_can_only_propose_the_credit_bearing_experience_and_replay_rejects_zero():
    code = "IS 3397"
    record = passing_record("2020-2021")
    record.as_of = "Fall 2026"
    record.attempts.append(
        Attempt(id="before", course="IS 3100", term=record.as_of, grade="B", credits=3)
    )
    record.approvals.append(decision(code, "Project"))
    req = PlanRequest(
        record=record,
        settings={
            "start": TERM,
            "terms": 1,
            "requested": [code],
            "assume_offered": [{"course": code, "term": TERM}],
        },
    )
    solved = solve_plan(req, repairs=False)
    assert solved.validated and len(solved.assignments) == 1
    attempt = solved.assignments[0].attempt
    assert attempt.course == code and attempt.topic == "Project" and attempt.credits == 3
    plan = solved.model_dump(mode="json")
    assert not check_plan(req, plan)
    plan["assignments"][0]["attempt"]["credits"] = 0
    assert any("noncredit" in issue for issue in check_plan(req, plan))
