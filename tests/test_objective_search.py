"""Small independent timetable and enrollment oracle for all three profiles."""

from dataclasses import replace
from datetime import date, timedelta
from itertools import pairwise, product
from random import Random
from time import perf_counter

import pytest

from fixtures.transcripts import passing_record
from packages.planner.catalog import CURRENT
from packages.planner.domain import domain
from packages.planner.enrollment import Predicate
from packages.planner.model import PlanningModel
from packages.planner.optimize import optimize
from packages.planner.scenario import PlanRequest

TERMS = ["Fall 2030", "Spring 2031", "Summer 2031"]
STARTS = [date(2030, 9, 9), date(2031, 2, 3), date(2031, 6, 2)]
CODES = ["CS 3305", "CS 3502", "CS 4850", "CSE 2300", "CSE 3153"]
EARLIEST = (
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
ORDERS = {
    "earliest": EARLIEST,
    "balanced": ("peak", *EARLIEST[:4], *EARLIEST[5:]),
    "trips": (
        "untimed_hours",
        "campus_days",
        "campus_changes",
        *EARLIEST[:-4],
        "uncertain_courses",
        "repeated_hours",
    ),
}


def needs(rng):
    # Each list is one group of alternatives. A course may have several groups.
    return [
        [[(3, rng.choice(["prior", "same_term"])), (4, "prior_or_same")]]
        if rng.random() < 0.7
        else [],
        [[(0, rng.choice(["prior", "prior_or_same"]))]],
        [[(1, "prior"), (0, "same_term")]]
        + ([[(3, "prior_or_same")]] if rng.random() < 0.4 else []),
        [],
        [[(3, "prior")]] if rng.random() < 0.35 else [],
    ]


def valid(terms, rules, target, removed=None):
    def matches(source, relation):
        if source == removed or terms[source] < 0:
            return False
        a, b = terms[source], terms[target]
        return {"prior": a < b, "same_term": a == b, "prior_or_same": a <= b}[relation]

    return all(any(matches(c, op) for c, op in group) for group in rules[target])


def justified(terms, rules, loads, minimum):
    # Removing an optional course must break a constraint on an already needed course or term.
    remaining = {i for i in (3, 4) if terms[i] >= 0}
    justified = {0, 1, 2}
    while remaining:
        for i in sorted(remaining):
            if any(
                not valid(terms, rules, j, removed=i)
                or (terms[i] == terms[j] and loads[terms[i]] - 3 < minimum)
                for j in justified
            ):
                justified.add(i)
                remaining.remove(i)
                break
        else:
            return False
    return True


def enumerate_all(rules, slots, caps, minimum):
    # Three compulsory courses, two optional courses, and three terms.
    for placement in product(range(3), range(3), range(3), range(-1, 3), range(-1, 3)):
        loads = [3 * placement.count(t) for t in range(3)]
        if any(h and not minimum <= h <= c for c, h in zip(caps, loads, strict=True)):
            continue
        if any(not valid(placement, rules, i) for i, t in enumerate(placement) if t >= 0):
            continue
        if not justified(placement, rules, loads, minimum):
            continue
        classes = [slots[i, t] for i, t in enumerate(placement) if t >= 0]
        visits = {}
        cost = int(bool(loads[2]))
        for t, day, start, campus in classes:
            visits.setdefault((t, day), []).append((start, campus))
            cost += int(start < 600) + int(day == 2)
        trips = idle = 0
        for day in visits.values():
            events = sorted(day)
            for (start, a), (next_start, b) in pairwise(events):
                trips += int(a != b)
                idle += next_start - start - 50
        yield dict(
            zip(
                EARLIEST,
                (
                    max(placement) + 1,
                    sum(loads),
                    0,
                    cost,
                    max(loads),
                    idle,
                    len(visits),
                    trips,
                    0,
                    0,
                ),
                strict=True,
            )
        )


def snapshot(slots):
    rows = []
    for (i, t), (_, day, start, campus) in slots.items():
        rows.append(
            {
                "term": TERMS[t],
                "course": CODES[i],
                "crn": f"S{i}{t}",
                "delivery": "in_person",
                "status": "open",
                "meetings": [
                    {
                        "campus": campus,
                        "days": [day],
                        "start": start,
                        "end": start + 50,
                        "first": STARTS[t],
                        "last": STARTS[t] + timedelta(days=6),
                    }
                ],
            }
        )
    return {
        "sections": rows,
        "source": "Synthetic weekly oracle",
        "synthetic": True,
        "snapshot_date": "2026-12-17",
        "coverage": [
            {"term": t, "subject": s, "complete": True} for t in TERMS for s in ("CS", "CSE")
        ],
    }


@pytest.fixture(scope="module")
def pool():
    record = passing_record(CURRENT)
    record.attempts = [a for a in record.attempts if a.course not in CODES[:3]]
    assert sum(row.credits for row in record.attempts) == 111
    record.allocation_pins = {"ARCH1000": "free", "PSYC1101": "free"}
    base = PlanRequest(record=record, settings={"start": TERMS[0], "terms": 3})
    return record, domain(base)


def compile_rules(source, rules):
    options = []
    for o in source.options:
        if o.code not in CODES:
            continue
        groups = rules[CODES.index(o.code)]
        node = Predicate(
            operator="all_of",
            children=[
                Predicate(
                    operator="any_of",
                    children=[Predicate(operator=op, course=CODES[src]) for src, op in group],
                )
                for group in groups
            ],
        )
        options.append(replace(o, entry=o.entry.model_copy(update={"rule": node})))
    assert len(options) == 5
    return replace(source, options=options)


def test_optional_prerequisites_minima_and_all_tiebreakers_match_exhaustive_search(pool):
    record, source = pool
    rng = Random(53812)
    feasible = impossible = different = 0
    for case in range(48):
        rules = needs(rng)
        caps = [rng.choice([3, 6, 9, 12]) for _ in TERMS]
        minimum = rng.choice([0, 3, 6])
        slots = {
            (i, t): (t, rng.randrange(3), 480 + 100 * i, rng.choice(["Marietta", "Kennesaw"]))
            for t in range(3)
            for i in range(5)
        }
        witnesses = list(enumerate_all(rules, slots, caps, minimum))
        feasible += bool(witnesses)
        impossible += not witnesses
        winners = set()
        data = compile_rules(source, rules)
        for profile, order in ORDERS.items():
            req = PlanRequest(
                record=record,
                snapshot=snapshot(slots),
                settings={
                    "start": TERMS[0],
                    "terms": 3,
                    "caps": dict(zip(TERMS, caps, strict=True)),
                    "objective": profile,
                    "deadline": TERMS[2],
                    "strict_terms": TERMS,
                    "minimum": minimum,
                    "avoid_summer": True,
                    "earliest_start": 600,
                    "avoid_days": [2],
                    "travel": {"between": 45, "hard": True},
                },
            )
            actual = optimize(PlanningModel(req, data), perf_counter() + 3)
            assert actual.status == ("optimal" if witnesses else "infeasible"), (
                case,
                profile,
                rules,
                caps,
                minimum,
            )
            if not witnesses:
                continue
            assert tuple(o.metric for o in actual.stages) == order
            # This oracle requires a known meeting for every placement.
            best = min(tuple(0 if k == "untimed_hours" else w[k] for k in order) for w in witnesses)
            assert tuple(o.value for o in actual.stages) == best, (
                case,
                profile,
                rules,
                caps,
                minimum,
            )
            assert all(o.proven and o.value == o.bound for o in actual.stages)
            winners.add(
                tuple(
                    sorted(
                        (o.metric, o.value) for o in actual.stages if o.metric != "untimed_hours"
                    )
                )
            )
        different += len(winners) > 1
    assert feasible >= 15 and impossible >= 4 and different >= 8, (feasible, impossible, different)
