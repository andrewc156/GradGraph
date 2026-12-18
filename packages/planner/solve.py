"""Build, solve, and independently verify a degree scenario before releasing any placement."""

from collections import Counter, defaultdict
from hashlib import sha256
from time import perf_counter

from .audit import ledger_view, recognized
from .domain import domain
from .elective_bound import project
from .enrollment import FIRST_TERM, PAST_REGISTRATION, enrollment_check, section_approval
from .external import TRANSFER_NOTE, commitment_issues, transfer_evidence, transfer_offering
from .k_credit import k_credit_questions
from .model import PlanningModel
from .optimize import Search, concrete, conflict_set, optimize, realize
from .outcome import Placement, PlanResult, Repair
from .plan_check import check_plan, extra_reasons
from .planning_data import (
    offering,
    prior_cutoff,
    projected_checks,
    projected_record,
    simultaneous_issues,
    versions,
)
from .records import term_number
from .scenario import PlanRequest, credit_limit, load_notes

# Avoid the extra proof pass on small registries. The threshold only changes
# search order. Any better pooled bound must be realized by actual courses.
POOL_THRESHOLD = 450

LABELS = {
    "optimal": "Earliest under these assumptions",
    "feasible": "Best plan found",
    "infeasible": "No feasible plan inside this horizon",
    "incomplete": "More evidence needed",
    "invalid": "Check the scenario inputs",
    "timeout": "Time limit reached without a result",
    "error": "Plan withheld after a solver or verification failure",
}


def _windows(req: PlanRequest):
    """Partition finish dates where the degree approvals differ. Never extend an expired approval."""
    approvals = [
        x for x in req.record.approvals if x.kind in {"degree", "progression", "waiver", "topic"}
    ]
    start, previous = 0, None
    for i, term in enumerate([prior_cutoff(req), *req.settings.calendar]):
        current = tuple(x.active(term, req.record.year) for x in approvals)
        if i and current != previous:
            yield start, i - 1
            start = i
        previous = current
    yield start, req.settings.terms


def _search(req, data, stop):
    best = None
    uncertain = False
    instance = None
    # The full registry stays available if the optimistic problem has a
    # better vector than can be attained by its individually modeled courses.
    named, pool = project(req, data) if len(data.options) > POOL_THRESHOLD else (data, None)
    for window in _windows(req):
        instance = PlanningModel(req, named, window, pool=pool)
        remaining = stop - perf_counter()
        search = optimize(instance, stop if pool is None else stop - max(remaining, 0) * 0.55)
        reserve = 0.15 if remaining < 1.0 else 0.45
        if pool and not realize(instance, search, stop - max(remaining, 0) * reserve):
            saved = concrete(instance, search, search.named) if search.named else None
            full, trial = instance, Search("timeout")
            if perf_counter() < stop:
                full = PlanningModel(req, data, window)
                trial = optimize(full, stop)
            if saved and trial.status in {"infeasible", "error"}:
                return instance, Search("error")
            if saved and (trial.solver is None or saved.vector < trial.vector):
                search = saved
            else:
                instance, search = full, trial
        if search.status == "error":
            return instance, search
        if search.status == "infeasible":
            continue
        if search.solver is None:
            uncertain = True
            break
        if best is None or search.vector < best[1].vector:
            best = instance, search
        if req.settings.objective == "earliest":
            break
        uncertain |= search.status != "optimal"
    if best:
        instance, search = best
        if uncertain:
            search.status = "feasible"
            for stage in search.stages:
                stage.proven, stage.bound = False, 0
        return instance, search
    return instance, Search("timeout" if uncertain else "infeasible")


