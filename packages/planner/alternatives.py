"""Re-solve named scenarios on the same posted record, policies and schedule."""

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
        len({d for section in week.sections for m in section.meetings for d in m.days})
        for week in plan.weeks
    )


def _shifts(plan: PlanResult):
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    def time(t):
        return f"{t // 60:02d}:{t % 60:02d}"

    return {
        f"{w.term} · {days[d]} {time(s.start)}–{time(s.end)} · {s.campus} · {s.first}–{s.last}"
        + (" except " + ", ".join(map(str, sorted(s.exceptions))) if s.exceptions else "")
        for w in plan.weeks
        for s in w.shifts
        for d in s.days
    }


def _finish_proven(plan: PlanResult) -> bool:
    return bool(
        plan.objectives and plan.objectives[0].metric == "finish" and plan.objectives[0].proven
    )


def _index(plan: PlanResult):
    return {r.attempt.key: r for r in plan.assignments}


def plan_delta(
    before: PlanResult, after: PlanResult, start: Term, next_start: Term | None = None
) -> PlanDelta | None:
    if not before.validated or not after.validated:
        return None

    def metrics(plan, origin):
        return {
            "terms": term_number(plan.finish) if plan.finish else term_number(origin) - 1,
            "credits": sum(plan.loads.values()),
            "summer_credits": sum(v for t, v in plan.loads.items() if t.startswith("Summer")),
            "peak": max(plan.loads.values(), default=0),
            "campus_days": sum(w.campus_days for w in plan.weeks),
            "campus_changes": sum(w.changes for w in plan.weeks),
            "idle_minutes": sum(w.gaps for w in plan.weeks),
            "meeting_days": _meetings(plan),
        }

    baseline = metrics(before, start)
    diff = {k: v - baseline[k] for k, v in metrics(after, next_start or start).items()}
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
    fully_timed = all(
        set(plan.complete_weeks) == {t for t, load in plan.loads.items() if load}
        for plan in (before, after)
    )
    days = diff["campus_days"]
    gains = []
    if diff["peak"] < 0:
        gains.append(f"{-diff['peak']} fewer credits at peak")
    if diff["summer_credits"] < 0:
        gains.append(f"{-diff['summer_credits']} fewer summer credits")
    if days < 0:
        gains.append(f"{-days} fewer known campus weekdays across terms")
    if diff["campus_changes"] < 0:
        gains.append(f"{-diff['campus_changes']} fewer known campus changes")
    if diff["idle_minutes"] < 0:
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
    if not fully_timed:
        tradeoff += " Timing comparisons omit unknown sections."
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
                (r.attempt.key, r.attempt.term, r.attempt.credits, r.crn or "", r.attempt.grade)
                for r in plan.assignments
            )
        ),
        tuple(sorted(_shifts(plan))),
        tuple(
            sorted((w.term, job.meeting.model_dump_json()) for w in plan.weeks for job in w.fixed)
        ),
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
