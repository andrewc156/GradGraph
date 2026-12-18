"""Re-solve named scenarios on the same posted record, policies and schedule."""

from collections import defaultdict
from datetime import timedelta
from typing import Literal

from pydantic import Field

from .outcome import PlanResult
from .records import CourseCode, Model, Term, term_number
from .scenario import PlanRequest, PlanSettings


class CourseChange(Model):
    course: CourseCode
    topic: str = ""
    before: Term | None
    after: Term | None
    prior_section: str | None
    next_section: str | None
    hours_change: int


class PlanDelta(Model):
    terms: int
    credits: int
    summer_credits: int
    peak: int
    untimed_hours: int
    campus_days: int
    campus_changes: int
    idle_minutes: int
    meeting_days: int
    changes: list[CourseChange]
    shifts_added: list[str]
    shifts_removed: list[str]
    timing_complete: bool
    finish_proven: bool
    tradeoff: str


class Variant(Model):
    label: str = Field(min_length=1, max_length=60)
    settings: PlanSettings


class ScenarioComparison(Model):
    kind: Literal["scenarios"]
    scenario: PlanRequest
    alternatives: list[Variant] = Field(min_length=1, max_length=3)


class Alternative(Model):
    variant: Variant
    result: PlanResult
    delta: PlanDelta | None


class ComparedPlans(Model):
    reference: PlanResult
    alternatives: list[Alternative]
    duplicates: list[str]


def _meetings(plan: PlanResult):
    return sum(
        len(
            {
                day.weekday()
                for section in week.sections
                for meeting in section.meetings
                for day in meeting.dates()
            }
        )
        for week in plan.weeks
    )


def _shifts(plan: PlanResult) -> set[str]:
    """Compare actual work dates even if one plan splits a recurring shift."""
    active = defaultdict(set)
    for week in plan.weeks:
        shifts = [job.meeting for job in week.fixed] + week.shifts
        for shift in shifts:
            for date in shift.dates():
                key = (week.term, date.weekday(), shift.start, shift.end, shift.campus)
                active[key].add(date)

    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    def time(t):
        return f"{t // 60:02d}:{t % 60:02d}"

    result = set()
    for (term, weekday, start, end, campus), dates in active.items():
        first, last = min(dates), max(dates)
        label = f"{term} · {days[weekday]} {time(start)}–{time(end)} · {campus} · {first}"
        if first != last:
            label += f"–{last}"
            skipped = [
                first + timedelta(days=i)
                for i in range(7, (last - first).days, 7)
                if first + timedelta(days=i) not in dates
            ]
            if skipped:
                label += " except " + ", ".join(map(str, skipped))
        result.add(label)
    return result


def _finish_delta(before, after, start, next_start):
    if before.finish and after.finish:
        return term_number(after.finish) - term_number(before.finish)
    if after.finish:
        return term_number(after.finish) - term_number(next_start or start) + 1
    if before.finish:
        return -(term_number(before.finish) - term_number(start) + 1)
    return 0


def _finish_proven(plan: PlanResult) -> bool:
    return bool(
        plan.objectives and plan.objectives[0].metric == "finish" and plan.objectives[0].proven
    )


def _index(plan: PlanResult):
    return {r.attempt.id: r for r in plan.assignments}


