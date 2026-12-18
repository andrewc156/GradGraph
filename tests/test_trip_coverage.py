"""Fewer trips must not create fictitious savings from missing meeting information."""

from itertools import product

import pytest

from fixtures.transcripts import passing_record
from packages.planner.alternatives import plan_delta
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

FALL, SPRING = "Fall 2030", "Spring 2031"
CODE = "CS 4850"


def section(term, kind, crn):
    start, end = ("2030-09-02", "2030-12-06") if term == FALL else ("2031-01-06", "2031-04-25")
    return {
        "course": CODE,
        "crn": crn,
        "term": term,
        "status": "open",
        "delivery": kind,
        "meetings": [
            {
                "first": start,
                "last": end,
                "days": [0, 2],
                "start": 540,
                "end": 615,
                "campus": "Marietta",
            }
        ]
        if kind == "in_person"
        else [],
    }


def request(*sections, complete=False, **prefs):
    record = passing_record("2026-2027")
    record.attempts = [r for r in record.attempts if r.course != CODE]
    return PlanRequest(
        record=record,
        settings={"start": FALL, "terms": 2, "deadline": SPRING, "objective": "trips", **prefs},
        snapshot={
            "source": "Synthetic",
            "snapshot_date": "2026-12-17",
            "synthetic": True,
            "sections": sections,
            "coverage": [{"subject": "CS", "course": CODE, "term": FALL, "complete": complete}],
        },
    )


def solve(req):
    r = solve_plan(req, repairs=False)
    assert r.validated and r.status == "optimal", r.conflicts
    assert not check_plan(req, r.model_dump(mode="json"))
    return r


@pytest.mark.parametrize(
    "first,last,complete",
    list(
        product(
            ["in_person", "asynchronous", "online"],
            [None, "online", "in_person", "asynchronous"],
            [False, True],
        )
    ),
)
def test_two_term_oracle_compares_meeting_coverage_before_travel(first, last, complete):
    rows = [section(FALL, first, "fall")]
    if last:
        rows.append(section(SPRING, last, "spring"))
    req = request(*rows, complete=complete)
    r = solve(req)

    # Each legal alternative is (credits without timing, campus days, term number).
    # A wholly absent Spring listing and an unknown online format both lack times.
    def vector(kind, index):
        return (3 if kind in (None, "online") else 0, 2 if kind == "in_person" else 0, index)

    expected = min(vector(first, 1), vector(last, 2))
    scores = {o.metric: o.value for o in r.objectives}
    assert (scores["untimed_hours"], scores["campus_days"], scores["finish"]) == expected
    assert r.assignments[0].crn == ("fall" if expected[-1] == 1 else "spring")
    assert ("known" in r.label.lower()) == bool(expected[0])


def test_tba_does_not_displace_a_known_section_but_verified_async_can_save_both_days():
    real = section(FALL, "in_person", "physical")
    tba = section(FALL, "unknown", "unconfirmed")
    first = solve(request(real, tba))
    assert first.assignments[0].crn == "physical"
    online = solve(request(real, tba, section(FALL, "asynchronous", "web")))
    assert online.assignments[0].crn == "web"
    delta = plan_delta(first, online, FALL)
    assert delta.timing_complete and delta.campus_days == -2 and delta.untimed_hours == 0


def test_work_can_still_rule_out_the_only_known_time_in_exploratory_mode():
    real = section(FALL, "in_person", "physical")
    req = request(real, fixed=[{"term": FALL, "meeting": real["meetings"][0]}])
    result = solve(req)
    assert result.finish == FALL
    assert result.assignments[0].crn is None
    assert any("3 credits" in a and "trip" in a for a in result.assumptions)
    witness = result.model_dump(mode="json")
    witness["objectives"][0].update(value=0, bound=0)
    assert "Objective totals mismatch" in check_plan(req, witness)


def test_a_later_unverified_term_does_not_claim_a_known_travel_gain():
    first = section(FALL, "in_person", "physical")
    base = solve(request(first, complete=True))
    later = solve(request(first, complete=True, pins={CODE: SPRING}))
    delta = plan_delta(base, later, FALL)
    assert delta.untimed_hours == 3 and delta.campus_days == -2
    assert not delta.timing_complete
    assert "fewer known campus" not in delta.tradeoff
    assert "cannot establish" in delta.tradeoff
