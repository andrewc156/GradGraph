"""Enumerate every timetable for the last 21 hours of a synthetic BSCS record."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import pairwise, product

from fixtures.transcripts import passing_record
from packages.planner.alternatives import ScenarioComparison, compare_plans
from packages.planner.explain import ExplainRequest, explain
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest

TERMS = ["Fall 2030", "Spring 2031", "Summer 2031", "Fall 2031"]
MONDAYS = ["2030-09-09", "2031-01-13", "2031-06-09", "2031-09-08"]
M, K = "Marietta", "Kennesaw"
# Each section meets once for 60 minutes. Entries give term, weekday, start and campus.
MENU = {
    "CS 3305": [(0, 0, 540, K), (0, 0, 720, M), (0, 1, 630, M), (1, 0, 660, M)],
    "CS 3503": [(0, 0, 610, M), (0, 1, 660, M), (1, 0, 730, M)],
    "SWE 3313": [(0, 2, 660, M), (0, 0, 810, K), (1, 1, 600, M), (1, 0, 620, K), (2, 0, 600, M)],
    "CS 3502": [(1, 2, 600, M), (1, 0, 540, K), (1, 0, 630, M), (2, 1, 660, M)],
    "CS 4308": [(1, 1, 660, M), (1, 0, 645, M), (2, 0, 720, M), (3, 1, 660, M)],
    "CS 4504": [(1, 0, 720, M), (2, 1, 740, M), (3, 1, 740, M)],
    "CS 4850": [(2, 2, 660, M), (3, 1, 810, M)],
}
ORDER = (
    "finish",
    "enrolled_hours",
    "unlisted_sections",
    "preference_cost",
    "peak",
    "idle_minutes",
    "campus_days",
    "campus_changes",
    "uncertain_courses",
    "repeated_hours",
)
PRIORITIES = {
    "earliest": ORDER,
    "balanced": ("peak", *ORDER[:4], *ORDER[5:]),
    "trips": ("untimed_hours", "campus_days", "campus_changes", *ORDER[:6], *ORDER[8:]),
}


def scenario():
    record = passing_record("2026-2027")
    record.attempts = [a for a in record.attempts if a.course not in MENU]
    sections = []
    for course, choices in MENU.items():
        for number, (term, day, start, campus) in enumerate(choices):
            on = date.fromisoformat(MONDAYS[term]) + timedelta(days=day)
            sections.append(
                {
                    "course": course,
                    "term": TERMS[term],
                    "status": "open",
                    "crn": f"{course.split()[1]}-{number}",
                    "delivery": "in_person",
                    "meetings": [
                        {
                            "days": [day],
                            "first": on,
                            "last": on,
                            "start": start,
                            "end": start + 60,
                            "campus": campus,
                        }
                    ],
                }
            )
    return PlanRequest(
        record=record,
        settings={
            "start": TERMS[0],
            "terms": 4,
            "deadline": TERMS[-1],
            "strict_terms": TERMS,
            "requested": list(MENU),
            "cap": 9,
            "summer_cap": 6,
            "earliest_start": 600,
            "avoid_summer": True,
            "preferred_campus": M,
            "travel": {"between": 45},
        },
        snapshot={
            "source": "Synthetic",
            "snapshot_date": "2026-12-17",
            "synthetic": True,
            "sections": sections,
            "coverage": [
                {"term": term, "subject": subject, "complete": True}
                for term in TERMS
                for subject in ("CS", "SWE")
            ],
        },
    )


def enumerate_plans():
    """Use only the seven course descriptions, time intervals and student preferences."""
    for choices in product(*(range(len(opts)) for opts in MENU.values())):
        slots = [opts[i] for opts, i in zip(MENU.values(), choices, strict=True)]
        terms = [t for t, _, _, _ in slots]
        structures, hardware, engineering, systems, languages, parallel, project = terms
        if max(structures, hardware) >= min(systems, languages, parallel):
            continue
        if systems > parallel or max(systems, engineering) >= project:
            continue
        loads = Counter(terms)
        peak = 3 * max(loads.values())
        if peak > 9 or loads[2] > 2:
            continue

        visits = defaultdict(list)
        penalty = int(2 in terms)
        for t, day, start, campus in slots:
            visits[t, day].append((start, campus))
            penalty += int(start < 600) + int(campus != M)
        gaps = [
            (b - a - 60, here != there)
            for meetings in visits.values()
            for (a, here), (b, there) in pairwise(sorted(meetings))
        ]
        if any(minutes < (45 if moving else 0) for minutes, moving in gaps):
            continue
        values = {
            "finish": max(terms) + 1,
            "enrolled_hours": 21,
            "unlisted_sections": 0,
            "preference_cost": penalty,
            "peak": peak,
            "idle_minutes": sum(g for g, _ in gaps),
            "campus_days": len(visits),
            "campus_changes": sum(move for _, move in gaps),
            "uncertain_courses": 0,
            "repeated_hours": 0,
            "untimed_hours": 0,
            "summer_credits": loads[2] * 3,
        }
        yield choices, values


def confirm(request, plan, feasible):
    assert plan.validated and plan.status == "optimal", (plan.diagnostic, plan.conflicts)
    assert check_plan(request, plan.model_dump(mode="json")) == []
    order = PRIORITIES[request.settings.objective]
    best = min(tuple(v[k] for k in order) for v in feasible.values())
    assert tuple(x.metric for x in plan.objectives) == order
    assert tuple(x.value for x in plan.objectives) == best
    assert all(x.proven and x.value == x.bound for x in plan.objectives)
    assert plan.finish == TERMS[best[order.index("finish")] - 1]
    chosen = {row.attempt.course: row for row in plan.assignments}
    assert set(chosen) == set(MENU)
    choices = tuple(int(chosen[code].crn.split("-")[1]) for code in MENU)
    for (code, slots), i in zip(MENU.items(), choices, strict=True):
        assert chosen[code].crn == f"{code.split()[1]}-{i}"
        assert chosen[code].attempt.term == TERMS[slots[i][0]]
    actual = feasible[choices]
    assert tuple(actual[k] for k in order) == best
    return actual


def check_delta(delta, before, after):
    assert delta.timing_complete and delta.credits == 0
    assert delta.terms == after["finish"] - before["finish"]
    assert delta.meeting_days == delta.campus_days
    for key in (
        "peak",
        "campus_days",
        "campus_changes",
        "idle_minutes",
        "summer_credits",
        "untimed_hours",
    ):
        assert getattr(delta, key) == after[key] - before[key]


def test_all_priorities_and_reported_tradeoffs_against_every_feasible_assignment():
    base = scenario()
    plans = dict(enumerate_plans())
    assert Counter(v["finish"] for v in plans.values()) == {3: 118, 4: 848}
    comparison = compare_plans(
        ScenarioComparison(
            kind="scenarios",
            scenario=base,
            alternatives=[
                {"label": k, "settings": base.settings.model_dump() | {"objective": k}}
                for k in ("balanced", "trips", "earliest")
            ],
        )
    )
    assert comparison.duplicates == ["earliest"]
    assert {a.variant.label for a in comparison.alternatives} == {"balanced", "trips"}
    original = confirm(base, comparison.reference, plans)
    assert original["finish"] == 3 and original["peak"] == 9
    for alt in comparison.alternatives:
        request = base.model_copy(update={"settings": alt.variant.settings})
        selected = confirm(request, alt.result, plans)
        check_delta(alt.delta, original, selected)
        if alt.variant.label == "balanced":
            assert selected["peak"] == 6
        else:
            assert selected["campus_days"] == 3 and selected["campus_changes"] == 0
        assert selected["finish"] == 4


def test_measured_bottleneck_under_the_same_section_and_travel_constraints():
    base = scenario()
    report = explain(ExplainRequest(scenario=base, course="CS 3305", action="delay"))
    feasible = {c: v for c, v in enumerate_plans() if MENU["CS 3305"][c[0]][0] > 0}
    assert len(feasible) == 30
    request = base.model_copy(update={"settings": report.settings})
    after = confirm(request, report.result, feasible)
    assert report.bottleneck and report.baseline_finish == TERMS[2] and after["finish"] == 4
    assert report.delta.terms == 1 and report.delta.finish_proven
    assert [(link.source, link.target) for link in report.chain] == [
        ("CS 3305", "CS 3502"),
        ("CS 3502", "CS 4850"),
    ]
