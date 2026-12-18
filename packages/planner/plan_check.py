"""Independently replay a serialized plan. This module never builds a CP model."""

import json
from collections import Counter, defaultdict

from pydantic import ValidationError

from .audit_check import check_audit
from .catalog import catalog, credit_conflicts
from .credits import unsupported_hours
from .directory import confirmed_topic_hours, directed_study
from .domain import domain, registration
from .enrollment import (
    FIRST_TERM,
    PAST_REGISTRATION,
    enrollment_check,
    meets_grade,
    permitted,
    section_approval,
)
from .external import commitment_issues, transfer_entry, transfer_evidence, transfer_offering
from .gpa import PENDING
from .k_credit import k_credit_questions
from .outcome import PlanResult
from .plan_notes import course_warnings, enrollment_reasons, plan_summary
from .planning_data import (
    attempts_so_far,
    earned_rows,
    history,
    new_grade,
    offering,
    prior_cutoff,
    projected_attempt,
    projected_checks,
    projected_record,
    simultaneous_issues,
    versions,
)
from .records import POINTS, duplicate_codes, term_number
from .scenario import PlanRequest, credit_limit
from .week_check import check_weeks, meeting_dates

PLAN_TEXT = "Result label, assumptions or placement explanations differ from the evidence"


def _metrics(req: PlanRequest, plan: PlanResult, unlisted: int):
    prefs = req.settings
    soft = sum(w.travel_shortfall for w in plan.weeks)
    for w in plan.weeks:
        if prefs.avoid_summer and w.term.startswith("Summer") and plan.loads[w.term]:
            soft += 1
        for section in w.sections:
            if prefs.preferred_delivery and prefs.preferred_delivery != section.delivery:
                soft += 1
            for interval in section.meetings:
                if prefs.earliest_start > interval.start:
                    soft += 1
                if (
                    prefs.preferred_campus
                    and interval.campus in {"Kennesaw", "Marietta"}
                    and interval.campus != prefs.preferred_campus
                ):
                    soft += 1
                if prefs.avoid_days:
                    soft += len(
                        {d.weekday() for d in meeting_dates(interval)} & set(prefs.avoid_days)
                    )
    earned = {a.key for a in earned_rows(history(req), req.record.approvals)}
    fixed = {a.id for a in req.record.attempts}
    if prefs.prefer_program:
        new = {item.attempt.id for item in plan.assignments} - fixed
        for note in plan.audit.guidance:
            soft += int(
                any(
                    new.intersection(part.input_ids)
                    for p in plan.audit.progress
                    if note.rule_id in {p.rule.id, p.rule.donor}
                    for part in p.evidence
                )
            )
    conditional = {
        (s.course, s.term, s.crn)
        for week in plan.weeks
        for s in week.sections
        if s.status != "open" or not s.timing_known
    }
    measured = {
        "finish": (plan.finish_index if plan.finish_index is not None else -1) + 1,
        "enrolled_hours": sum(plan.loads.values()),
        "unlisted_sections": unlisted,
        "preference_cost": soft,
        "peak": max(plan.loads.values()),
        "idle_minutes": sum(w.gaps for w in plan.weeks),
        "campus_days": sum(w.campus_days for w in plan.weeks),
        "campus_changes": sum(w.changes for w in plan.weeks),
        "uncertain_courses": sum(
            item.offering.state in {"unknown", "assumed"}
            or item.enrollment.coverage != "current"
            or item.enrollment.advising_caution
            or (item.attempt.course, item.attempt.term, item.crn) in conditional
            for item in plan.assignments
        ),
        "repeated_hours": sum(
            a.attempt.credits
            for a in plan.assignments
            if a.attempt.id not in fixed and a.attempt.key in earned
        ),
    }
    if prefs.objective == "trips":
        known = {
            (s.term, s.course, s.crn)
            for week in plan.weeks
            for s in week.sections
            if s.timing_known
        }
        measured["untimed_hours"] = sum(
            p.attempt.credits
            for p in plan.assignments
            if (p.attempt.term, p.attempt.course, p.crn) not in known
        )
    return measured