def _read(instance: PlanningModel, search: Search) -> PlanResult:
    req, data, solver = instance.request, instance.data, search.solver
    if instance.bound and solver.value(instance.bound.used):
        raise ValueError("Only a named course assignment can be returned")
    prefs = req.settings
    terms = prefs.calendar
    weeks = [w.read(solver) for w in instance.sections.weeks]
    selected = {(s.term, s.course, s.topic.casefold()): s for w in weeks for s in w.sections}
    existing = {r.id: r for r in req.record.attempts}
    rows = []
    for opt in data.options:
        for i, x in instance.placements[opt.row.id].items():
            if solver.value(x):
                status = existing[opt.row.id].status if opt.fixed else "planned"
                row = opt.row.model_copy(update={"term": terms[i], "status": status})
                rows.append((i, row, opt))
    rows.sort(key=lambda x: (x[0], x[1].course, x[1].id))
    finish = solver.value(instance.finish)
    finish_term = terms[finish - 1] if finish else None
    projected = projected_record(req, [row for _, row, _ in rows], finish=finish_term)
    progress = instance.allocation.read(solver)
    audit = ledger_view(projected, progress, search.status, *recognized(projected, data.degree))
    applied = defaultdict(list)
    for p in progress:
        for unit in p.evidence:
            for source in unit.input_ids:
                if p.rule.id not in applied[source]:
                    applied[source].append(p.rule.id)
    assignments = []
    used = defaultdict(list)
    for i, row, opt in rows:
        section = selected.get((row.term, row.course, row.topic.casefold()))
        if row.resident:
            available = offering(req, row.course, row.term, without_section=section is None)
            proof = enrollment_check(
                row.course,
                row.term,
                projected.attempts,
                req.record.approvals,
                opt.entry,
                row.topic,
                standing=prefs.standing.get(row.term),
                online_learner=prefs.online_learner,
            )
        else:
            available = transfer_offering()
            proof = transfer_evidence(row)
        for match in proof.matches:
            if row.course not in used[match.attempt_id]:
                used[match.attempt_id].append(row.course)
        warnings = list(proof.notes)
        if not section:
            warnings.append(available.detail)
            warnings.append(
                "No verified meeting schedule. Check the timetable against work and travel."
            )
        else:
            if section.status != "open":
                warnings.append(f"Registration is conditional. Section status is {section.status}.")
            if not section.timing_known:
                warnings.append("Meeting time or location is incomplete. Check for conflicts.")
            if req.snapshot.synthetic:
                warnings.append("Synthetic schedule for demonstration only.")
        reasons = []
        if opt.fixed:
            reasons.append("Existing commitment" if row.resident else "Transfer commitment")
        if prefs.pins.get(row.course) == row.term:
            reasons.append("Pinned term")
        if prefs.satisfies_request(row.course, row.term):
            reasons.append("Requested course")
        if any(
            a.course == row.course and term_number(a.term) < term_number(row.term)
            for a in projected.attempts
        ):
            reasons.append("Repeat attempt")
        if opt.residence_only:
            reasons.append("KSU residence")
        if applied[row.id]:
            reasons.append("Degree requirement")
        assignments.append(
            Placement(
                attempt=row,
                title=opt.entry.title,
                requirements=applied[row.id],
                reason=" · ".join(reasons),
                offering=available,
                enrollment=proof,
                crn=section.crn if section else None,
                section_approval=section_approval(req.record.approvals, section, opt.entry.id),
                warnings=warnings,
            )
        )
    loads = {t: solver.value(x) for t, x in zip(terms, instance.loads, strict=True)}
    extra = extra_reasons(req, projected, assignments, progress, loads)
    for item in assignments:
        reason = extra.get(item.attempt.id)
        if not reason and used[item.attempt.id]:
            reason = "Used for " + ", ".join(used[item.attempt.id])
        if reason:
            item.reason = " · ".join(filter(None, [item.reason, reason]))
    counts = Counter(r.term for _, r, _ in rows)
    complete = [
        w.term
        for w in weeks
        if counts[w.term]
        and len(w.sections) == counts[w.term]
        and all(s.timing_known and s.status == "open" for s in w.sections)
    ]
    unknown_work = {
        day
        for job in prefs.fixed
        if job.meeting.campus in {"Other", "TBA"}
        for day in job.meeting.dates()
    }
    travel_review = []
    if unknown_work:
        for week in weeks:
            meetings = [
                *(job.meeting for job in week.fixed),
                *week.shifts,
                *(m for section in week.sections for m in section.meetings),
            ]
            if any(m.dates() & unknown_work for m in meetings):
                travel_review.append(week.term)
    label = LABELS[search.status]
    if search.status == "optimal":
        label = {
            "balanced": "Lowest peak within the deadline",
            "trips": "Fewest campus days within the deadline",
        }.get(prefs.objective, label)
        if not finish:
            label = "Coursework already covered"
    assumptions = [
        f"Unposted grades use {prefs.grade} unless a course grade is specified. Credit is conditional.",
        "Registration and graduation use the 2026–27 policy snapshot. Confirm future changes.",
        "A scheduled section is a dated listing. Seats and registration are not guaranteed.",
    ]
    if prefs.online_learner:
        assumptions.append(
            "Online Learner status limits KSU registration to fully online sections. "
            "Confirm each unlisted format and your program eligibility with KSU."
        )
    if finish_term and not loads[finish_term]:
        assumptions.append(
            f"Completion depends on a documented degree decision as of {finish_term}. "
            "No enrollment is needed in that term. Confirm the effective date with KSU."
        )
    if term_number(req.record.as_of) > term_number(prefs.start):
        assumptions.append(
            f"The posted audit runs through {req.record.as_of}, after the planning start. "
            f"The plan checks decisions as of {prefs.start} or the projected finish."
        )
    if travel_review:
        assumptions.append(
            "Check the work location and travel for " + ", ".join(travel_review) + ". "
            "Shifts marked Other or TBA block time. Travel to and from them is unverified."
        )
    if prefs.objective == "trips":
        untimed = next(o.value for o in search.stages if o.metric == "untimed_hours")
        if (travel_review or untimed) and search.status == "optimal" and finish:
            label = "Fewest known campus days within the deadline"
        if untimed:
            unit = "credit" if untimed == 1 else "credits"
            assumptions.append(
                f"Meeting details are missing for {untimed} {unit}. Fewer trips first minimizes "
                "credits without known times, then counts campus weekdays and changes. "
                "Actual travel can be higher."
            )
    if req.record.synthetic:
        assumptions.insert(0, "Synthetic record for demonstration. All academic rules still apply.")
    pending = sorted(
        {a.term for a in existing.values() if a.status == "in_progress" and a.term not in terms},
        key=term_number,
    )
    if pending:
        if not finish:
            label = "Coursework projected complete with current courses"
        assumptions.append(
            f"Work in progress in {', '.join(pending)} counts only if completed with the projected grades."
        )
    if any(not r.resident and r.status != "completed" for r in existing.values()):
        assumptions.append(TRANSFER_NOTE)
    assumptions.extend(dict.fromkeys(audit.review))
    if not prefs.summer and any(row.term.startswith("Summer") for _, row, _ in rows):
        assumptions.append(
            "A summer course already in progress stays in the plan. No new summer enrollments are allowed."
        )
    if any(
        not opt.fixed
        and any(a.course == row.course and a.status != "completed" for a in existing.values())
        for _, row, opt in rows
    ):
        assumptions.append(
            f"Course overrides apply to recorded commitments. A later retake uses the default grade of {prefs.grade}."
        )
    if any(opt.residence_only for _, _, opt in rows):
        assumptions.append(
            "Confirm with KSU before repeating transferred or exam credit for residence. "
            "The projected KSU attempt replaces the prior credit and earns no duplicate hours."
        )
    if any(a.offering.state == "unknown" for a in assignments):
        assumptions.append(
            "Unknown offerings are allowed. Confirm the highlighted courses before relying on this finish."
        )
    if any(a.offering.state == "assumed" for a in assignments):
        assumptions.append("Some offerings were assumed for this scenario.")
    if any(a.enrollment.coverage != "current" for a in assignments):
        assumptions.append(
            "Some enrollment rules use older or incomplete sources. Review each course with advising."
        )
    if any(w.travel_shortfall for w in weeks):
        assumptions.append("The proposed week misses a preferred travel buffer.")
    checks = projected_checks(projected, progress)
    assumptions.extend(c.detail for c in checks if c.id == "registration_gap")
    return PlanResult(
        status=search.status,
        label=label,
        version=versions(req),
        k_credit=k_credit_questions(req.record),
        assignments=assignments,
        complete_weeks=complete,
        travel_review_terms=travel_review,
        weeks=weeks,
        finish=finish_term,
        finish_index=finish - 1 if finish else None,
        loads=loads,
        audit=audit,
        checks=checks,
        objectives=search.stages,
        assumptions=assumptions + load_notes(req),
        limits=data.limits + data.gaps,
    )


