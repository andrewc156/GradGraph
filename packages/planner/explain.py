"""Trace registration and measure the impact of one explicit, reversible calendar change."""

import itertools
from typing import Literal, Self

import networkx as nx
from pydantic import Field, model_validator

from .alternatives import PlanDelta, plan_delta
from .catalog import CURRENT, catalog, excluded_credit, policy_sources
from .directory import confirmed_topic_hours, topic_listing
from .domain import registration
from .enrollment import PAIRS, Evidence, enrollment_check, meets_grade, permitted, section_obstacle
from .external import commitment_issues, transfer_evidence, transfer_offering
from .outcome import PlanResult, Status
from .planning_data import (
    attempts_so_far,
    credit_blocker,
    earned_rows,
    history,
    offering,
    pending_grades,
    projected_record,
)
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
    """Draw only timing dependencies that can invalidate the target's old term."""
    degree = catalog(request.record.year)
    before = {p.attempt.id: p.attempt for p in base.assignments}
    after = {p.attempt.id: p.attempt for p in result.assignments}
    delayed = {
        key
        for key in before.keys() & after.keys()
        if term_number(after[key].term) > term_number(before[key].term)
    }
    start = next(r.id for r in reversed(before.values()) if r.course == root)
    if start not in delayed:
        return []
    original = projected_record(request, list(before.values())).attempts
    changed = projected_record(request, list(after.values())).attempts
    graph = nx.DiGraph()
    graph.add_node(start)

    def eligible(row, rows, move=None):
        history = [
            a.model_copy(update={"term": move.term}) if move and a.id == move.id else a
            for a in rows
            if a.id != row.id
        ]
        return enrollment_check(
            row.course,
            before[row.id].term,
            history,
            request.record.approvals,
            registration(row.course, degree),
            row.topic,
            standing=request.settings.standing.get(before[row.id].term),
            online_learner=request.settings.online_learner,
        ).qualified

    for item in result.assignments:
        row = item.attempt
        if row.id not in delayed or eligible(row, changed):
            continue
        old_term = before[row.id].term
        for match in item.enrollment.matches:
            key = match.attempt_id
            if key not in delayed:
                continue
            if term_number(match.term) < term_number(old_term) or (
                match.timing != "prior" and match.term == old_term
            ):
                continue
            # Several mandatory inputs can move together. Test one move in
            # either direction so one still-blocked input cannot mask another.
            if eligible(row, original, after[key]) and not eligible(row, changed, before[key]):
                continue
            graph.add_edge(
                key,
                row.id,
                link=Link(
                    source=match.course,
                    target=row.course,
                    rule_id=item.enrollment.rule_id,
                    timing=match.timing,
                    before=old_term,
                    after=row.term,
                ),
            )
    paths = nx.single_source_shortest_path(graph, start)
    finishes = [path for key, path in paths.items() if after[key].term == result.finish]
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

    rows = projected_record(request, [p.attempt for p in base.assignments]).attempts
    fixed = [job.meeting for job in prefs.fixed]
    movable = []
    for week in base.weeks:
        movable.extend(week.shifts)
        movable.extend(
            m
            for s in week.sections
            if not current or (s.course, s.term) != (course, current.term)
            for m in s.meetings
        )

    def time(minutes):
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    def obstacle(section, rule):
        return section_obstacle(
            section,
            request.record.approvals,
            rule.id if rule else "",
            strict=strict,
            waitlist=prefs.waitlist,
            online_learner=prefs.online_learner,
            allow_unknown=prefs.allow_unknown,
        )

    def link_issue(s, other, allowed):
        lock = prefs.section_locks.get(other) if prefs.pins.get(other) == term else None
        if lock and lock not in allowed:
            return f"does not accept the locked {other} section {lock}"
        crns = {lock} if lock else set(allowed)
        candidates = [
            c
            for c in request.snapshot.sections
            if c.term == term and c.course == other and c.crn in crns
        ]
        rule = registration(other, catalog(request.record.year))
        blocked = []
        for candidate in candidates:
            why = obstacle(candidate, rule)
            if (
                not why
                and PAIRS.get(other) == course
                and {s.status, candidate.status} == {"open", "waitlisted"}
            ):
                why = "would mix an open seat with a waitlist"
            if not why:
                return None
            blocked.append(f"{candidate.crn} {why}")
        if len(candidates) != len(crns) and not request.snapshot.complete_for(other, term):
            return f"needs a linked {other} section missing from this partial listing"
        if not blocked:
            return f"has no linked {other} in this schedule"
        sample = ", ".join(blocked[:3])
        extra = f" and {len(blocked) - 3} more" if len(blocked) > 3 else ""
        return f"needs a linked {other} section ({sample}{extra})"

    def reason(s):
        if why := obstacle(s, entry):
            return why
        if current and current.topic.casefold() != s.topic.casefold():
            return "has a different topic from the planned attempt"
        if s.credits and current and s.credits != current.credits:
            return "has a different number of hours from the planned attempt"
        if (
            s.credits
            and entry
            and s.credits not in [entry.credits, *entry.variable]
            and not (current and current.term == term and confirmed_topic_hours(current))
        ):
            listing = topic_listing(course, term)
            if listing and s.credits in listing.hours:
                return "needs the topic and KSU confirmation of this term's hours in Record"
            return "has an unsupported credit value"
        for other, allowed in s.links.items():
            if permitted(
                request.record.approvals,
                "pairing",
                course,
                term,
                s.topic,
                entry.id if entry else "",
            ) or any(
                r.course == other
                and term_number(r.term) < term_number(term)
                and meets_grade(r, "C")
                for r in rows
            ):
                continue
            if why := link_issue(s, other, allowed):
                return why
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
        why = reason(section)
        if not why:
            return []
        if len(issues) < 6:
            issues.append(f"Section {section.crn} {why}.")
    if len(sections) > len(issues):
        issues.append(f"{len(sections) - len(issues)} other listed sections also have conflicts.")
    if not report.offering.complete and not lock:
        issues.append("This is a partial listing. Other sections may be available.")
    return issues


