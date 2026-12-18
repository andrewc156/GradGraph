"""The finite set of attempt slots that can take part in a solve."""

from collections import defaultdict
from dataclasses import dataclass

from .catalog import Edition, catalog, upper_cs
from .directory import confirmed_topic_hours, credit_issue, stem_exclusion
from .enrollment import Predicate, Registration, registration_questions, rulebook
from .external import transfer_entry
from .gpa import PENDING
from .offerings import FORECAST_NOTICE, forecast_courses
from .planning_data import earned_rows, history, new_grade, projected_attempt
from .records import LEARNING_SUPPORT, POINTS, Attempt, duplicate_codes, term_number
from .scenario import PlanRequest


def registration(code: str, degree: Edition) -> Registration | None:
    entry = rulebook().courses.get(code)
    if entry:
        return entry
    spec = degree.courses.get(code)
    if not spec:
        return None
    return Registration(
        **spec.model_dump(),
        id="unconfirmed." + code.replace(" ", ""),
        source_id="program",
        locator=code,
        coverage="unconfirmed",
        rule=Predicate(operator="all_of"),
        note="Historical course. Verify that an active section can still meet these requirements.",
    )


@dataclass(frozen=True)
class Option:
    row: Attempt
    entry: Registration
    fixed: bool
    residence_only: bool = False
    companion_only: bool = False

    @property
    def code(self):
        return self.row.course


@dataclass
class Domain:
    degree: Edition
    earlier: list[Attempt]
    earned: list[Attempt]
    options: list[Option]
    limits: list[str]
    gaps: list[str]
    duplicates: dict[str, str]
    committed_credit: dict[int, list[Attempt]]

    def baseline(self, *, before: str | None = None) -> dict[str, Attempt]:
        """Awards after all earlier commitments, before any solver-generated attempts."""
        cutoff = term_number(before) if before else None
        last = max((t for t in self.committed_credit if cutoff is None or t < cutoff), default=None)
        rows = self.committed_credit[last] if last is not None else self.earned
        return {self.identity(row): row for row in rows}

    def identity(self, row: Attempt) -> str:
        return self.duplicates.get(row.key, row.key)

    def rank(self, row: Attempt):
        return row.course not in self.duplicates, row.credit_rank