def _proposals(req: PlanRequest):
    prefs = req.settings
    if prefs.hard_start and prefs.earliest_start:
        yield "Prefer later starts without a hard cutoff", {"hard_start": False}
    if prefs.deadline and prefs.objective == "earliest":
        yield "Remove the deadline within this horizon", {"deadline": None}
    if not prefs.summer:
        yield "Allow summers", {"summer": True}
    if prefs.minimum:
        yield "Remove the active-term minimum", {"minimum": 0}
    if prefs.cap < 18:
        yield "Raise the regular-term limit to 18", {"cap": 18}
    if prefs.summer and prefs.summer_cap < 13:
        yield "Raise the summer limit to 13", {"summer_cap": 13}
    if prefs.terms < 21 and not prefs.deadline:
        limit = min(21, prefs.terms + 3)
        yield f"Extend the horizon to {limit} terms", {"terms": limit}


def _repairs(req: PlanRequest, stop: float):
    found = []
    for change, changes in _proposals(req):
        if len(found) >= 2 or stop - perf_counter() < 0.08:
            break
        settings = req.settings.model_dump() | changes
        settings["time_limit"] = min(req.settings.time_limit, 1.25, stop - perf_counter())
        try:
            alt = PlanRequest.model_validate(req.model_dump() | {"settings": settings})
        except ValueError:
            continue
        trial = solve_plan(alt, repairs=False)
        if trial.validated:
            found.append(
                Repair(change=change, settings=changes, finish=trial.finish, status=trial.status)
            )
    return found


