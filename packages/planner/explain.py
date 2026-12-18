"""Trace registration and measure the impact of one explicit, reversible calendar change."""

import itertools
from typing import Literal, Self

import networkx as nx
from pydantic import Field, model_validator

from .alternatives import PlanDelta, plan_delta
from .catalog import catalog
from .domain import registration
from .enrollment import Evidence, enrollment_check, permitted
from .outcome import PlanResult, Status
from .planning_data import attempts_so_far, offering, projected_record
from .records import CourseCode, Model, Term, term_number
from .scenario import PlanRequest, PlanSettings, credit_limit
from .schedule import Availability, CourseTerm
from .solve import solve_plan
from .week_check import check_meetings


class ExplainRequest(Model):
    scenario: PlanRequest
    course: CourseCode
    action: Literal["why", "why_not", "delay", "forbid", "move"] = "why"
    term: Term | None = None

    @model_validator(mode="after")
    def scope(self) -> Self:
        if self.action in {"move", "why_not"} and not self.term:
            raise ValueError("Choose the term to test")
        if self.term and self.term not in self.scenario.settings.calendar:
            raise ValueError("Choose a term in the horizon")
        return self


class Link(Model):
    source: CourseCode
    target: CourseCode
    rule_id: str
    timing: str
    before: Term
    after: Term


class Explanation(Model):
    course: CourseCode
    action: str
    baseline_status: Status
    baseline_finish: Term | None
    proposed: Term | None
    term: Term | None = None
    enrollment: Evidence | None = None
    offering: Availability | None = None
    issues: list[str] = Field(default_factory=list)
    summary: str
    change: str | None = None
    settings: PlanSettings | None = None
    result: PlanResult | None = None
    delta: PlanDelta | None = None
    bottleneck: bool | None = None
    chain: list[Link] = Field(default_factory=list)


def _chain(request: PlanRequest, base: PlanResult, result: PlanResult, root: str) -> list[Link]:
    degree = catalog(request.record.year)
    before = {p.attempt.course: p.attempt.term for p in base.assignments}
    after = {p.attempt.course: p.attempt.term for p in result.assignments}
    delayed = {
        code
        for code in before.keys() & after.keys()
        if term_number(after[code]) > term_number(before[code])
    }
    if root not in delayed:
        return []
    graph = nx.DiGraph()
    graph.add_node(root)
    for item in result.assignments:
        code = item.attempt.course
        if code not in delayed or not (entry := registration(code, degree)):
            continue
        for prereq in item.enrollment.used:
            if prereq not in delayed:
                continue
            timings = {leaf.operator for leaf in entry.rule.leaves() if leaf.course == prereq}
            if len(timings) != 1:
                continue
            when = timings.pop()
            if when == "prior" and term_number(after[code]) <= term_number(after[prereq]):
                continue
            if when != "prior" and after[code] != after[prereq]:
                continue
            graph.add_edge(
                prereq,
                code,
                link=Link(
                    source=prereq,
                    target=code,
                    rule_id=item.enrollment.rule_id,
                    timing=when,
                    before=before[code],
                    after=after[code],
                ),
            )
    paths = nx.single_source_shortest_path(graph, root)
    finishes = [path for key, path in paths.items() if after[key] == result.finish]
    path = max(finishes, key=len, default=[])
    return [graph.edges[a, b]["link"] for a, b in itertools.pairwise(path)]