def domain(request: PlanRequest) -> Domain:
    req, prefs = request.record, request.settings
    degree = catalog(req.year)
    rules = degree.requirements(req.branch)
    levels = defaultdict(int)
    entries = rulebook().courses
    known = forecast_courses()
    choices = {code for r in rules for code in r.candidates}
    explicit = {
        *prefs.requested,
        *prefs.pins,
        *(r.course for r in req.attempts if r.status != "completed" and r.term in prefs.calendar),
    }
    choices.update(explicit)
    choices.update(code for ex in req.approvals for code in ex.courses)
    # A forecast constrains individual terms. Its rows cannot delimit a degree's
    # open electives or the alternatives in a registration predicate.
    choices.update(entries)
    for r in rules:
        for c in r.candidates:
            levels[c] = max(levels[c], POINTS[r.grade])
    companions = set()
    for entry in entries.values():
        for leaf in entry.enrollment_rule.leaves():
            if leaf.operator == "same_term":
                companions.add(leaf.course)
            if leaf.course:
                levels[leaf.course] = max(levels[leaf.course], POINTS[leaf.minimum_grade])
                choices.add(leaf.course)
    earlier = history(request)
    unresolved = {a.course: a.grade for a in earlier if a.resident and a.grade in PENDING}
    earned = earned_rows(earlier, req.approvals)
    earned_by_code = {a.course: a for a in earned}
    occupied = {r.id for r in req.attempts}
    fixed = defaultdict(list)
    for r in req.attempts:
        if r.status != "completed" and r.term in prefs.calendar:
            fixed[r.course].append(r)
    limits = [
        "The search covers degree choices, modeled prerequisites, and electives with course details in the local registry. Other free or open-list electives could change the result."
    ]
    if not known:
        limits.append(FORECAST_NOTICE)
    gaps = [message for row in earned if (message := credit_issue(row, degree))]
    targets = {r.courses[0] for r in rules if r.operator == "course"}
    gaps.extend(
        registration_questions(earned, req.approvals, prefs.calendar, targets=targets | explicit)
    )
    resident = [row for row in earned if row.instruction]
    majors = [r for r in rules if r.group in {"major", "electives"}]
    major_potential = sum(
        row.credits
        for row in resident
        if row.level >= 3000 and any(r.accepts(row.course) for r in majors)
    )
    missing_residence = sum(row.credits for row in resident) < 30
    if any(
        not row.instruction
        and row.course in choices
        and row.course not in prefs.excluded
        and row.id not in req.allocation_pins
        and POINTS[new_grade(request, row.course)] < row.replacement_floor
        and (
            missing_residence
            or (
                major_potential < 21
                and row.level >= 3000
                and any(r.accepts(row.course) for r in majors)
            )
        )
        for row in earned
    ):
        gaps.append(
            "A lower projected grade leaves the higher external credit in place. "
            "Ask KSU whether a later repeat could count toward residence in this case."
        )
    options = []
    assumed = {x.course for x in prefs.assume_offered}
    imported = {s.course for s in request.snapshot.sections} if request.snapshot else set()
    topics = defaultdict(dict)
    if request.snapshot:
        for section in request.snapshot.sections:
            if section.topic and section.term in prefs.calendar:
                topics[section.course][section.topic.casefold()] = section.topic
    for approval in req.approvals:
        if approval.kind == "permission" and approval.status == "documented" and approval.topic:
            for code in approval.courses:
                topics[code][approval.topic.casefold()] = approval.topic
    separate_topics = {a.course for a in req.attempts if a.repeat_credit}
    for code in sorted(choices):
        spec = registration(code, degree)
        grades = []
        for commitment in fixed[code]:
            current = projected_attempt(request, commitment)
            if current.resident:
                if not spec:
                    continue
                if current.credits not in [
                    spec.credits,
                    *spec.variable,
                ] and not confirmed_topic_hours(current):
                    raise ValueError("Check the credit value on a planned or in-progress course")
                entry = spec
            else:
                entry = transfer_entry(current)
                if issue := credit_issue(current, degree):
                    gaps.append(issue)
            options.append(Option(current, entry, True))
            grades.append(POINTS.get(current.grade, 0))
        if not spec:
            if code in explicit and (not grades or len(grades) < len(fixed[code])):
                if stem_exclusion(code, prefs.start):
                    gaps.append(
                        f"{code} excludes STEM majors. Ask advising to verify any exception before planning BSCS enrollment."
                    )
                else:
                    gaps.append(f"{code} has no reviewed credit value or registration entry.")
            continue
        if code in separate_topics:
            requested = code in prefs.requested and not any(
                prefs.satisfies_request(code, r.term) for r in fixed[code]
            )
            pinned = code in prefs.pins and not any(r.term == prefs.pins[code] for r in fixed[code])
            if requested or pinned:
                gaps.append(
                    f"{code} uses separate topic credit. Enter the planned attempt, "
                    "topic and supporting evidence in Record before requesting another enrollment."
                )
            continue
        if code in LEARNING_SUPPORT:
            if code not in explicit:
                continue
            limits.append(
                f"{code} adds to your workload but supplies no degree credit or GPA hours. "
                "Confirm placement and the paired sections with your advisor."
            )
        grade = new_grade(request, code)
        level = max(levels[code], 2 if upper_cs(code) else 1)
        covered = bool(grades) and (max(grades) >= min(level, POINTS[grade]))
        if code in explicit and spec.gpa and (not covered or any(r.resident for r in fixed[code])):
            limit = f"{code} · {spec.gpa.describe()}. Permission cannot waive this minimum. "
            if spec.gpa.basis == "department":
                limit += "Both KSU GPAs are checked unless the department confirms one in a course permission. "
            limits.append(limit + "Request any extra course intended solely to improve GPA.")
        if covered and code not in companions:
            continue
        companion_only = covered
        if code in unresolved:
            gaps.append(
                f"Resolve the {unresolved[code]} in {code} with KSU before planning a new attempt."
            )
            continue
        residence_only = False
        if code in earned_by_code and code not in explicit:
            past = earned_by_code[code]
            if past.grade_strength >= level:
                if past.instruction or past.repeat_credit or POINTS[grade] < past.replacement_floor:
                    if code not in companions:
                        continue
                    companion_only = True
                else:
                    residence_only = True
        if code not in entries and code not in known | assumed | imported:
            if code in explicit or any(r.courses == [code] for r in rules):
                gaps.append(
                    f"{code} has no current offering evidence. Ask which current course KSU accepts for {code}."
                )
            continue
        for hours in sorted({spec.credits, *spec.variable}):
            base = "gg." + code.replace(" ", "") + "." + str(hours)
            for number, topic in enumerate(["", *sorted(topics[code].values())]):
                key = f"{base}.t{number}" if topic else base
                while key in occupied:
                    key = "x" + key
                occupied.add(key)
                row = Attempt(
                    id=key, course=code, credits=hours, term=prefs.start, grade=grade, topic=topic
                )
                options.append(Option(row, spec, False, residence_only, companion_only))
    duplicates = duplicate_codes(req.approvals)
    if duplicates:
        limits.append(
            "At most one new attempt per documented duplicate-credit pair is searched. "
            "Both codes retain separate grades and enrollment requirements."
        )
    # A planned or current course is a real enrollment even if it cannot
    # earn additional hours. Resolve all such awards together at each boundary.
    by_date = defaultdict(list)
    for option in options:
        if option.fixed and option.row.earned:
            by_date[term_number(option.row.term)].append(option.row)
    baseline = list(earlier)
    committed = {}
    for term, rows in sorted(by_date.items()):
        baseline.extend(rows)
        committed[term] = earned_rows(baseline, req.approvals)
    return Domain(degree, earlier, earned, options, limits, gaps, duplicates, committed)
