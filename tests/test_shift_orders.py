"""Check all shift placements on a date with two jobs and a fixed appointment."""

from itertools import pairwise, product

import pytest
from ortools.sat.python import cp_model

from packages.planner.schedule import FixedWork, Travel
from packages.planner.timetable import TermSchedule, add_timetables
from tests.test_shared_dates import FIRST, SPRING, SUMMER, job, meet


def calendar_cost(before, after, appointment, travel):
    # A tuple describes the start, end and place. Both jobs recur a week later.
    shifts = [(before, before + 60, "Marietta"), (after, after + 60, "Kennesaw")]
    costs = [0, 0, 0]
    for day in (shifts + [appointment], shifts):
        events = sorted(day)
        gaps = [right[0] - left[1] for left, right in pairwise(events)]
        if min(gaps) < 0:
            return None
        costs[1] += sum(gaps)
        visits = [i for i, event in enumerate(events) if event[2] != "Online"]
        for left, right in pairwise(visits):
            different = events[left][2] != events[right][2]
            costs[2] += different
            needed = travel.between if different else travel.local
            costs[0] += max(0, needed - max(gaps[left:right]))
    return None if travel.hard and costs[0] else tuple(costs)


@pytest.mark.parametrize("place", ["Kennesaw", "Marietta", "Online"])
@pytest.mark.parametrize("time", [540, 580, 615, 645, 660, 690, 730, 750])
@pytest.mark.parametrize("hard", [True, False])
def test_flexible_jobs_share_a_real_calendar_and_all_objectives_match_enumeration(
    place, time, hard
):
    model = cp_model.CpModel()
    travel = Travel(between=45, local=10, hard=hard)
    appointment = (time, time + 45, place)
    work = FixedWork(term=SPRING, meeting=meet(*appointment, last=FIRST))
    weeks = add_timetables(
        model,
        [
            TermSchedule(SPRING, [], [work], job(SPRING, 540, 810, "Marietta")),
            TermSchedule(SUMMER, [], [], job(SUMMER, 540, 810, "Kennesaw")),
        ],
        travel,
    )
    allowed = {}
    for pair in product(range(540, 751, 30), repeat=2):
        cost = calendar_cost(*pair, appointment, travel)
        if cost is not None:
            allowed[pair] = cost

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    if not allowed:
        assert solver.solve(model) == cp_model.INFEASIBLE
        return
    optimum = min(allowed.values())
    for index, key in enumerate(["travel_shortfall", "gaps", "changes"]):
        objective = sum(getattr(w, key) for w in weeks)
        model.minimize(objective)
        assert solver.solve(model) == cp_model.OPTIMAL
        assert solver.value(objective) == optimum[index]
        model.add(objective == optimum[index])
    chosen = tuple(w.read(solver).shifts[0].start for w in weeks)
    assert allowed[chosen] == optimum