def _section_issues(request, base, report, entry, current):
    """Identify direct obstacles. A conflict with a movable course is conditional."""
    prefs = request.settings
    term, course = report.term, report.course
    strict = term in prefs.strict_terms
    lock = prefs.section_locks.get(course) if prefs.pins.get(course) == term else None
    sections = [
        s
        for s in (request.snapshot.sections if request.snapshot else [])
        if s.course == course
        and s.term == term
        and (s.crn == lock if lock else s.status != "canceled")
    ]
    if not sections:
        if lock:
            return [f"Locked section {lock} is missing from this schedule."]
        return ["This term requires an open section with verified timing."] if strict else []

    fixed = [job.meeting for job in prefs.fixed if job.term == term]
    movable = []
    for week in base.weeks:
        if week.term == term:
            movable.extend(week.shifts)
            movable.extend(m for s in week.sections if s.course != course for m in s.meetings)

    def time(minutes):
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    def reason(s):
        if s.status in {"full", "closed", "canceled"}:
            return f"is {s.status}"
        if s.status == "waitlisted" and not prefs.waitlist:
            return "is waitlisted and the plan excludes waitlists"
        if strict and (s.status != "open" or not s.timing_known):
            return "needs a confirmed open seat and verified timing"
        if (s.permission or s.status == "permission") and not permitted(
            request.record.approvals, "permission", course, term, s.topic, entry.id if entry else ""
        ):
            return "needs section permission"
        if current and current.topic.casefold() != s.topic.casefold():
            return "has a different topic from the planned attempt"
        if s.credits and entry and s.credits not in [entry.credits, *entry.variable]:
            return "has an unsupported credit value"
        if prefs.hard_start and s.meetings:
            first = min(m.start for m in s.meetings)
            if first < prefs.earliest_start:
                return f"starts at {time(first)}, before the {time(prefs.earliest_start)} limit"
        problems = check_meetings([*s.meetings, *fixed], prefs.travel)
        if problems:
            if check_meetings(s.meetings, prefs.travel):
                return "has an internal meeting or travel conflict"
            return (
                "overlaps a fixed commitment"
                if "Overlapping commitments" in problems
                else "leaves too little travel time around a fixed commitment"
            )
        if movable and check_meetings([*s.meetings, *fixed, *movable], prefs.travel):
            return "conflicts with the displayed schedule. Other classes or shifts may need to move"
        return None

    issues = []
    for section in sections:
        obstacle = reason(section)
        if not obstacle:
            return []
        if len(issues) < 6:
            issues.append(f"Section {section.crn} {obstacle}.")
    if len(sections) > len(issues):
        issues.append(f"{len(sections) - len(issues)} other listed sections also have conflicts.")
    if not report.offering.complete and not lock:
        issues.append("This is a partial listing. Other sections may be available.")
    return issues


def _assessment(
    request: PlanRequest, base: PlanResult, course: str, term: str, report: Explanation
):
    prefs = request.settings
    future = [x.attempt for x in base.assignments]
    projected = projected_record(request, future)
    entry = registration(course, catalog(request.record.year))
    current = next((x for x in reversed(future) if x.course == course), None)
    topic = current.topic if current else ""
    rows = [r for r in projected.attempts if not current or r.id != current.id]
    proof = enrollment_check(course, term, rows, request.record.approvals, entry, topic)
    report.enrollment = proof
    report.term = term
    found = offering(request, course, term)
    report.offering = found
    issues = report.issues
    issues.extend(proof.unmet)
    if not base.validated:
        issues.append(
            "No full plan is available. The prerequisite check uses only work before the horizon."
        )
    if prefs.pins.get(course, term) != term:
        issues.append("Pinned to " + prefs.pins[course] + ".")
    if course in prefs.excluded or any(
        t.course == course and t.term == term for t in prefs.forbidden
    ):
        issues.append("Excluded by the course or term settings.")
    if prefs.deadline and term_number(term) > term_number(prefs.deadline):
        issues.append("The selected deadline is earlier.")
    if not credit_limit(request, term):
        issues.append("This term has no available credit capacity.")
    elif entry:
        load = sum(x.credits for x in future if x.term == term and x != current)
        if load + min([entry.credits, *entry.variable]) > credit_limit(request, term):
            issues.append(
                "The displayed term would exceed its credit limit. Other courses may need to move."
            )
    earlier = [r for r in rows if term_number(r.term) < term_number(term)]
    if (
        attempts_so_far(earlier, course) >= 2
        and not (current and (current.repeatable or current.status == "in_progress"))
        and not permitted(request.record.approvals, "repeat", course, term, topic)
    ):
        issues.append("Document permission for a third KSU attempt.")
    if found.state == "not_expected" or (found.state == "unknown" and not prefs.allow_unknown):
        issues.append(found.detail)
    issues.extend(_section_issues(request, base, report, entry, current))
    for ex in request.record.approvals:
        if (
            ex.kind == "prerequisite"
            and not ex.active(term)
            and entry
            and any(l.course in ex.substitutes_for for l in entry.rule.leaves())
        ):
            issues.append(
                f"Will KSU accept {', '.join(ex.courses)} for {', '.join(ex.substitutes_for)} to enter {course} in {term}? Obtain written confirmation."
            )


