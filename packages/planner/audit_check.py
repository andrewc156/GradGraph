"""Replay the serialized ledger without importing the allocation model or CP-SAT."""

from collections import Counter, defaultdict

from pydantic import ValidationError

from .audit_types import AuditRequest, AuditView
from .catalog import catalog, upper_cs
from .credits import credit_options, requirements, waived
from .gpa import GpaRequest, compute_gpa
from .records import POINTS, term_number


def check_audit(request: AuditRequest, payload: dict) -> list[str]:
    try:
        view = AuditView.model_validate(payload, strict=True)
    except ValidationError:
        return ["Invalid audit structure"]
    edition = catalog(request.year)
    expected = {r.id: r for r in requirements(request, edition)}
    progress = {p.rule.id: p for p in view.progress}
    if len(view.progress) != len(expected) or progress.keys() != expected.keys():
        return ["Missing or duplicate requirement"]
    errors = []
    audit = compute_gpa(GpaRequest(attempts=request.attempts, as_of=request.as_of)).posted
    earned = {line.attempt_id: line.earned_hours for line in audit.ledger if line.earned_hours}
    rows = {a.id: a for a in request.attempts if a.id in earned}
    credits = list(credit_options(list(rows.values()), edition, request))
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
        exempt = waived(request, rule)
        if (
            (stat.state == "waived") != exempt
            or (exempt and total)
            or stat.missing != (0 if exempt else rule.hours - total)
        ):
            errors.append(f"{key} has incorrect waiver or remaining hours")
        for a in stat.evidence:
            if (
                a.rule_id != key
                or a.attempt_id not in rows
                or a.course != rows[a.attempt_id].course
            ):
                return [f"Unknown credit in {key}"]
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
        codes = set()
        cs = 0
        for a in evidence:
            if a.attempt_id not in rows:
                return ["Unknown carryover attempt"]
            options = [
                credit
                for credit in credits
                if credit.code == a.applied_as
                and credit.eligible(rule, request)
                and any(r.id == a.attempt_id and a.hours <= h for r, h in credit.parts)
                and (a.rule_id != key or credit.authorization == a.authorization)
            ]
            if not options:
                errors.append(f"Unqualified credit in {key}")
                continue
            credit = options[0]
            if credit.route and any(
                not any(b.attempt_id == r.id and b.applied_as == a.applied_as for b in evidence)
                for r, _ in credit.parts
            ):
                errors.append(f"Missing substitution components in {key}")
            if (
                a.rule_id != key
                and POINTS.get(rows[a.attempt_id].grade, 2) < POINTS[carry[key].rule.grade]
            ):
                errors.append("Carryover grade below required grade")
            routes[a.attempt_id].add(credit.route)
            identity = rows[a.attempt_id].key if not credit.route else a.applied_as
            used_codes[identity].add(key)
            codes.add(a.applied_as)
            if upper_cs(a.applied_as):
                cs += a.hours

        if any(set(pair) <= codes for pair in edition.exclusions):
            errors.append(f"Excluded combination in {key}")
        met = total == rule.hours
        if rule.operator in {"course", "any_of"} and len(codes) > 1:
            errors.append(f"Too many course choices in {key}")
        if rule.operator == "sequence":
            if codes and not any(codes <= set(option) for option in rule.bundles):
                errors.append(f"Mixed sequence in {key}")
            met = met and any(codes == set(bundle) for bundle in rule.bundles)
        if rule.count:
            met = met and len(codes) == rule.count
        if rule.max_other is not None and total - cs > rule.max_other:
            errors.append("Other electives exceed their limit")
        met = met and cs >= rule.min_cs
        if (stat.state == "met") != met:
            errors.append(f"Incorrect satisfaction for {key}")

    for attempt_id, amount in applied.items():
        if amount > earned[attempt_id] or len(routes[attempt_id]) > 1:
            errors.append("Double-counted course")
        consumed = {expected[key].donor or key for key in used_by[attempt_id]}
        if len(consumed) > 1 and routes[attempt_id] == {0}:
            errors.append("Unapproved credit split")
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
        and term_number(a.term) <= term_number(request.as_of)
    ):
        errors.append("Attempt total mismatch")
    if view.in_progress != sum(a.credits for a in request.attempts if a.status == "in_progress"):
        errors.append("In-progress total mismatch")
    if view.complete != (
        view.applied == 120 and all(s.state in {"met", "waived"} for s in view.progress)
    ):
        errors.append("Incorrect coursework completion")
    return errors
