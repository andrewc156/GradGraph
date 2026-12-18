"""Calendar differences must reflect actual meetings, including short terms and exceptions."""

from fixtures.transcripts import passing_record
from packages.planner.alternatives import ScenarioComparison, Variant, compare_plans, plan_delta
from packages.planner.catalog import CURRENT
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

FALL = "Fall 2030"
SPRING = "Spring 2031"
MEETING = {
    "first": "2030-09-02",
    "last": "2030-09-04",
    "days": [0, 2],
    "exceptions": ["2030-09-02"],
    "start": 600,
    "end": 720,
    "campus": "Marietta",
}
JOB = {"term": FALL, "label": "Private work label", "meeting": MEETING}


def scenario(course=False, **settings):
    record = passing_record(CURRENT)
    if course:
        record.attempts = [a for a in record.attempts if a.course != "CS 4850"]
    return PlanRequest(
        record=record,
        settings={"start": FALL, "terms": 1, **settings},
        snapshot={
            "source": "Synthetic",
            "synthetic": True,
            "snapshot_date": "2026-12-17",
            "sections": [
                {
                    "term": FALL,
                    "crn": "A",
                    "course": "CS 4850",
                    "status": "open",
                    "delivery": "in_person",
                    "meetings": [MEETING],
                }
            ],
        },
    )


def result(req):
    p = solve_plan(req, repairs=False)
    assert p.validated and not check_plan(req, p.model_dump(mode="json"))
    return p


def test_a_new_start_cannot_delay_a_degree_that_is_already_covered():
    before = scenario(fixed=[JOB])
    after = scenario(start=SPRING)
    response = compare_plans(
        ScenarioComparison(
            kind="scenarios",
            scenario=before,
            alternatives=[Variant(label="No job", settings=after.settings)],
        )
    )
    delta = response.alternatives[0].delta
    assert delta.terms == 0 and "unchanged" in delta.tradeoff
    assert delta.campus_days == -1 and len(delta.shifts_removed) == 1
    description = delta.shifts_removed[0]
    assert "Wed" in description and "10:00" in description and "Mon" not in description
    assert "Private" not in description and "2030-09-02" not in description


def test_cancelled_monday_does_not_cost_a_preference_or_create_a_second_meeting_day():
    req = scenario(True, avoid_days=[0])
    after = result(req)
    assert next(o.value for o in after.objectives if o.metric == "preference_cost") == 0
    before = result(scenario())
    delta = plan_delta(before, after, FALL)
    assert delta.meeting_days == delta.campus_days == 1
    assert delta.terms == 1
    req.settings.avoid_days = [2]
    assert next(o.value for o in result(req).objectives if o.metric == "preference_cost") == 1


def test_same_fixed_job_in_a_different_order_is_a_duplicate_plan():
    other = JOB | {"label": "Renamed", "meeting": MEETING | {"days": [2, 0]}}
    req = scenario(fixed=[JOB])
    variant = Variant(label="Same shifts", settings=scenario(fixed=[other]).settings)
    response = compare_plans(
        ScenarioComparison(kind="scenarios", scenario=req, alternatives=[variant])
    )
    assert response.duplicates == ["Same shifts"] and not response.alternatives


def test_one_covered_record_uses_the_other_plans_actual_horizon_length():
    covered = result(scenario(start=SPRING))
    scheduled = result(scenario(True))
    assert plan_delta(covered, scheduled, SPRING, FALL).terms == 1
    assert plan_delta(scheduled, covered, FALL, SPRING).terms == -1


def test_shift_changes_include_only_working_dates_and_respect_internal_holidays():
    job = {
        "term": FALL,
        "days": [2],
        "first": "2030-09-04",
        "last": "2030-10-02",
        "exceptions": ["2030-09-04", "2030-09-18", "2030-10-02"],
        "campus": "Marietta",
        "earliest": 600,
        "latest": 720,
        "target_minutes": 120,
        "min_minutes": 120,
        "max_minutes": 120,
        "max_days": 1,
    }
    before = result(scenario(flexible=[job]))
    after = result(scenario(fixed=[JOB]))
    delta = plan_delta(before, after, FALL)
    assert delta.shifts_removed == [
        "Fall 2030 · Wed 10:00–12:00 · Marietta · 2030-09-11–2030-09-25 except 2030-09-18"
    ]
    assert delta.shifts_added == ["Fall 2030 · Wed 10:00–12:00 · Marietta · 2030-09-04"]
    separate = [
        JOB | {"meeting": MEETING | {"first": d, "last": d, "exceptions": []}}
        for d in ("2030-09-11", "2030-09-25")
    ]
    same = plan_delta(before, result(scenario(fixed=separate)), FALL)
    assert not same.shifts_added and not same.shifts_removed


def test_unknown_job_location_cannot_account_for_a_saved_trip():
    before = result(scenario(fixed=[JOB]))
    unknown = JOB | {"meeting": MEETING | {"campus": "TBA"}}
    after = result(scenario(fixed=[unknown]))
    delta = plan_delta(before, after, FALL)
    assert not delta.timing_complete
    assert delta.campus_days == -1
    assert "work location" in delta.tradeoff
    assert "Private work label" not in delta.tradeoff
