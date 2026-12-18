"""Distinguish a student's plan to study elsewhere from a KSU registration."""

from .catalog import Source, policy_sources
from .enrollment import Evidence, Predicate, Registration
from .records import Attempt
from .scenario import PlanSettings
from .schedule import Availability

TRANSFER_RULE = "registration.2026-27.transfer"
POLICY = "registration.2026-2027"
TRANSFER_NOTE = (
    "Projected transfer credit depends on KSU accepting the course and grade in time. "
    "Check transient authorization, prerequisites and meeting times with both schools. "
    "Within the horizon these hours count toward your planned load. They add no KSU residence or GPA hours."
)


def commitment_issues(rows: list[Attempt], prefs: PlanSettings) -> list[str]:
    """Identify work outside the credit-bearing KSU schedule model."""
    issues = []
    for row in rows:
        if row.status == "completed":
            continue
        if row.noncredit:
            issues.append(
                f"{row.course} has zero academic credit. Verify its enrollment and workload with KSU. "
                "Only posted noncredit entries can be included in a course plan."
            )
            continue
        if row.resident:
            continue
        name = f"{row.course} ({row.origin}, {row.term})"
        if row.origin != "transfer":
            issues.append(
                f"{name} has no verified course enrollment. "
                "Keep it pending in Record until KSU posts the credit. "
                "Record legislative exemptions separately."
            )
        elif not row.recognized:
            issues.append(
                f"{name} has no confirmed KSU transfer match. "
                "Check the equivalent course and accepted hours before projecting it."
            )
        elif row.term in prefs.calendar:
            if row.course in prefs.section_locks and prefs.pins[row.course] == row.term:
                issues.append(
                    f"{name} cannot use a KSU section lock. Release the section lock in the plan settings."
                )
            if row.term in prefs.strict_terms or not prefs.allow_unknown:
                issues.append(
                    f"{name} has no verified outside timetable. Allow unknown offerings "
                    "and use course-only planning for this term to explore a conditional plan."
                )
    return issues


def transfer_entry(row: Attempt) -> Registration:
    """Keep a fixed workload in the model without importing KSU enrollment conditions."""
    return Registration(
        code=row.course,
        title="Conditional transfer credit",
        credits=row.credits,
        id=TRANSFER_RULE,
        source_id=POLICY,
        locator="Registration §2.17",
        coverage="unconfirmed",
        rule=Predicate(operator="all_of"),
    )


def transfer_evidence(row: Attempt) -> Evidence:
    policy = next(s for s in policy_sources() if s.source_id == POLICY)
    source = Source.model_validate(policy.model_dump(include=set(Source.model_fields)))
    return Evidence(
        course=row.course,
        term=row.term,
        rule_id=TRANSFER_RULE,
        coverage="unconfirmed",
        qualified=False,
        condition="Study at another institution. Confirm enrollment there and transfer approval with KSU.",
        unmet=[],
        used=[],
        notes=[TRANSFER_NOTE],
        source=source,
    )


def transfer_offering() -> Availability:
    return Availability(
        state="unknown",
        complete=False,
        source="Transfer commitment in Record",
        snapshot_date=None,
        detail="A KSU schedule cannot verify the outside section, time or seat.",
    )
