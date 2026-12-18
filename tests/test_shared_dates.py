"""A date belongs to the student, even when two imported terms share it."""

from datetime import date, timedelta

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.explain import ExplainRequest, explain
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import FixedWork, FlexibleWork, Meeting, Section, Week
from packages.planner.solve import solve_plan
from packages.planner.week_check import check_weeks

FIRST = date(2031, 5, 5)
LAST = FIRST + timedelta(days=7)
SPRING, SUMMER = "Spring 2031", "Summer 2031"


def meet(start, end, campus="Marietta", **fields):
    dates = {"first": FIRST, "last": LAST, "days": [FIRST.weekday()]}
    return Meeting(start=start, end=end, campus=campus, **(dates | fields))


def classes(term, crn, *meetings):
    return Section(
        term=term,
        course="CS 4306" if term == SPRING else "CS 4308",
        crn=crn,
        status="open",
        delivery="hybrid",
        meetings=meetings,
    )


def scenario(*sections, **settings):
    record = passing_record(CURRENT)
    missing = {s.course: s.term for s in sections}
    record.attempts = [a for a in record.attempts if a.course not in missing]
    return PlanRequest(
        record=record,
        settings={
            "start": SPRING,
            "terms": 2,
            "pins": missing,
            "strict_terms": [SPRING, SUMMER],
            **settings,
        },
        snapshot={
            "source": "Synthetic overlapping short sessions",
            "snapshot_date": "2026-12-17",
            "sections": list(sections),
            "synthetic": True,
            "coverage": [
                {"term": term, "subject": "CS", "complete": True} for term in (SPRING, SUMMER)
            ],
        },
    )


def verified(request):
    plan = solve_plan(request, repairs=False)
    assert plan.validated, (plan.status, plan.diagnostic, plan.conflicts)
    assert check_plan(request, plan.model_dump(mode="json")) == []
    return plan


def test_sections_cannot_overlap_across_a_calendar_boundary():
    spring = classes(SPRING, "1", meet(540, 600))
    overlap = classes(SUMMER, "2", meet(599, 660, exceptions=[FIRST]))
    assert not solve_plan(scenario(spring, overlap), repairs=False).validated
    touching = classes(SUMMER, "3", meet(600, 660))
    plan = verified(scenario(spring, touching, overlap))
    assert [p.crn for p in plan.assignments] == ["1", "3"]
    assert sum(w.gaps for w in plan.weeks) == 0


def test_an_exception_can_remove_the_only_shared_date():
    early = classes(SPRING, "1", meet(540, 600, exceptions=[FIRST]))
    late = classes(SUMMER, "2", meet(540, 600, exceptions=[LAST]))
    plan = verified(scenario(early, late))
    assert plan.complete_weeks == [SPRING, SUMMER]
    assert [w.campus_days for w in plan.weeks] == [1, 1]


def test_cross_term_online_class_splits_a_trip_and_counts_every_gap_once():
    early = classes(SPRING, "1", meet(540, 600), meet(690, 720, "Kennesaw"))
    online = FixedWork(term=SUMMER, meeting=meet(610, 660, "Online", exceptions=[LAST]))
    req = scenario(early, fixed=[online], travel={"between": 45})
    assert not solve_plan(req, repairs=False).validated
    req.settings.travel.hard = False
    plan = verified(req)
    assert [(w.changes, w.gaps, w.travel_shortfall) for w in plan.weeks] == [
        (2, 120, 15),
        (0, 10, 0),
    ]
    totals = {o.metric: o.value for o in plan.objectives}
    assert (totals["preference_cost"], totals["idle_minutes"]) == (15, 130)
    payload = plan.model_dump(mode="json")
    payload["weeks"][0].update(gaps=180, travel_shortfall=0)
    assert "Weekly totals disagree with the calendar" in check_plan(req, payload)


def test_why_not_checks_work_from_other_terms_on_the_actual_dates():
    course = classes(SPRING, "1", meet(540, 600))
    work = FixedWork(term=SUMMER, meeting=meet(610, 700, "Kennesaw"))
    req = scenario(course, fixed=[work], travel={"between": 45})
    report = explain(ExplainRequest(scenario=req, course="CS 4306", term=SPRING, action="why_not"))
    assert any("travel" in issue and "fixed" in issue for issue in report.issues)


def test_independent_calendar_rejects_overlapping_work_even_if_each_term_is_valid():
    work = [FixedWork(term=term, meeting=meet(540, 600)) for term in (SPRING, SUMMER)]
    req = scenario(fixed=work)
    weeks = [
        Week(
            term=w.term,
            sections=[],
            fixed=[w],
            shifts=[],
            campus_days=1,
            gaps=0,
            changes=0,
            travel_shortfall=0,
        )
        for w in work
    ]
    assert "Overlapping commitments" in check_weeks(req, [], weeks)


def job(term, earliest, latest, campus):
    return FlexibleWork(
        term=term,
        first=FIRST,
        last=LAST,
        days=[FIRST.weekday()],
        campus=campus,
        earliest=earliest,
        latest=latest,
        min_minutes=60,
        max_minutes=60,
        target_minutes=60,
        max_days=1,
    )


@pytest.mark.parametrize("early", [SPRING, SUMMER])
def test_shared_days_allow_either_order_of_flexible_shifts(early):
    jobs = [
        job(t, 540, 600, "Kennesaw") if t == early else job(t, 540, 690, "Marietta")
        for t in (SPRING, SUMMER)
    ]
    req = scenario(flexible=jobs, travel={"between": 30})
    plan = verified(req)
    assert not plan.assignments
    for w in plan.weeks:
        assert [s.start for s in w.shifts] == [540 if w.term == early else 630]
        assert (w.gaps, w.changes) == ((0, 0) if w.term == early else (60, 2))
    req.settings.travel.between = 31
    assert not solve_plan(req, repairs=False).validated


@pytest.mark.parametrize("location", ["Other", "TBA"])
def test_fixed_work_keeps_its_time_but_cannot_verify_a_commute(location):
    spring = classes(SPRING, "1", meet(540, 600))
    unclear = FixedWork(term=SUMMER, label="Private employer", meeting=meet(600, 660, location))
    req = scenario(
        spring, fixed=[unclear], travel={"between": 45}, objective="trips", deadline=SUMMER
    )
    plan = verified(req)
    assert plan.complete_weeks == [SPRING]
    assert plan.travel_review_terms == [SPRING, SUMMER]
    assert any("work location" in a and "travel" in a for a in plan.assumptions)
    assert "Private employer" not in str(plan.assumptions)
    assert "known campus" in plan.label.lower()
    altered = plan.model_dump(mode="json")
    altered["travel_review_terms"] = [SUMMER]
    assert "Unverified work location" in check_plan(req, altered)
    unclear.meeting.start = 599
    assert solve_plan(req, repairs=False).status == "infeasible"


def test_review_only_crosses_terms_on_shared_active_dates():
    job = FixedWork(term=SUMMER, meeting=meet(600, 660, "Other", exceptions=[FIRST]))
    plan = verified(scenario(classes(SPRING, "1", meet(540, 600, exceptions=[LAST])), fixed=[job]))
    assert plan.travel_review_terms == [SUMMER]
    job.meeting.campus = "Online"
    online = verified(scenario(classes(SPRING, "1", meet(540, 600)), fixed=[job]))
    assert online.travel_review_terms == []
