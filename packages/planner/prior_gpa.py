"""Integer prior-GPA constraints for permissioned courses."""

from collections import defaultdict

from .domain import Domain
from .enrollment import gpa_bases
from .gpa import posted_gpa, unconfirmed_grades
from .records import POINTS, term_number
from .scenario import PlanRequest


def _enrollment_cases(model, fixed, options, times, placements):
    """A higher external repeat starts excluding a grade on the next KSU enrollment.

    The latest new enrollment before the test determines which transfer attempts
    have been followed by KSU attendance. With no such repeat there is one case.
    """
    local = {r.key for r in fixed if r.gpa_bearing}
    boundaries = set()
    for row in fixed:
        if row.origin == "transfer" and row.accepted and row.key in local and row.grade in POINTS:
            start = next((i for i, time in enumerate(times) if time > term_number(row.term)), None)
            if start is not None:
                boundaries.add(start)
    enrolled = None
    guards = []
    for i in sorted(boundaries):
        bits = [
            bit for row in options for j, bit in placements[row.id].items() if i <= j < len(times)
        ]
        if not bits:
            break
        later = model.new_bool_var("enrolled_after_transfer")
        model.add_max_equality(later, bits)
        yield [*guards, ~later], enrolled
        enrolled = i
        guards = [later]
    yield guards, enrolled


def _require(model, guards, basis, minimum, fixed, ledger, generated, unknown):
    counted = {line.attempt_id for line in ledger if getattr(line, basis)}
    prior = {row.key: row for row in fixed if row.id in counted}

    # Nonnegative surplus is the exact threshold comparison, including at
    # hundredth boundaries. A zero denominator cannot meet a minimum.
    def margin(row):
        return (100 * POINTS[row.grade] - minimum) * row.credits

    hours = sum(row.credits for row in fixed if row.id in counted)
    balance = sum(margin(row) for row in fixed if row.id in counted)
    uncertain = len(counted & unknown)
    for row, taken in generated:
        # Every generated attempt follows any fixed attempt at that code, and
        # at most one generated slot per credit identity can be selected.
        earlier = prior.get(row.key) if basis == "institutional" else None
        if earlier and POINTS[row.grade] < POINTS[earlier.grade]:
            continue
        hours += (row.credits - (earlier.credits if earlier else 0)) * taken
        balance += (margin(row) - (margin(earlier) if earlier else 0)) * taken
        unknown_change = int(row.id in unknown) - int(earlier is not None and earlier.id in unknown)
        if unknown_change:
            uncertain += unknown_change * taken
    model.add(hours > 0).only_enforce_if(guards)
    model.add(balance >= 0).only_enforce_if(guards)
    model.add(uncertain == 0).only_enforce_if(guards)


def add_prior_gpa(model, req: PlanRequest, data: Domain, placements, bound=None):
    tests = defaultdict(list)
    terms = req.settings.calendar
    for opt in data.options:
        requirement = opt.entry.gpa
        if not requirement:
            continue
        for t, bit in placements[opt.row.id].items():
            term = terms[t]
            if requirement.good_standing and req.settings.standing.get(term, "good") != "good":
                model.add(bit == 0)
                continue
            bases, _ = gpa_bases(opt.entry, term, opt.row.topic, req.record.approvals)
            for basis in bases:
                tests[t, basis, requirement.hundredths].append(bit)
    if not tests:
        return

    fixed = [*data.earlier, *(o.row for o in data.options if o.fixed)]
    options = [o.row for o in data.options if not o.fixed and o.row.shows_enrollment]
    unknown = unconfirmed_grades([*fixed, *options])
    times = [term_number(term) for term in terms]
    for (t, basis, minimum), targets in tests.items():
        rows = [row for row in fixed if term_number(row.term) < times[t]]
        generated = [
            (row, sum(x for i, x in placements[row.id].items() if i < t))
            for row in options
            if row.gpa_bearing and any(i < t for i in placements[row.id])
        ]
        cases = (
            _enrollment_cases(model, rows, options, times[:t], placements)
            if basis == "institutional"
            else [([], None)]
        )
        for guards, extra in cases:
            snapshot = posted_gpa(
                rows,
                additional_enrollment=terms[extra] if extra is not None else None,
            )
            if bound is not None:
                # An aggregate elective may change both grades and later enrollment.
                guards = [*guards, ~bound.used]
            for bit in targets:
                _require(
                    model, [bit, *guards], basis, minimum, rows, snapshot.ledger, generated, unknown
                )