def _degree_support(req, projected, progress) -> set[str]:
    """A slot already covered by equally good credit cannot justify an extra repeat."""
    prior = {r.key: r for r in earned_rows(history(req), req.record.approvals)}
    rows = {r.id: r for r in projected.attempts}
    sources = set()
    instruction = Counter()
    for item in progress:
        for unit in item.evidence:
            row = rows[unit.attempt_id]
            old = prior.get(row.key)
            if item.rule.group in {"major", "electives"} and row.instruction and row.level >= 3000:
                instruction[row.id] += unit.hours
            if (
                unit.substitution
                or not old
                or old.id == row.id
                or old.credits != row.credits
                or old.topic != row.topic
                or old.grade_strength < POINTS[item.rule.grade]
            ):
                sources.update(unit.input_ids)
    total = instruction.total()
    sources.update(
        key
        for key, hours in instruction.items()
        if total - hours < 21
        and not (prior.get(rows[key].key) and prior[rows[key].key].instruction)
    )
    return sources


def _linked_reasons(req, projected, assignments):
    """A selected CRN can be the only reason another component is needed."""
    if not req.snapshot:
        return
    listings = {(s.term, s.crn): s for s in req.snapshot.sections if s.links}
    selected = {p.attempt.id: p.crn for p in assignments}
    for item in assignments:
        row = item.attempt
        section = listings.get((row.term, item.crn))
        if not section or permitted(
            req.record.approvals,
            "pairing",
            row.course,
            row.term,
            row.topic,
            item.enrollment.rule_id,
        ):
            continue
        for course, allowed in section.links.items():
            eligible = [
                other.id
                for other in projected.attempts
                if other.course == course
                and (
                    (other.term == row.term and selected.get(other.id) in allowed)
                    or (term_number(other.term) < term_number(row.term) and meets_grade(other, "C"))
                )
            ]
            if len(eligible) == 1:
                yield eligible[0], row


def extra_reasons(req, projected, assignments, progress, loads):
    """Build an independent chain of necessity from each unallocated attempt to a goal."""
    degree = catalog(req.record.year)
    prefs = req.settings
    existing = {a.id for a in req.record.attempts}
    degree_sources = _degree_support(req, projected, progress)
    future = [item.attempt for item in assignments]
    fixed = {
        r.course for r in future if r.id in existing and prefs.satisfies_request(r.course, r.term)
    }
    reasons = {
        r.id: ""
        for r in future
        if (
            r.id in degree_sources
            or r.id in existing
            or prefs.pins.get(r.course) == r.term
            or prefs.satisfies_request(r.course, r.term)
            and r.course not in fixed
        )
    }
    # The solver may be stopped after its first valid solution. Each extra must still
    # have a real effect if removed, even when a second prerequisite route is valid.
    dependents = defaultdict(list)
    for source, target in _linked_reasons(req, projected, assignments):
        dependents[source].append((target.id, "Linked section for " + target.course))
    for row in future:
        if row.id in reasons:
            continue
        remaining = [a for a in projected.attempts if a.id != row.id]
        earned = earned_rows(remaining, req.record.approvals)
        pending = unsupported_hours(earned, degree, progress)
        earned = [r for r in earned if r.id not in pending]
        if sum(a.credits for a in earned if a.instruction) < 30:
            reasons[row.id] = "KSU residence minimum of 30 hours"
        elif sum(a.credits for a in earned if a.level >= 3000) < 39:
            reasons[row.id] = "Upper-division minimum of 39 hours"
        elif sum(a.credits for a in earned) < 120:
            reasons[row.id] = "Degree minimum of 120 hours"
        else:
            for item in assignments:
                target = item.attempt
                if (
                    not target.resident
                    or target.id == row.id
                    or term_number(target.term) < term_number(row.term)
                ):
                    continue
                entry = registration(target.course, degree)
                if not entry or (
                    row.course not in item.enrollment.used
                    and not any(
                        n.operator in {"standing", "earned"} for n in entry.enrollment_rule.leaves()
                    )
                ):
                    continue
                if not enrollment_check(
                    target.course,
                    target.term,
                    remaining,
                    req.record.approvals,
                    entry,
                    target.topic,
                    standing=prefs.standing.get(target.term),
                    online_learner=prefs.online_learner,
                ).qualified:
                    dependents[row.id].append((target.id, "Required for " + target.course))
            if prefs.minimum and loads[row.term] - row.credits < prefs.minimum:
                dependents[row.id].extend(
                    (r.id, "Active-term minimum")
                    for r in future
                    if r.term == row.term and r.id != row.id
                )
    while True:
        n = len(reasons)
        for source, targets in dependents.items():
            if source not in reasons:
                for key, reason in targets:
                    if key in reasons:
                        reasons[source] = reason
                        break
        if n == len(reasons):
            return reasons