def _missing_schedule(req, data, instance, stop):
    links = instance.sections.missing_links
    omitted = instance.pool and (req.settings.strict_terms or not req.settings.allow_unknown)
    if not instance.sections.unavailable and not links and not omitted:
        return False
    # This diagnostic relaxation cannot supply a recommendation or a suggested repair.
    if stop - perf_counter() < 0.1:
        return True
    snapshot = req.snapshot
    if links:
        sections = []
        for section in snapshot.sections:
            kept = {
                course: crns
                for course, crns in section.links.items()
                if (section.term, section.course, section.crn, course) not in links
            }
            sections.append(section.model_copy(update={"links": kept}))
        snapshot = snapshot.model_copy(update={"sections": sections})
    trial = req.model_copy(
        update={
            "snapshot": snapshot,
            "settings": req.settings.model_copy(update={"strict_terms": [], "allow_unknown": True}),
        }
    )
    _, result = _search(trial, data, min(stop, perf_counter() + 0.8))
    return result.status != "infeasible"


def _failure(req, data, instance, status, repairs, stop):
    conflicts = []
    limits = data.limits + data.gaps + load_notes(req)
    prefs = req.settings
    if status == "infeasible":
        due = prefs.calendar.index(prefs.deadline) + 1 if prefs.deadline else prefs.terms
        total = sum(credit_limit(req, t) for t in prefs.calendar[:due])
        need = 120 - sum(r.credits for r in data.earned)
        if total < need:
            conflicts.append(
                f"At least {need} more hours are needed. These terms allow at most {total}."
            )
        else:
            partial = _missing_schedule(req, data, instance, stop)
            if data.gaps or partial:
                status = "incomplete"
                if partial:
                    for term, code, crn, other in sorted(instance.sections.missing_links)[:5]:
                        limits.append(
                            f"{code} section {crn} in {term} links to {other}. "
                            "A linked CRN is missing from this partial schedule."
                        )
                    limits.append(
                        "Some terms require sections or offering evidence that is missing. Import a fuller schedule."
                    )
            if instance and len(list(_windows(req))) == 1:
                conflicts.extend(conflict_set(instance, min(0.75, stop - perf_counter())))
                if conflicts:
                    limits.append(
                        "These constraints suffice for a conflict together with the academic and timetable rules. A smaller set may also conflict."
                    )
            if not conflicts:
                conflicts.append(
                    "Review required courses, grades, permissions, offerings and time conflicts within this horizon."
                )
    suggestions = _repairs(req, stop) if repairs and status in {"infeasible", "incomplete"} else []
    return PlanResult(
        status=status,
        label=LABELS[status],
        version=versions(req),
        k_credit=k_credit_questions(req.record),
        conflicts=conflicts,
        repairs=suggestions,
        limits=limits,
    )


def _withheld(req, problems):
    revision = versions(req)
    key = sha256((revision.model_dump_json() + repr(problems)).encode()).hexdigest()[:16]
    return PlanResult(
        status="error",
        label=LABELS["error"],
        version=revision,
        diagnostic=f"Verification {key}. Reproduce locally with the same input and revision.",
    )


def solve_plan(request: PlanRequest, *, repairs: bool = True) -> PlanResult:
    start = perf_counter()
    stop = start + request.settings.time_limit
    conflicts = commitment_issues(request.record.attempts, request.settings)
    conflicts.extend(simultaneous_issues(request))
    if term_number(request.settings.start) < term_number(FIRST_TERM):
        conflicts.append(PAST_REGISTRATION)
    if conflicts:
        return PlanResult(
            status="incomplete",
            label=LABELS["incomplete"],
            version=versions(request),
            k_credit=k_credit_questions(request.record),
            conflicts=conflicts,
            solve_seconds=round(perf_counter() - start, 4),
        )
    data = domain(request)
    fixed = {option.row.id for option in data.options if option.fixed}
    if any(
        r.status != "completed" and r.term in request.settings.calendar and r.id not in fixed
        for r in request.record.attempts
    ):
        return PlanResult(
            status="incomplete",
            label=LABELS["incomplete"],
            version=versions(request),
            k_credit=k_credit_questions(request.record),
            limits=data.limits + data.gaps + load_notes(request),
            conflicts=[
                "A committed course has no registration entry. Confirm its credit and prerequisites with KSU."
            ],
            solve_seconds=round(perf_counter() - start, 4),
        )
    instance, search = _search(request, data, stop)
    if search.solver is None:
        result = _failure(request, data, instance, search.status, repairs, stop)
    else:
        try:
            result = _read(instance, search)
            errors = check_plan(request, result.model_dump(mode="json"))
            if errors:
                result = _withheld(request, errors)
            else:
                result.validated = True
        except (ValueError, KeyError, IndexError, TypeError, OverflowError) as error:
            result = _withheld(request, [type(error).__name__])
    result.solve_seconds = round(perf_counter() - start, 4)
    return result