def _retake_issues(request, rows, current, proof: Evidence) -> list[str]:
    """Check credit restrictions without reclassifying them as prerequisite failures."""
    record = request.record
    course = proof.course
    known = {a.id for a in record.attempts}
    if current and current.id in known:
        return []
    issues = []
    if issue := pending_grades(history(request)).get(course):
        issues.append(issue)
        proof.supplemental.extend(
            s.citation() for s in policy_sources() if s.source_id == f"grading.{CURRENT}"
        )
    if any(r.course == course and r.repeat_credit for r in record.attempts):
        issues.append(
            f"Enter the new {course} topic and evidence in Record before planning another enrollment."
        )
    degree = catalog(record.year)
    retained = earned_rows([r for r in rows if r.id in known], record.approvals)
    held = excluded_credit(degree, course, {r.course for r in retained})
    other = excluded_credit(degree, course, {r.course for r in rows if r.id not in known})
    if held:
        issues.append(credit_blocker(course, held))
    elif other:
        issues.append(
            f"{course} conflicts with planned credit for {', '.join(other)}. "
            "The other course would have to leave the plan."
        )
    if held or other:
        proof.supplemental.extend(
            s.citation() for s in policy_sources() if any(course in pair for pair in s.exclusions)
        )
    return issues


def _assessment(
    request: PlanRequest, base: PlanResult, course: str, term: str, report: Explanation
):
    prefs = request.settings
    outside = next(
        (
            a
            for a in request.record.attempts
            if a.course == course and a.term == term and not a.resident and a.status != "completed"
        ),
        None,
    )
    if outside:
        report.proposed = term
        report.term = term
        report.issues = commitment_issues([outside], prefs)
        if outside.origin == "transfer":
            report.enrollment = transfer_evidence(outside)
            report.offering = transfer_offering()
            report.issues.append(report.offering.detail)
        return
    future = [x.attempt for x in base.assignments]
    projected = projected_record(request, future)
    entry = registration(course, catalog(request.record.year))
    copies = [x for x in future if x.course == course]
    current = next((x for x in copies if x.term == term), copies[-1] if copies else None)
    if current:
        report.proposed = current.term
    topic = current.topic if current else ""
    rows = [r for r in projected.attempts if not current or r.id != current.id]
    proof = enrollment_check(
        course,
        term,
        rows,
        request.record.approvals,
        entry,
        topic,
        standing=prefs.standing.get(term),
        online_learner=prefs.online_learner,
    )
    report.enrollment = proof
    report.term = term
    found = offering(request, course, term)
    report.offering = found
    issues = report.issues
    issues.extend(proof.unmet)
    issues.extend(_retake_issues(request, rows, current, proof))
    if not base.validated:
        issues.append(
            "No full plan is available. The prerequisite check uses only work before the horizon."
        )
    committed = {
        a.term
        for a in request.record.attempts
        if a.course == course and a.status != "completed" and (not current or a.id != current.id)
    }
    fixed = current and any(a.id == current.id for a in request.record.attempts)
    others = {x.term for x in copies if x != current}
    pinned = prefs.pins.get(course)
    if pinned and pinned != term and pinned not in committed | others:
        issues.append("Pinned to " + pinned + ".")
    if fixed and current.term != term:
        issues.append(
            f"The record fixes this attempt in {current.term}. Check that commitment before moving it."
        )
    if entry and entry.coverage != "current":
        context = f"Confirm current registration requirements for {course} with KSU."
        if proof.source:
            context += f" The available description is from {proof.source.edition}."
        issues.append(context)
        if entry.coverage == "unconfirmed" and not fixed and found.state == "unknown":
            issues.append(
                f"No offering evidence for {course} in {term}. Import a section or explicitly assume this term for comparison."
            )
    if current and not fixed and any(term_number(t) >= term_number(term) for t in committed):
        issues.append("A retake must follow the existing commitment.")
    if course in prefs.requested_after and not any(
        prefs.satisfies_request(course, t) for t in others | {term}
    ):
        issues.append("Requested after " + prefs.requested_after[course] + ".")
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
        hours = current.credits if current else min([entry.credits, *entry.variable])
        if load + hours > credit_limit(request, term):
            issues.append(
                "The displayed term would exceed its credit limit. Other courses may need to move."
            )
    earlier = [r for r in rows if term_number(r.term) < term_number(term)]
    if (
        attempts_so_far(earlier, course) >= 2
        and not (current and (current.repeat_credit or current.status == "in_progress"))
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
            and (not ex.rule or ex.rule in (entry.id, course))
            and any(l.course in ex.substitutes_for for l in entry.enrollment_rule.leaves())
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
    if term in commitments or prefs.pins.get(code) == term:
        raise ValueError(
            "This course is already pinned or recorded. Release its commitment before testing a different placement."
        )
    patch = {}
    if req.action == "move":
        if code in prefs.pins or any(term_number(t) >= term_number(req.term) for t in commitments):
            raise ValueError(
                "Keep a retake after its original commitment and release any separate course pin first."
            )
        patch["pins"] = prefs.pins | {code: req.term}
        label = f"Pin {code} to {req.term}"
    elif req.action == "delay":
        patch["requested"] = list(dict.fromkeys([*prefs.requested, code]))
        patch["requested_after"] = prefs.requested_after | {code: term}
        label = f"Keep {code} and require a term after {term}"
    else:
        label = f"Forbid {code} in {term}"
        patch["forbidden"] = [*prefs.forbidden, CourseTerm(course=code, term=term)]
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