def check_plan(req: PlanRequest, payload: dict) -> list[str]:
    try:
        result = PlanResult.model_validate_json(json.dumps(payload, allow_nan=False), strict=True)
        return _replay(req, result)
    except (ValidationError, ValueError, KeyError, IndexError, TypeError, OverflowError):
        return ["Invalid plan structure or academic evidence"]


def _replay(req: PlanRequest, plan: PlanResult) -> list[str]:
    errors = []
    prefs = req.settings
    terms = prefs.calendar
    if term_number(prefs.start) < term_number(FIRST_TERM):
        return [PAST_REGISTRATION]
    if issues := commitment_issues(req.record.attempts, prefs) + simultaneous_issues(req):
        return issues
    if plan.status not in {"optimal", "feasible"} or not plan.audit or not plan.audit.complete:
        return ["No complete recommendation to verify"]
    if not plan.audit.validated:
        errors.append("The projected audit is not validated")
    if plan.conflicts or plan.repairs or plan.diagnostic is not None:
        errors.append("A successful plan cannot claim a failure or a repair")
    if versions(req) != plan.version:
        errors.append("Input snapshot or solver version differs")
    future = [item.attempt for item in plan.assignments]
    before = history(req)
    existing = {a.id: a for a in req.record.attempts}
    seen = {a.id for a in before}
    slots = set()
    credits = Counter()
    study = Counter()
    course_terms = defaultdict(list)
    for row in future:
        if row.id in seen or (
            (row.course, row.term) in slots and (row.id not in existing or not row.repeat_credit)
        ):
            return ["Duplicate attempt or course in one term"]
        slots.add((row.course, row.term))
        seen.add(row.id)
        if row.term not in terms:
            return ["Placement outside the planning horizon"]
        if row.id in existing:
            if row.status != existing[row.id].status or projected_attempt(
                req, existing[row.id]
            ) != row.model_copy(update={"status": "completed"}):
                errors.append("Existing commitment changed")
        elif (
            not row.resident
            or row.approved
            or row.renewal
            or row.repeatable
            or row.evidence
            or row.original_course
            or row.accepted is not None
            or row.grade != new_grade(req, row.course)
        ):
            errors.append("New attempt has an unauthorized grade, origin or approval")
        if row.status not in {"planned", "in_progress"} or (
            row.status == "in_progress" and row.id not in existing
        ):
            errors.append("Projected work cannot be posted")
        course_terms[row.course].append(row.term)
        credits[row.term] += row.credits
        if row.resident and directed_study(row):
            study[row.term] += row.credits
    if any(amount > 3 for amount in study.values()):
        errors.append("Directed study exceeds the term limit in §2.13")
    if set(existing) - seen:
        return [*errors, "Plan omitted a fixed commitment"]
    generated = [a for a in future if a.id not in existing]
    distinct = {r.course for r in existing.values() if r.repeat_credit}
    if any(row.course in distinct for row in generated):
        return [*errors, "Missing repeatable topic and evidence on a new attempt"]
    duplicates = duplicate_codes(req.record.approvals)
    identities = Counter(duplicates.get(a.key, a.key) for a in generated)
    if any(count > 1 for count in identities.values()):
        errors.append("Unexpected repeated degree credit")
    new_courses = {row.course for row in generated}
    conflicts = [
        (set(a), set(b))
        for a, b in credit_conflicts(catalog(req.record.year))
        if new_courses.intersection(a + b)
    ]
    if conflicts:
        commitments = [projected_attempt(req, existing[a.id]) for a in future if a.id in existing]
        previous = {a.course for a in earned_rows(before + commitments, req.record.approvals)}
        courses = new_courses | previous
        if any(courses & a and courses & b for a, b in conflicts):
            errors.append("New enrollment conflicts with existing credit")
    pending = {a.course for a in before if a.resident and a.grade in PENDING}
    for a in generated:
        if a.course in pending:
            errors.append("Resolve a pending grade before adding a new attempt")
        if any(
            b.course == a.course
            and b.status != "completed"
            and term_number(b.term) >= term_number(a.term)
            for b in existing.values()
        ):
            errors.append("A retake must follow the committed attempt")
    if any((p.course, p.term) in slots for p in prefs.forbidden):
        errors.append("Excluded placement")
    if any(t not in course_terms[c] for c, t in prefs.pins.items()):
        errors.append("Course pin violated")
    if set(prefs.excluded) & {r.course for r in future} or set(prefs.requested) - {
        r.course
        for r in future
        if r.course not in prefs.requested_after
        or term_number(r.term) > term_number(prefs.requested_after[r.course])
    }:
        errors.append("Explicit course constraint violated")
    if plan.loads != {t: credits[t] for t in terms}:
        return ["Term load mismatch"]
    for term in terms:
        load = credits[term]
        if load > credit_limit(req, term) or (load and load < prefs.minimum):
            errors.append("Term cap or active minimum violated")
    last = max((terms.index(r.term) for r in future), default=-1)
    finish = terms.index(plan.finish) if plan.finish else -1
    if finish < last or plan.finish_index != (finish if finish >= 0 else None):
        errors.append("Finish does not match the enrollment calendar")
    if prefs.deadline and finish > terms.index(prefs.deadline):
        errors.append("Finish after deadline")
    listings = {
        (s.term, s.course)
        for s in (req.snapshot.sections if req.snapshot else [])
        if s.status != "canceled"
    }
    unlisted = {
        a.attempt.id
        for a in plan.assignments
        if a.attempt.resident and a.crn is None and (a.attempt.term, a.attempt.course) in listings
    }
    errors.extend(check_weeks(req, future, plan.weeks, unlisted=unlisted))
    projected = projected_record(req, future, finish=plan.finish)
    if finish > last:
        # Check the allocation on every earlier possible completion date. A
        # different decision on an unrelated course cannot justify a delay.
        payload = plan.audit.model_dump(mode="json")
        for i in range(last, finish):
            date = terms[i] if i >= 0 else prior_cutoff(req)
            earlier_record = projected.model_copy(update={"as_of": date})
            if not check_audit(earlier_record, payload, credit_only=True):
                errors.append("Unexplained wait for a degree decision")
                break
    ledger = defaultdict(set)
    for p in plan.audit.progress:
        for unit in p.evidence:
            for source in unit.input_ids:
                ledger[source].add(p.rule.id)
    degree = catalog(req.record.year)
    sections = {(s.course, s.term, s.topic.casefold()): s for w in plan.weeks for s in w.sections}
    for item in plan.assignments:
        row = item.attempt
        if (
            len(item.requirements) != len(ledger[row.id])
            or set(item.requirements) != ledger[row.id]
        ):
            errors.append("Incorrect applied requirements")
        if not row.resident:
            if (
                row.origin != "transfer"
                or row.accepted is not True
                or row.id not in existing
                or item.crn is not None
                or item.section_approval is not None
                or item.title != transfer_entry(row).title
                or item.offering != transfer_offering()
                or item.enrollment != transfer_evidence(row)
            ):
                errors.append("Outside study cannot claim a KSU registration")
            continue
        earlier = [a for a in projected.attempts if term_number(a.term) < term_number(row.term)]
        entry = registration(row.course, degree)
        if (
            not entry
            or (
                row.credits not in [entry.credits, *entry.variable]
                and not (row.id in existing and confirmed_topic_hours(row))
            )
            or item.title != entry.title
        ):
            errors.append("Missing registration detail or unsupported credit value")
            continue
        if (
            row.status != "in_progress"
            and not row.repeatable
            and attempts_so_far(earlier, row.course) >= 2
            and not permitted(req.record.approvals, "repeat", row.course, row.term, row.topic)
        ):
            errors.append("Third KSU attempt without permission")
        if (
            row.id not in existing
            and row.topic
            and not item.crn
            and not permitted(
                req.record.approvals,
                "permission",
                row.course,
                row.term,
                row.topic,
                entry.id,
                specific=True,
            )
        ):
            errors.append("Unlisted topic lacks topic-specific permission")
        evidence = enrollment_check(
            row.course,
            row.term,
            projected.attempts,
            req.record.approvals,
            entry,
            row.topic,
            standing=prefs.standing.get(row.term),
            online_learner=prefs.online_learner,
        )
        if evidence.qualified is False or item.enrollment != evidence:
            errors.append("Missing or incorrect registration evidence")
        available = offering(req, row.course, row.term, without_section=item.crn is None)
        if (
            available.state == "not_expected"
            or (available.state == "scheduled" and item.crn is None)
            or (available.state == "unknown" and not prefs.allow_unknown)
            or (
                row.id not in existing
                and entry.coverage == "unconfirmed"
                and available.state == "unknown"
                and offering(req, row.course, row.term).state != "scheduled"
            )
            or item.offering != available
        ):
            errors.append("Unsupported offering")
        section = sections.get((row.course, row.term, row.topic.casefold()))
        if item.crn != (section.crn if section else None):
            errors.append("Section identifier mismatch")
        if item.section_approval != section_approval(req.record.approvals, section, entry.id):
            errors.append("Incorrect section approval")
    justified = extra_reasons(req, projected, plan.assignments, plan.audit.progress, credits)
    for row in future:
        if row.id not in justified:
            errors.append("Unexplained extra enrollment")
    expected_weeks = [
        w.term
        for w in plan.weeks
        if credits[w.term]
        and w.sections
        and all(s.timing_known and s.status == "open" for s in w.sections)
        and len(w.sections) == sum(a.term == w.term for a in future)
    ]
    unlocated_days = set()
    for week in plan.weeks:
        for work in week.fixed:
            if work.meeting.campus not in {"Marietta", "Kennesaw", "Online"}:
                unlocated_days.update(meeting_dates(work.meeting))
    unresolved = []
    if unlocated_days:
        for week in plan.weeks:
            days = set()
            for section in week.sections:
                for meeting in section.meetings:
                    days.update(meeting_dates(meeting))
            for shift in week.shifts:
                days.update(meeting_dates(shift))
            for job in week.fixed:
                days.update(meeting_dates(job.meeting))
            if not days.isdisjoint(unlocated_days):
                unresolved.append(week.term)
    if plan.travel_review_terms != unresolved:
        errors.append("Unverified work location")
    if expected_weeks != plan.complete_weeks:
        errors.append("Unverified weekly coverage")
    errors.extend(check_audit(projected, plan.audit.model_dump(mode="json")))
    checks = projected_checks(projected, plan.audit.progress)
    if plan.k_credit != k_credit_questions(req.record):
        errors.append("K credit review differs from the posted record")
    if checks != plan.checks:
        errors.append("Graduation check mismatch")
    if any(
        c.state != "met"
        for c in checks
        if c.id in {"earned_hours", "upper_division", "residence", "major_residence"}
    ):
        errors.append("Graduation hour, level or residence failure")
    expected = _metrics(req, plan, len(unlisted))
    if (
        len(plan.objectives) != len(expected)
        or {o.metric: o.value for o in plan.objectives} != expected
    ):
        errors.append("Objective totals mismatch")
    if any(
        o.bound > o.value + 1e-6 or (o.proven and abs(o.bound - o.value) > 1e-6)
        for o in plan.objectives
    ):
        errors.append("Inconsistent objective bound")
    # A partial solve can certify only the leading stages. A bound from a
    # later stage would depend on an earlier optimum that has not been fixed.
    priority = {
        "earliest": (),
        "balanced": ("peak",),
        "trips": ("untimed_hours", "campus_days", "campus_changes"),
    }[prefs.objective]
    order = list(dict.fromkeys([*priority, *expected]))
    if [o.metric for o in plan.objectives] != order:
        errors.append("Objective order does not match the requested profile")
    proven = True
    for stage in plan.objectives:
        if not proven and (stage.proven or stage.bound != 0):
            errors.append("Claimed progress after an unresolved objective")
            break
        proven = stage.proven
    if (plan.status == "optimal") != proven or plan.status != plan.audit.status:
        errors.append("Incorrect proof status")
    if errors:
        return errors
    # Rebuild only the finite list of eligible attempts and its limitations.
    # No constraint model or solver is used to check the student-facing claims.
    allowed = domain(req)
    options = {opt.row.id: opt for opt in allowed.options}
    residence = set()
    for row in future:
        opt = options.get(row.id)
        if not opt or opt.row != row.model_copy(
            update={"status": opt.row.status, "term": opt.row.term}
        ):
            return ["Enrollment differs from the modeled course choices"]
        if opt.residence_only:
            residence.add(row.id)
    if plan.limits != allowed.limits + allowed.gaps:
        errors.append("Missing or incorrect limits on the search")
    label, assumptions = plan_summary(req, plan, residence)
    reasons = enrollment_reasons(req, projected, plan.assignments, justified, residence)
    if label != plan.label or assumptions != plan.assumptions:
        return [*errors, PLAN_TEXT]
    for item in plan.assignments:
        row = item.attempt
        section = sections.get((row.course, row.term, row.topic.casefold()))
        if item.reason != reasons[row.id] or item.warnings != course_warnings(
            req, item.enrollment, item.offering, section
        ):
            return [*errors, PLAN_TEXT]
    return errors
