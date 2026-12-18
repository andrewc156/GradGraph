"""Generate the student-facing claims from checked plan facts."""

from collections import defaultdict

from .audit_types import AuditRequest
from .enrollment import Evidence
from .external import TRANSFER_NOTE
from .outcome import Placement, PlanResult
from .records import term_number
from .scenario import PlanRequest, load_notes
from .schedule import Availability, Section

LABELS = {
    "optimal": "Earliest under these assumptions",
    "feasible": "Best plan found",
    "infeasible": "No feasible plan inside this horizon",
    "incomplete": "More evidence needed",
    "invalid": "Check the scenario inputs",
    "timeout": "Time limit reached without a result",
    "error": "Plan withheld after a solver or verification failure",
}


def course_warnings(
    req: PlanRequest, proof: Evidence, available: Availability, section: Section | None
) -> list[str]:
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
    return warnings


def enrollment_reasons(
    req: PlanRequest,
    projected: AuditRequest,
    assignments: list[Placement],
    extra: dict[str, str],
    residence: set[str],
) -> dict[str, str]:
    prefs = req.settings
    fixed = {a.id for a in req.record.attempts}
    used = defaultdict(list)
    for item in assignments:
        for match in item.enrollment.matches:
            if item.attempt.course not in used[match.attempt_id]:
                used[match.attempt_id].append(item.attempt.course)
    result = {}
    for item in assignments:
        row = item.attempt
        reasons = []
        if row.id in fixed:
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
        if row.id in residence:
            reasons.append("KSU residence")
        if item.requirements:
            reasons.append("Degree requirement")
        additional = extra.get(row.id)
        if not additional and used[row.id]:
            additional = "Used for " + ", ".join(used[row.id])
        if additional:
            reasons.append(additional)
        result[row.id] = " · ".join(reasons)
    return result


def plan_summary(req: PlanRequest, plan: PlanResult, residence: set[str]) -> tuple[str, list[str]]:
    prefs = req.settings
    terms = prefs.calendar
    existing = {r.id: r for r in req.record.attempts}
    assignments = plan.assignments
    finish_term, loads = plan.finish, plan.loads
    travel_review = plan.travel_review_terms
    label = LABELS[plan.status]
    if plan.status == "optimal":
        label = {
            "balanced": "Lowest peak within the deadline",
            "trips": "Fewest campus days within the deadline",
        }.get(prefs.objective, label)
        if not finish_term:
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
        untimed = next(o.value for o in plan.objectives if o.metric == "untimed_hours")
        if (travel_review or untimed) and plan.status == "optimal" and finish_term:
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
        if not finish_term and plan.status == "optimal":
            label = "Coursework projected complete with current courses"
        assumptions.append(
            f"Work in progress in {', '.join(pending)} counts only if completed with the projected grades."
        )
    if any(not r.resident and r.status != "completed" for r in existing.values()):
        assumptions.append(TRANSFER_NOTE)
    assumptions.extend(dict.fromkeys(plan.audit.review))
    if not prefs.summer and any(a.attempt.term.startswith("Summer") for a in assignments):
        assumptions.append(
            "A summer course already in progress stays in the plan. No new summer enrollments are allowed."
        )
    if any(
        item.attempt.id not in existing
        and any(
            a.course == item.attempt.course and a.status != "completed" for a in existing.values()
        )
        for item in assignments
    ):
        assumptions.append(
            f"Course overrides apply to recorded commitments. A later retake uses the default grade of {prefs.grade}."
        )
    if residence:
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
    if any(w.travel_shortfall for w in plan.weeks):
        assumptions.append("The proposed week misses a preferred travel buffer.")
    assumptions.extend(c.detail for c in plan.checks if c.id == "registration_gap")
    return label, assumptions + load_notes(req)
