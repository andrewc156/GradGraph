"""Replay the serialized ledger without importing the allocation model or CP-SAT."""

from collections import Counter, defaultdict

from pydantic import ValidationError

from .audit_notes import explain_credit
from .audit_types import AuditRequest, AuditView, program_advice
from .catalog import catalog, upper_cs
from .credits import credit_options, progression_approval, requirements, waiver_approval
from .directory import business_only, directed_study, stem_exclusion
from .gpa import posted_gpa
from .records import POINTS, term_number


def check_audit(request: AuditRequest, payload: dict, *, credit_only: bool = False) -> list[str]:
    """Compare the full audit, or just its allocations at an earlier decision date."""
    try:
        view = AuditView.model_validate(payload, strict=True)
    except ValidationError:
        return ["Invalid audit structure"]
    if view.status not in {"optimal", "feasible"}:
        return ["No successful allocation to verify"]
    edition = catalog(request.year)
    expected = {r.id: r for r in requirements(request, edition)}
    progress = {p.rule.id: p for p in view.progress}
    if len(view.progress) != len(expected) or progress.keys() != expected.keys():
        return ["Missing or duplicate requirement"]
    errors = []
    if view.guidance != program_advice(view.progress):
        errors.append("Program guidance does not match the applied core credit")
    audit = posted_gpa(request.attempts, request.as_of, approvals=request.approvals)
    earned = {line.attempt_id: line.earned_hours for line in audit.ledger if line.earned_hours}
    rows = {a.id: a for a in request.attempts if a.id in earned}
    credits = {
        (credit.code, credit.route, row.id): (credit, amount)
        for credit in credit_options(list(rows.values()), edition, request)
        for row, amount in credit.parts
    }
    studies = {i for i, row in rows.items() if directed_study(row)}
    directed = {
        key: sum(a.hours for a in p.evidence if a.attempt_id in studies)
        for key, p in progress.items()
    }
    total_study = sum(directed.values())
    free_study = sum(directed[key] for key, rule in expected.items() if rule.group == "free")
    if total_study > 10 or free_study > 3:
        errors.append("Applied directed study exceeds the limit in §2.13")
    applied = Counter()
    used_by = defaultdict(set)
    used_codes = defaultdict(set)
    routes = defaultdict(set)
    carry = {r.donor: progress[r.id] for r in expected.values() if r.donor}
    for key, rule in expected.items():
        stat = progress[key]
        total = sum(a.hours for a in stat.evidence)
        if stat.rule != rule or stat.applied != total or total > rule.hours:
            errors.append(f"{key} does not reconcile")
        waiver = waiver_approval(request, rule)
        exempt = waiver is not None
        exception = (
            None
            if exempt
            else progression_approval(rule, request.approvals, request.year, request.as_of)
        )
        if stat.progression_approval != exception:
            errors.append(f"Incorrect progression decision for {key}")
        if (
            stat.waiver_approval != waiver
            or (stat.state == "waived") != exempt
            or (exempt and total)
            or stat.missing != (0 if exempt else rule.hours - total)
        ):
            errors.append(f"{key} has incorrect waiver or remaining hours")
        evidence_keys = set()
        for a in stat.evidence:
            key_part = (a.attempt_id, a.applied_as)
            if key_part in evidence_keys:
                errors.append(f"Duplicate use of the same credit within {key}")
            evidence_keys.add(key_part)
            if (
                a.rule_id != key
                or a.attempt_id not in rows
                or a.course != rows[a.attempt_id].course
            ):
                return [f"Unknown credit in {key}"]
            reason = f"One surplus credit from {rule.donor}" if rule.donor else rule.title
            if not credit_only and a.reason != reason:
                errors.append(f"Incorrect allocation explanation in {key}")
            applied[a.attempt_id] += a.hours
            used_by[a.attempt_id].add(key)
        if exempt:
            continue
        if rule.donor:
            if total and (
                progress[rule.donor].state != "met"
                or any(a.authorization != rule.source_id for a in stat.evidence)
            ):
                errors.append(f"Unsubstantiated carryover to {key}")
            if (stat.state == "met") != (total == 1):
                errors.append(f"Incorrect carryover status for {key}")
            continue
        evidence = stat.evidence + (carry[key].evidence if key in carry else [])
        selected = {}
        amounts = Counter()
        for a in evidence:
            if a.attempt_id not in rows:
                return ["Unknown carryover attempt"]
            route = a.substitution.key if a.substitution else None
            if not route and business_only(rows[a.attempt_id]):
                errors.append("BBA-only course used without a documented degree exception")
            row = rows[a.attempt_id]
            if not route and stem_exclusion(row.course, row.term):
                errors.append("STEM exclusion requires a documented degree exception")
            part = (a.applied_as, route, a.attempt_id)
            match = credits.get(part)
            if not match:
                errors.append(f"Unqualified credit in {key}")
                continue
            credit, limit = match
            if not credit.eligible(rule, request) or (
                a.rule_id == key and credit.authorization != a.authorization
            ):
                errors.append(f"Unqualified credit in {key}")
            if a.topic_approval != credit.topic_approval(rule, request):
                errors.append(f"Missing or mismatched concentration topic approval in {key}")
            amounts[part] += a.hours
            if amounts[part] > limit:
                errors.append(f"Applied more than the approved credit in {key}")
            if a.rule_id != key:
                receiving = carry[key].rule
                if a.applied_as not in receiving.courses:
                    errors.append("Unapproved source of surplus credit")
                for row in credit.inputs:
                    if row.grade in POINTS:
                        if POINTS[row.grade] < POINTS[receiving.grade]:
                            errors.append("Carryover grade below required grade")
                    elif row.grade_strength < POINTS[receiving.grade]:
                        errors.append("Missing approval for a non-letter carryover")
            for row in credit.inputs:
                routes[row.id].add(route)
                used_by[row.id].add(key)
            used_codes[credit.identity].add((key, route))
            selected[credit.identity, route] = credit

        raw = sum(c.hours for c in selected.values())
        codes = {c.code for c in selected.values()}
        cs = sum(c.hours for c in selected.values() if upper_cs(c.code))
        if rule.group == "free" and studies:
            values = [
                (c.hours, sum(n for r, n in c.parts if r.id in studies)) for c in selected.values()
            ]
            special = sum(d for _, d in values)
            available = max(0, min(10 - total_study, 3 - free_study) + directed[key])
            credited = raw - max(0, special - available)
            if total != min(credited, rule.hours):
                errors.append(f"Unreconciled directed study credit in {key}")
            if any(raw - hours - max(0, special - d - available) >= total for hours, d in values):
                errors.append(f"Unnecessary partial course in {key}")
        else:
            if total != min(raw, rule.hours):
                errors.append(f"Unreconciled credit in {key}")
            if rule.operator == "credits_from" and any(
                raw - c.hours >= rule.hours for c in selected.values()
            ):
                errors.append(f"Unnecessary partial course in {key}")
        if any(set(pair) <= codes for pair in edition.exclusions):
            errors.append(f"Excluded combination in {key}")
        met = total == rule.hours
        if rule.operator in {"course", "any_of"} and len(selected) > 1:
            errors.append(f"Too many course choices in {key}")
        if rule.operator == "sequence":
            compatible = any(codes <= set(option) for option in rule.bundles)
            complete = any(codes == set(option) for option in rule.bundles)
            if rule.lab_route:
                for first in rule.lab_route.four_hour:
                    remaining = codes.difference(first)
                    if remaining <= set(rule.lab_route.one_hour) and len(remaining) <= 3:
                        compatible = True
                        if set(first) <= codes and len(remaining) == 3:
                            complete = True
            if codes and not compatible:
                errors.append(f"Mixed sequence in {key}")
            met = met and complete
        if rule.count:
            if len(selected) > rule.count:
                errors.append(f"Too many courses in {key}")
            met = met and len(codes) == rule.count
        if rule.max_other is not None and raw - cs > rule.max_other:
            errors.append("Other electives exceed their limit")
        met = met and cs >= rule.min_cs
        if (stat.state == "met") != met:
            errors.append(f"Incorrect satisfaction for {key}")

    for attempt_id, amount in applied.items():
        if amount > earned[attempt_id]:
            errors.append("Double-counted course")
        consumed = {expected[key].donor or key for key in used_by[attempt_id]}
        if len(consumed) > 1 and routes[attempt_id] == {None}:
            errors.append("Unapproved credit split")
    if any(len(choices) > 1 for choices in routes.values()):
        errors.append("Substitution inputs reused")
    if any(set(pair) <= used_codes.keys() for pair in edition.exclusions):
        errors.append("Mutually excluded courses applied in different requirements")
    if any(len(bucket) > 1 for bucket in used_codes.values()):
        errors.append("Repeated degree credit")
    if any(rule_id not in used_by[key] for key, rule_id in request.allocation_pins.items()):
        errors.append("Allocation pin ignored")
    unused = {row.attempt_id: row.hours for row in view.unused}
    if len(unused) != len(view.unused) or unused != {
        i: h - applied[i] for i, h in earned.items() if h > applied[i]
    }:
        errors.append("Unused hours do not reconcile")
    if (
        view.earned != sum(earned.values())
        or view.applied != sum(applied.values())
        or view.remaining != 120 - view.applied
    ):
        errors.append("Credit total mismatch")
    if view.resident != sum(line.instruction_hours for line in audit.ledger):
        errors.append("Residence total mismatch")
    if view.attempted != sum(
        a.credits
        for a in request.attempts
        if a.status == "completed"
        and a.grade != "V"
        and not a.noncredit
        and term_number(a.term) <= term_number(request.as_of)
    ):
        errors.append("Attempt total mismatch")
    if view.in_progress != sum(a.credits for a in request.attempts if a.status == "in_progress"):
        errors.append("In-progress total mismatch")
    if view.complete != (
        view.applied == 120 and all(s.state in {"met", "waived"} for s in view.progress)
    ):
        errors.append("Incorrect coursework completion")
    if not errors and not credit_only:
        review, annotated, unused_rows = explain_credit(
            request, edition, list(rows.values()), audit, view.progress, applied, []
        )
        if review != view.review or unused_rows != view.unused:
            errors.append("Incorrect review or explanation of unused credit")
        if any(
            (p.state, p.issues) != (a.state, a.issues)
            for p, a in zip(view.progress, annotated, strict=True)
        ):
            errors.append("Incorrect requirement questions or review status")
    return errors
