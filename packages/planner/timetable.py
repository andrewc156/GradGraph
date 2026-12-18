"""CP-SAT constraints for real calendar dates shared by classes and work."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date
from itertools import chain, groupby

from ortools.sat.python import cp_model

from .schedule import Campus, FixedWork, FlexibleWork, Meeting, Section, Travel, Week

_OTHER_CAMPUS = {"Marietta": "Kennesaw", "Kennesaw": "Marietta"}
type _Expr = int | cp_model.LinearExpr


@dataclass(frozen=True, eq=False)
class _Block:
    term: str
    campus: Campus
    start: _Expr
    end: _Expr
    present: cp_model.IntVar


@dataclass
class TermSchedule:
    term: str
    sections: list[tuple[Section, cp_model.IntVar]]
    fixed: list[FixedWork]
    flexible: FlexibleWork | None


@dataclass
class WeekVars(TermSchedule):
    shifts: dict[int, _Block]
    campus_days: _Expr
    changes: _Expr
    gaps: _Expr
    travel_shortfall: _Expr

    def read(self, solver: cp_model.CpSolver) -> Week:
        shifts = []
        if self.flexible:
            for day, shift in self.shifts.items():
                if solver.boolean_value(shift.present):
                    shifts.append(
                        Meeting(
                            days=[day],
                            first=self.flexible.first,
                            last=self.flexible.last,
                            exceptions=self.flexible.exceptions,
                            campus=shift.campus,
                            start=solver.value(shift.start),
                            end=solver.value(shift.end),
                        )
                    )
        return Week(
            term=self.term,
            sections=[s for s, selected in self.sections if solver.boolean_value(selected)],
            fixed=self.fixed,
            shifts=shifts,
            campus_days=solver.value(self.campus_days),
            changes=solver.value(self.changes),
            gaps=solver.value(self.gaps),
            travel_shortfall=solver.value(self.travel_shortfall),
        )


def _shifts(model: cp_model.CpModel, work: FlexibleWork, dates: set[date]) -> dict[int, _Block]:
    slots = (work.latest - work.earliest) // work.grid
    shifts = {}
    lengths = []
    for day in sorted({d.weekday() for d in dates}):
        present = model.new_bool_var("work")
        offset = model.new_int_var(0, slots, "offset")
        length = model.new_int_var(0, slots, "duration")
        model.add(offset + length <= slots * present)
        model.add(length * work.grid >= work.min_minutes * present)
        model.add(length * work.grid <= work.max_minutes)
        start = work.earliest + offset * work.grid
        shifts[day] = _Block(work.term, work.campus, start, start + length * work.grid, present)
        lengths.append(length)
    model.add(sum(lengths) * work.grid == work.target_minutes)
    model.add(sum(s.present for s in shifts.values()) <= work.max_days)
    return shifts


def _ordered(model: cp_model.CpModel, blocks: tuple[_Block, ...], shifts: tuple[_Block, ...]):
    """Each active shift occupies exactly one position among the fixed starts."""
    if not shifts or (not blocks and len(shifts) == 1):
        yield from blocks
        yield from shifts
        return

    positions = defaultdict(list)
    lower = 0
    groups = groupby(blocks, key=lambda b: b.start)
    for start, group in chain(groups, [(1440, ())]):
        if lower < start:
            # At a term boundary several flexible jobs can share the same date.
            # Fill consecutive slots in time order, permitting either job first.
            previous = 1
            for _ in shifts:
                filled = []
                for shift in shifts:
                    placed = model.new_bool_var("shift_before")
                    model.add_linear_constraint(shift.start, lower, start - 1).only_enforce_if(
                        placed
                    )
                    positions[shift].append(placed)
                    filled.append(placed)
                    yield replace(shift, present=placed)
                if len(shifts) > 1:
                    model.add(sum(filled) <= previous)
                    previous = sum(filled)
        yield from group
        lower = start
    for shift in shifts:
        model.add(sum(positions[shift]) == shift.present)


def _select(model: cp_model.CpModel, flag: cp_model.IntVar, yes: _Expr, no: _Expr):
    result = model.new_int_var(0, 1440, "minutes")
    model.add(result == yes).only_enforce_if(flag)
    model.add(result == no).only_enforce_if(~flag)
    return result


def _day(
    model: cp_model.CpModel, blocks: tuple[_Block, ...], shifts: tuple[_Block, ...], travel: Travel
) -> dict[str, tuple[_Expr, _Expr, _Expr]]:
    end = longest = 0
    seen = model.new_constant(0)
    last = dict.fromkeys(_OTHER_CAMPUS, 0)
    # Attribute each gap and trip once, to the term of the arriving block.
    terms = defaultdict(lambda: ([], [], []))
    for block in _ordered(model, blocks, shifts):
        changes, gaps, shortfalls = terms[block.term]
        present = block.present
        gap = model.new_int_var(0, 1440, "gap")
        model.add(gap == block.start - end).only_enforce_if([seen, present])
        model.add(gap == 0).only_enforce_if(~seen)
        model.add(gap == 0).only_enforce_if(~present)
        gaps.append(gap)
        end = _select(model, present, block.end, end)
        any_seen = model.new_bool_var("seen")
        model.add_max_equality(any_seen, [seen, present])
        seen = any_seen

        # Only uninterrupted gaps since the last physical visit can cover a trip.
        available = model.new_int_var(0, 1440, "available")
        model.add_max_equality(available, [longest, gap])
        if block.campus not in _OTHER_CAMPUS:
            longest = available
            continue

        here = block.campus
        other = _OTHER_CAMPUS[here]
        change = model.new_bool_var("change")
        model.add_min_equality(change, [last[other], present])
        changes.append(change)
        required = travel.local * last[here] + travel.between * last[other]
        if travel.hard:
            model.add(available >= required).only_enforce_if(present)
        else:
            missing = model.new_int_var(0, max(travel.local, travel.between), "shortfall")
            model.add_max_equality(missing, [0, required - available])
            shortfalls.append(_select(model, present, missing, 0))

        visited = model.new_bool_var("last_campus")
        model.add_max_equality(visited, [last[here], present])
        last[here] = visited
        stayed = model.new_bool_var("stayed")
        model.add(stayed == last[other] - change)
        last[other] = stayed
        longest = _select(model, present, 0, available)
    return {
        term: (sum(changes), sum(gaps), sum(shortfalls))
        for term, (changes, gaps, shortfalls) in terms.items()
    }


def add_timetables(
    model: cp_model.CpModel, schedules: list[TermSchedule], travel: Travel
) -> list[WeekVars]:
    calendar = defaultdict(list)
    workdays = defaultdict(list)
    weeks = {}
    for schedule in schedules:
        term = schedule.term
        visits = defaultdict(set)
        meetings = [
            (m, selected) for section, selected in schedule.sections for m in section.meetings
        ]
        meetings.extend((work.meeting, model.new_constant(1)) for work in schedule.fixed)
        for meeting, present in meetings:
            block = _Block(term, meeting.campus, meeting.start, meeting.end, present)
            for day in meeting.dates():
                calendar[day].append(block)
                if block.campus in _OTHER_CAMPUS:
                    visits[day.weekday()].add(present)

        job = schedule.flexible
        dates = job.dates() if job else set()
        shifts = _shifts(model, job, dates) if job else {}
        for day in dates:
            workdays[day].append(shifts[day.weekday()])
        for weekday, shift in shifts.items():
            if shift.campus in _OTHER_CAMPUS:
                visits[weekday].add(shift.present)
        campus_days = []
        for _, choices in sorted(visits.items()):
            visit = model.new_bool_var("campus_day")
            model.add_max_equality(visit, sorted(choices, key=lambda var: var.index))
            campus_days.append(visit)
        weeks[term] = WeekVars(
            term, schedule.sections, schedule.fixed, job, shifts, sum(campus_days), 0, 0, 0
        )

    # Identical dates share constraints, but each contributes to the totals.
    patterns = Counter(
        (tuple(sorted(calendar[d], key=lambda b: b.start)), tuple(workdays[d]))
        for d in sorted(calendar.keys() | workdays.keys())
    )
    for (blocks, jobs), count in patterns.items():
        for term, (changes, gaps, shortfall) in _day(model, blocks, jobs, travel).items():
            week = weeks[term]
            week.changes += count * changes
            week.gaps += count * gaps
            week.travel_shortfall += count * shortfall
    return list(weeks.values())


def add_timetable(
    model: cp_model.CpModel,
    term: str,
    sections: list[tuple[Section, cp_model.IntVar]],
    fixed: list[FixedWork],
    flexible: FlexibleWork | None,
    travel: Travel,
) -> WeekVars:
    schedule = TermSchedule(term, sections, fixed, flexible)
    return add_timetables(model, [schedule], travel)[0]