def plan_delta(
    before: PlanResult, after: PlanResult, start: Term, next_start: Term | None = None
) -> PlanDelta | None:
    if not before.validated or not after.validated:
        return None

    def metrics(plan):
        timed = {(s.term, s.crn) for w in plan.weeks for s in w.sections if s.timing_known}
        return {
            "untimed_hours": sum(
                p.attempt.credits for p in plan.assignments if (p.attempt.term, p.crn) not in timed
            ),
            "credits": sum(plan.loads.values()),
            "summer_credits": sum(v for t, v in plan.loads.items() if t.startswith("Summer")),
            "peak": max(plan.loads.values(), default=0),
            "campus_days": sum(w.campus_days for w in plan.weeks),
            "campus_changes": sum(w.changes for w in plan.weeks),
            "idle_minutes": sum(w.gaps for w in plan.weeks),
            "meeting_days": _meetings(plan),
        }

    baseline = metrics(before)
    diff = {k: v - baseline[k] for k, v in metrics(after).items()}
    diff["terms"] = _finish_delta(before, after, start, next_start)
    changes = []
    first, second = _index(before), _index(after)
    for key in sorted(first.keys() | second.keys()):
        b, a = first.get(key), second.get(key)
        if (
            b
            and a
            and b.attempt == a.attempt
            and b.crn == a.crn
            and b.requirements == a.requirements
        ):
            continue
        row = (a or b).attempt
        changes.append(
            CourseChange(
                course=row.course,
                topic=row.topic,
                before=b.attempt.term if b else None,
                after=a.attempt.term if a else None,
                prior_section=b.crn if b else None,
                next_section=a.crn if a else None,
                hours_change=(a.attempt.credits if a else 0) - (b.attempt.credits if b else 0),
            )
        )
    unknown_work = before.travel_review_terms or after.travel_review_terms
    fully_timed = not unknown_work and all(
        set(plan.complete_weeks) == {t for t, load in plan.loads.items() if load}
        for plan in (before, after)
    )
    days = diff["campus_days"]
    gains = []
    if diff["peak"] < 0:
        gains.append(f"{-diff['peak']} fewer credits at peak")
    if diff["summer_credits"] < 0:
        gains.append(f"{-diff['summer_credits']} fewer summer credits")
    if days < 0 and fully_timed:
        gains.append(f"{-days} fewer known campus weekdays across terms")
    if diff["campus_changes"] < 0 and fully_timed:
        gains.append(f"{-diff['campus_changes']} fewer known campus changes")
    if diff["idle_minutes"] < 0 and fully_timed:
        gains.append(f"{-diff['idle_minutes']} fewer known idle minutes")
    if diff["terms"] > 0:
        tradeoff = "Later finish. " + (
            ", ".join(gains).capitalize() + "."
            if gains
            else "This accommodates the changed inputs with no measured workload or travel saving."
        )
    elif diff["terms"] < 0:
        tradeoff = "Earlier finish under the changed inputs."
    else:
        tradeoff = "Finish unchanged."
    if unknown_work:
        tradeoff += " Confirm the work location before comparing travel."
    elif not fully_timed:
        tradeoff += " Timing comparisons omit unknown sections. These figures cannot establish travel savings."
    return PlanDelta(
        **diff,
        changes=changes,
        shifts_added=sorted(_shifts(after) - _shifts(before)),
        shifts_removed=sorted(_shifts(before) - _shifts(after)),
        timing_complete=fully_timed,
        finish_proven=_finish_proven(before) and _finish_proven(after),
        tradeoff=tradeoff,
    )


def _signature(plan: PlanResult):
    return (
        tuple(
            sorted(
                (
                    r.attempt.key,
                    r.attempt.topic.casefold(),
                    r.attempt.term,
                    r.attempt.credits,
                    r.crn or "",
                    r.attempt.grade,
                )
                for r in plan.assignments
            )
        ),
        tuple(sorted(_shifts(plan))),
    )


def compare_plans(request: ScenarioComparison) -> ComparedPlans:
    from .solve import solve_plan

    reference = solve_plan(request.scenario, repairs=False)
    results = []
    duplicates = []
    seen = {_signature(reference)} if reference.validated else set()
    if len({v.label for v in request.alternatives}) != len(request.alternatives):
        raise ValueError("Give each alternative a distinct label")
    for item in request.alternatives:
        scenario = PlanRequest(
            record=request.scenario.record,
            settings=item.settings,
            snapshot=request.scenario.snapshot,
        )
        result = solve_plan(scenario, repairs=False)
        if result.validated:
            key = _signature(result)
            if key in seen:
                duplicates.append(item.label)
                continue
            seen.add(key)
        results.append(
            Alternative(
                variant=item,
                result=result,
                delta=plan_delta(
                    reference, result, request.scenario.settings.start, item.settings.start
                ),
            )
        )
    return ComparedPlans(reference=reference, alternatives=results, duplicates=duplicates)