def _change(req: ExplainRequest, term: str):
    prefs = req.scenario.settings
    code = req.course
    commitments = {
        a.term for a in req.scenario.record.attempts if a.course == code and a.status != "completed"
    }
    if code in prefs.pins or term in commitments:
        raise ValueError(
            "This course is already pinned or recorded. Release its commitment before testing a different placement."
        )
    patch = {}
    if req.action == "move":
        patch["pins"] = prefs.pins | {code: req.term}
        label = f"Pin {code} to {req.term}"
    else:
        excluded = [term]
        label = f"Forbid {code} in {term}"
        if req.action == "delay":
            excluded = [
                t for t in prefs.calendar[: prefs.calendar.index(term) + 1] if t not in commitments
            ]
            patch["requested"] = list(dict.fromkeys([*prefs.requested, code]))
            label = f"Keep {code} and require a term after {term}"
        patch["forbidden"] = [
            *prefs.forbidden,
            *(
                CourseTerm(course=code, term=t)
                for t in excluded
                if not any(p.course == code and p.term == t for p in prefs.forbidden)
            ),
        ]
    settings = PlanSettings.model_validate(prefs.model_dump() | patch)
    return settings, label


def explain(req: ExplainRequest) -> Explanation:
    scenario = req.scenario
    base = solve_plan(scenario, repairs=False)
    item = next((x for x in reversed(base.assignments) if x.attempt.course == req.course), None)
    original = item.attempt.term if item else None
    report = Explanation(
        course=req.course,
        action=req.action,
        baseline_status=base.status,
        baseline_finish=base.finish,
        proposed=original,
        summary=base.label,
    )
    if req.action == "why_not":
        _assessment(scenario, base, req.course, req.term, report)
        report.summary = (
            "Review the first unmet conditions."
            if report.issues
            else "No direct registration blocker found. Re-solve with a pin to check the complete schedule."
        )
        return report
    if not item:
        report.summary = "This course has no placement in the baseline. Choose a term to inspect its eligibility."
        report.issues = base.conflicts
        return report
    report.term = original
    report.enrollment = item.enrollment
    report.offering = item.offering
    report.summary = f"{req.course} in {original}. {item.reason}. {item.offering.detail}"
    if req.action == "why":
        return report
    try:
        settings, report.change = _change(req, original)
    except ValueError as error:
        report.issues.append(str(error))
        report.summary = "A single placement change could not be tested."
        return report
    report.settings = settings
    variant = PlanRequest(record=scenario.record, settings=settings, snapshot=scenario.snapshot)
    result = solve_plan(variant, repairs=False)
    report.result = result
    delta = plan_delta(base, result, settings.start)
    if not delta:
        report.summary = result.label + ". No finish difference has been established."
        report.issues = result.conflicts + result.limits
        return report
    report.delta = delta
    if not delta.finish_proven:
        report.summary = f"Observed finish change of {delta.terms:+d} calendar terms. Earliest finish was not proved for both plans."
        return report
    if req.action in {"delay", "forbid"} or term_number(req.term) > term_number(original):
        report.bottleneck = delta.terms > 0
    if not delta.terms:
        report.summary = (
            f"Finish unchanged at {base.finish}. The tested change costs 0 calendar terms."
        )
    else:
        units = "term" if abs(delta.terms) == 1 else "terms"
        report.summary = f"{base.finish} → {result.finish} ({delta.terms:+d} calendar {units})."
        if report.bottleneck:
            report.chain = _chain(scenario, base, result, req.course)
    return report
