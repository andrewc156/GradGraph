"""KSU campus status is different from preferred delivery and meeting location."""

import pytest
from pydantic import ValidationError

from fixtures.transcripts import passing_record
from packages.planner.enrollment import enrollment_check
from packages.planner.explain import ExplainRequest, explain
from packages.planner.offerings import ImportRequest, import_sections
from packages.planner.plan_check import check_plan
from packages.planner.planning_data import offering
from packages.planner.records import Approval
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import Section, SectionSnapshot
from packages.planner.solve import solve_plan
from packages.planner.week_check import check_weeks

TERM = "Fall 2030"
COURSE = "CS 4850"


def section(crn="1", delivery="asynchronous", **kwargs):
    return Section(term=TERM, course=COURSE, crn=crn, status="open", delivery=delivery, **kwargs)


def request(*sections, online=True, complete=True, **settings):
    rec = passing_record("2026-2027")
    rec.attempts = [a for a in rec.attempts if a.course != COURSE]
    snapshot = SectionSnapshot(
        source="Synthetic campus test",
        synthetic=True,
        snapshot_date="2030-01-01",
        sections=list(sections),
        coverage=[{"subject": "CS", "term": TERM, "complete": complete}],
    )
    return PlanRequest(
        record=rec,
        snapshot=snapshot,
        settings={"start": TERM, "terms": 1, "online_learner": online, **settings},
    )


def result(req):
    ans = solve_plan(req, repairs=False)
    assert ans.validated and not check_plan(req, ans.model_dump(mode="json")), (
        ans.status,
        ans.diagnostic,
    )
    return ans


@pytest.mark.parametrize("term", ["Fall 2026", "Spring 2027", "Summer 2027", "Fall 2030"])
def test_cryptography_uses_the_official_campus_even_with_an_online_section(term):
    rows = passing_record("2026-2027").attempts
    for a in rows:
        a.term = "Spring 2026"
    proof = enrollment_check("CS 3626", term, rows, [])
    assert proof.qualified and "Online Learner" in proof.condition
    decision = Approval(
        kind="permission", courses=["CS 3626"], status="documented", evidence="Synthetic permission"
    )
    blocked = enrollment_check("CS 3626", term, rows, [decision], online_learner=True)
    assert not blocked.qualified and "Online Learner" in " ".join(blocked.unmet)
    sources = [s for s in proof.supplemental if s.source_id.startswith("owl.")]
    assert len(sources) == 1
    assert sources[0].effective_from == (term if term != TERM else "Summer 2027")
    assert "Online Learner" in sources[0].finding


def test_online_status_blocks_the_course_only_in_future_ksu_registration():
    rec = passing_record("2026-2027", "cyber")
    req = PlanRequest(record=rec, settings={"start": TERM, "terms": 1, "online_learner": True})
    assert not result(req).assignments
    credit = next(a for a in rec.attempts if a.course == "CS 3626")
    req.record.attempts.remove(credit)
    req.snapshot = SectionSnapshot(
        source="Synthetic",
        synthetic=True,
        snapshot_date="2030-01-01",
        sections=[section().model_copy(update={"course": credit.course})],
    )
    assert solve_plan(req, repairs=False).status == "infeasible"
    why = explain(ExplainRequest(scenario=req, course=credit.course, action="why_not", term=TERM))
    assert any("Online Learner" in note for note in why.issues)
    req.settings.online_learner = False
    req.settings.preferred_delivery = "asynchronous"
    assert result(req).assignments[0].crn == "1"
    req.settings.online_learner = True
    credit.origin = "transfer"
    credit.accepted = True
    req.record.attempts.append(credit)
    assert not result(req).assignments


@pytest.mark.parametrize(
    ("delivery", "allowed"),
    [
        ("asynchronous", True),
        ("synchronous", True),
        ("online", True),
        ("hybrid", False),
        ("in_person", False),
    ],
)
def test_only_fully_online_sections_can_be_chosen(delivery, allowed):
    req = request(section(delivery=delivery))
    if allowed:
        assert result(req).assignments[0].crn == "1"
    else:
        assert solve_plan(req, repairs=False).status == "infeasible"
        req.settings.online_learner = False
        assert result(req).assignments[0].crn == "1"


def test_an_online_delivery_label_cannot_hide_a_required_physical_meeting():
    meeting = {
        "first": "2030-09-02",
        "last": "2030-09-02",
        "days": [0],
        "start": 555,
        "end": 610,
        "campus": "Marietta",
    }
    req = request(section(delivery="online", meetings=[meeting]))
    assert solve_plan(req, repairs=False).status == "infeasible"


def test_a_reserved_online_section_cannot_replace_an_unrestricted_cohort():
    for online, crn in [(False, "1"), (True, "2")]:
        req = request(
            section("1", campus_restriction="main"),
            section("2", campus_restriction="online_learner"),
            online=online,
            strict_terms=[TERM],
        )
        answer = result(req)
        assert answer.assignments[0].crn == crn
        session = answer.weeks[0]
        assert session.sections[0].crn == crn
        req.settings.online_learner = not online
        assert any(
            "campus" in issue.lower()
            for issue in check_weeks(req, [answer.assignments[0].attempt], [session])
        )
        assert check_plan(req, answer.model_dump(mode="json"))
        req.settings.section_locks = {COURSE: crn}
        req.settings.pins = {COURSE: TERM}
        assert not solve_plan(req, repairs=False).validated


def test_unverified_formats_still_require_confirmation_and_respect_the_unknown_setting():
    req = request(section(delivery="unknown"))
    assert not result(req).complete_weeks
    req.settings.allow_unknown = False
    assert solve_plan(req, repairs=False).status == "incomplete"
    req = request(section(delivery="in_person"), complete=False)
    projected = result(req).assignments[0]
    assert projected.offering.state == "unknown" and projected.crn is None
    assert any("fully online" in note for note in projected.warnings)


def test_campus_limits_apply_to_forecasts_and_allow_an_explicit_dated_assumption():
    req = request()
    req.snapshot = None
    spring = "Spring 2027"
    assert offering(req, COURSE, spring).state == "not_expected"
    assert "fully online" in offering(req, COURSE, spring).detail
    mixed = offering(req, "CS 3502", spring)
    assert mixed.state == "forecast" and mixed.formats == ["online"]
    req.settings.online_learner = False
    assert offering(req, COURSE, spring).state == "forecast"
    assert "in_person" in offering(req, "CS 3502", spring).formats
    req = PlanRequest(
        record={"attempts": []},
        settings={"online_learner": True, "assume_offered": [{"term": spring, "course": COURSE}]},
    )
    assert offering(req, COURSE, spring).state == "assumed"


def test_csv_carries_the_declared_campus_separately_from_the_campus_of_a_meeting():
    text = (
        "source,snapshot_date,course,term,crn,status,delivery,campus_restriction\n"
        "Local,2027-01-01,CS 3502,Spring 2027,001,open,asynchronous,online_learner\n"
    )
    data = import_sections(ImportRequest(format="csv", content=text))
    assert data.sections[0].campus_restriction == "online_learner"
    with pytest.raises(ValueError):
        import_sections(
            ImportRequest(format="csv", content=text.replace("online_learner", "Marietta"))
        )
    with pytest.raises(ValidationError):
        section(campus_restriction="online_learner", delivery="hybrid")
