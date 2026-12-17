from datetime import date

import pytest
from ortools.sat.python import cp_model

from packages.planner.schedule import FixedWork, FlexibleWork, Meeting, Section, Travel
from packages.planner.timetable import add_timetable

TERM = "Fall 2026"
FIRST = date(2026, 9, 7)
SECOND = date(2026, 9, 14)
THIRD = date(2026, 9, 21)
LAST = date(2026, 9, 28)


def meeting(start, end, campus="Marietta", **options):
    dates = {"days": [0], "first": FIRST, "last": LAST} | options
    return Meeting(start=start, end=end, campus=campus, **dates)


def section(crn, *meetings):
    return Section(
        term=TERM,
        course="CS 3305",
        crn=crn,
        status="open",
        delivery="hybrid" if meetings else "asynchronous",
        meetings=list(meetings),
    )


def work(**options):
    defaults = {
        "term": TERM,
        "days": [0],
        "first": FIRST,
        "last": LAST,
        "campus": "Marietta",
        "earliest": 600,
        "latest": 900,
        "min_minutes": 120,
        "max_minutes": 240,
        "max_days": 1,
        "target_minutes": 120,
    }
    return FlexibleWork(**(defaults | options))


def solve(*meetings, fixed=(), flexible=None, travel=None):
    model = cp_model.CpModel()
    sections = [(section(str(i), m), model.new_constant(1)) for i, m in enumerate(meetings)]
    week = add_timetable(
        model,
        TERM,
        sections,
        [FixedWork(term=TERM, meeting=m) for m in fixed],
        flexible,
        travel or Travel(),
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        return None
    assert status == cp_model.OPTIMAL
    return week.read(solver)


def test_empty_and_async_have_no_timed_commitments():
    model = cp_model.CpModel()
    course = section("async")
    week = add_timetable(model, TERM, [(course, model.new_constant(1))], [], None, Travel())
    solver = cp_model.CpSolver()
    assert solver.solve(model) == cp_model.OPTIMAL
    result = week.read(solver)
    assert result.sections == [course]
    assert result.model_copy(update={"sections": []}) == solve()
    assert (result.campus_days, result.changes, result.gaps, result.travel_shortfall) == (
        0,
        0,
        0,
        0,
    )


def test_shared_dates_and_half_open_boundaries():
    early = meeting(600, 660, last=SECOND)
    late = meeting(600, 660, "Kennesaw", first=THIRD)
    visit = meeting(660, 720, "Online", first=SECOND, last=THIRD)
    result = solve(early, late, visit, travel=Travel(between=60))
    assert (result.campus_days, result.changes, result.gaps) == (1, 0, 0)
    assert solve(early, meeting(659, 720, first=SECOND)) is None
    assert solve(early, meeting(659, 720, first=SECOND, exceptions=[SECOND])) is not None


def test_fixed_work_conflicts_even_with_soft_travel():
    job = meeting(600, 720)
    online = meeting(719, 780, "Online")
    assert solve(online, fixed=[job], travel=Travel(hard=False)) is None
    assert solve(fixed=[job, online]) is None


@pytest.mark.parametrize("campus", ["Online", "Other", "TBA"])
def test_non_campus_blocks_reserve_time_without_adding_a_trip(campus):
    unavailable = meeting(0, 60, campus)
    assert solve(fixed=[unavailable]).campus_days == 0
    assert solve(meeting(59, 120), fixed=[unavailable]) is None
    result = solve(meeting(60, 1440), fixed=[unavailable], travel=Travel(local=15, between=30))
    assert (result.campus_days, result.changes, result.gaps) == (1, 0, 0)


@pytest.mark.parametrize("campus,buffer", [("Marietta", 10), ("Kennesaw", 45)])
def test_travel_boundary_to_fixed_work(campus, buffer):
    travel = Travel(local=10, between=45)
    job = meeting(720, 900, campus)
    assert solve(meeting(600, 721 - buffer), fixed=[job], travel=travel) is None
    result = solve(meeting(600, 720 - buffer), fixed=[job], travel=travel)
    assert result.fixed == [FixedWork(term=TERM, meeting=job)]
    assert (result.gaps, result.travel_shortfall) == (4 * buffer, 0)


def test_online_splits_travel_and_exceptions_change_daily_totals():
    morning = meeting(540, 600)
    online = meeting(620, 660, "Online", exceptions=[FIRST])
    afternoon = meeting(690, 750, "Kennesaw", exceptions=[LAST])
    assert solve(morning, online, afternoon, travel=Travel(between=31)) is None
    assert solve(morning, online, afternoon, travel=Travel(between=30)) is not None
    result = solve(morning, online, afternoon, travel=Travel(between=40, hard=False))
    assert result.campus_days == 1
    assert result.changes == 3
    assert result.gaps == 90 + 2 * (20 + 30) + 20
    assert result.travel_shortfall == 2 * 10


def test_only_consecutive_physical_visits_use_the_longest_free_interval():
    result = solve(
        meeting(480, 510),
        meeting(555, 600, "Online"),
        meeting(605, 650, "Kennesaw"),
        meeting(650, 680, "Kennesaw"),
        meeting(690, 720),
        travel=Travel(between=45, local=15, hard=False),
    )
    assert result.changes == 4 * 2
    assert result.gaps == 4 * (45 + 5 + 10)
    assert result.travel_shortfall == 4 * (15 + 35)


def test_section_selection_controls_every_meeting_and_objective():
    model = cp_model.CpModel()
    choices = [
        section("conflict", meeting(660, 720), meeting(680, 740, "Online")),
        section("change", meeting(690, 720, "Kennesaw")),
        section("extra", meeting(660, 720, days=[1])),
        section("local", meeting(675, 720), meeting(735, 780, "Online")),
    ]
    selected = [(s, model.new_bool_var(s.crn)) for s in choices]
    model.add_exactly_one(flag for _, flag in selected)
    fixed = [FixedWork(term=TERM, meeting=meeting(600, 660))]
    week = add_timetable(model, TERM, selected, fixed, None, Travel(between=45, hard=False))
    solver = cp_model.CpSolver()
    for objective, expected in [
        (week.campus_days, 1),
        (week.changes, 0),
        (week.travel_shortfall, 0),
        (week.gaps, 120),
    ]:
        model.minimize(objective)
        assert solver.solve(model) == cp_model.OPTIMAL
        assert solver.value(objective) == expected
        model.add(objective == expected)
    assert week.read(solver).sections == [choices[-1]]


def test_minimize_shortfall_ignores_unselected_online_blocks():
    model = cp_model.CpModel()
    choices = [
        section("middle", meeting(620, 640, "Online")),
        section("early", meeting(600, 620, "Online")),
    ]
    selected = [(s, model.new_bool_var(s.crn)) for s in choices]
    model.add_exactly_one(flag for _, flag in selected)
    fixed = [FixedWork(term=TERM, meeting=meeting(540, 600))]
    job = work(earliest=660, latest=780, campus="Kennesaw")
    week = add_timetable(model, TERM, selected, fixed, job, Travel(between=45, hard=False))
    model.minimize(week.travel_shortfall)
    solver = cp_model.CpSolver()
    assert solver.solve(model) == cp_model.OPTIMAL
    result = week.read(solver)
    assert result.sections == [choices[1]]
    assert result.shifts == [meeting(660, 780, "Kennesaw")]
    assert (result.changes, result.gaps, result.travel_shortfall) == (4, 160, 20)


def test_shift_grid_uses_window_origin_and_respects_travel_and_exceptions():
    job = work(earliest=607, latest=820, grid=20, exceptions=[FIRST])
    result = solve(
        meeting(540, 637, "Kennesaw"),
        meeting(660, 780, "Online", last=FIRST),
        meeting(807, 860, "Online"),
        flexible=job,
        travel=Travel(between=45),
    )
    assert result.shifts == [meeting(687, 807, exceptions=[FIRST])]
    assert (result.campus_days, result.changes, result.gaps) == (1, 3, 3 * 50 + 23 + 27)
    assert solve(meeting(540, 643, "Kennesaw"), flexible=job, travel=Travel(between=45)) is None


def test_shift_recurs_at_the_same_time_even_when_sessions_do_not_overlap():
    early = meeting(600, 750, last=SECOND)
    late = meeting(750, 900, first=THIRD)
    assert solve(early, late, flexible=work()) is None
    assert solve(early, late, flexible=work(exceptions=[FIRST, SECOND])) is not None


def test_online_work_cannot_double_as_transit():
    job = work(earliest=630, latest=750, campus="Online")
    visits = [meeting(540, 600), meeting(780, 840, "Kennesaw")]
    assert solve(*visits, flexible=job, travel=Travel(between=45)) is None
    result = solve(*visits, flexible=job, travel=Travel(between=45, hard=False))
    assert result.travel_shortfall == 4 * 15
    assert solve(flexible=job).campus_days == 0


def test_no_tiny_fragments_or_second_shift_same_weekday():
    split = meeting(720, 780, "Online")
    assert solve(split, flexible=work(min_minutes=60, target_minutes=240)) is None
    assert solve(meeting(690, 810), flexible=work()) is None


@pytest.mark.parametrize(
    "options",
    [
        {"target_minutes": 270},
        {"min_minutes": 121},
        {"max_minutes": 119, "min_minutes": 60},
        {"earliest": 870},
        {"days": [0, 1], "max_minutes": 120, "target_minutes": 240},
        {
            "days": [0, 1],
            "max_minutes": 120,
            "target_minutes": 240,
            "max_days": 2,
            "exceptions": [FIRST, SECOND, THIRD, LAST],
        },
    ],
)
def test_unattainable_work_target(options):
    assert solve(flexible=work(**options)) is None


def test_full_term_fine_grid_can_minimize_campus_days_and_gaps():
    job = work(
        days=list(range(7)),
        earliest=0,
        latest=1440,
        grid=15,
        min_minutes=15,
        max_minutes=480,
        max_days=5,
        target_minutes=600,
        last=date(2026, 12, 18),
    )
    model = cp_model.CpModel()
    course = section("mw", meeting(540, 600, days=[0, 2], last=job.last))
    week = add_timetable(model, TERM, [(course, model.new_constant(1))], [], job, Travel(local=15))
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.max_deterministic_time = 2
    model.minimize(week.campus_days)
    assert solver.solve(model) == cp_model.OPTIMAL
    assert solver.value(week.campus_days) == 2
    model.add(week.campus_days == 2)
    model.minimize(week.gaps)
    assert solver.solve(model) == cp_model.OPTIMAL
    result = week.read(solver)
    assert [s.days for s in result.shifts] == [[0], [2]]
    assert sum(s.end - s.start for s in result.shifts) == 600
    assert all(s.end == 525 or s.start == 615 for s in result.shifts)
    assert result.gaps == 30 * 15
