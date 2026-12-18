"""KSU 2026-27 grading policy, sections 3.1-3.3 and 3.7."""

from collections import defaultdict
from collections.abc import Sequence
from fractions import Fraction
from itertools import groupby
from math import ceil
from typing import Self

from pydantic import Field, model_validator

from .catalog import CURRENT, YEARS, catalog, credit_conflicts
from .credits import progression_approval
from .directory import published_hours
from .records import (
    POINTS,
    Approval,
    Attempt,
    Grade,
    Model,
    Record,
    Term,
    duplicate_codes,
    term_number,
    validate_identities,
)
from .repeat_gpa import (
    REPEAT_START,
    Contribution,
    RepeatRange,
    least_at_least,
    outcomes,
    possible_points,
    repeat_range,
    threshold,
    transfer_effect,
)

GRADING = "https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9271"
PENDING = {"I", "IP", "NR"}


class GpaRequest(Record):
    year: str = CURRENT
    projected: list[Attempt] = Field(default_factory=list, max_length=300)
    target: float | None = Field(default=None, ge=0, le=4)
    as_of: Term | None = None

    @model_validator(mode="after")
    def scenario_ids(self) -> Self:
        if self.year not in YEARS:
            raise ValueError("Unknown degree catalog")
        validate_identities(self.attempts + self.projected, self.approvals)
        return self


class GpaTotals(Model):
    quality_points: int
    hours: int
    gpa: float | None
    display: str | None


class GpaLine(Model):
    attempt_id: str
    course: str
    origin: str
    status: str
    term: Term
    grade: Grade | None
    credits: int
    quality_points: int
    cumulative: bool
    institutional: bool
    earned_hours: int
    instruction_hours: int
    qualifying_hours: int
    reason: str


class GpaCreditReview(Model):
    university: str
    program: str


class GpaSnapshot(Model):
    institutional: GpaTotals
    cumulative: GpaTotals
    terms: dict[str, GpaTotals]
    earned_hours: int
    qualifying_hours: int
    ledger: list[GpaLine]
    ambiguities: list[str]
    credit_review: GpaCreditReview | None = Field(default=None, exclude_if=lambda v: v is None)


def unconfirmed_grades(attempts: Sequence[Attempt]) -> set[str]:
    """GPA uses posted KSU values, independent of the student's degree requirements."""
    pending = set()
    for row in attempts:
        if row.resident and not row.learning_support and not row.noncredit:
            hours = published_hours(row)
            confirmed = (
                row.credits in hours if hours is not None else row.credit_confirmed and row.evidence
            )
            if not confirmed:
                pending.add(row.id)
    return pending


def credit_review(snapshot: GpaSnapshot, pending: set[str]) -> GpaCreditReview | None:
    """Report exactly which computations rely on credit values that still need evidence."""
    unknown = [line for line in snapshot.ledger if line.attempt_id in pending]
    qualifying = snapshot.qualifying_hours
    supported = qualifying - sum(line.qualifying_hours for line in unknown)
    cumulative = sum(line.credits for line in unknown if line.cumulative)
    institutional = sum(line.credits for line in unknown if line.institutional)

    def warning(hours: int, kind: str) -> str:
        if not hours:
            return ""
        unit = "hour" if hours == 1 else "hours"
        return f"Confirm the credit values for {hours} reported {kind} GPA {unit} in Record."

    program = warning(cumulative, "cumulative")
    university = warning(institutional, "institutional") if qualifying >= 30 else program
    if supported < 30 <= qualifying:
        university = (
            f"Only {supported} of {qualifying} qualifying KSU hours have confirmed values. "
            "Check the 30-hour threshold before using the institutional GPA."
        )
    if not (university or program):
        return None
    return GpaCreditReview(university=university, program=program)


class TargetPoints(Model):
    graded_hours: int
    minimum_points: int
    attainable_points: int | None


class GpaResult(Model):
    posted: GpaSnapshot
    projected: GpaSnapshot | None = None
    all_a: GpaSnapshot | None = None
    target: float | None = None
    needed_average: float | None = None
    needed_cumulative_average: float | None = None
    institutional_target: TargetPoints | None = None
    cumulative_target: TargetPoints | None = None
    repeat_range: RepeatRange | None = Field(default=None, exclude_if=lambda r: r is None)
    recheck_attempt_ids: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    source: str = GRADING


def _totals(lines: list[GpaLine]) -> GpaTotals:
    points = sum(line.quality_points for line in lines)
    hours = sum(line.credits for line in lines)
    hundredths = points * 100 // hours if hours else 0
    return GpaTotals(
        quality_points=points,
        hours=hours,
        gpa=hundredths / 100 if hours else None,
        display=f"{hundredths / 100:.2f}" if hours else None,
    )


def _enrolled(row: Attempt) -> bool:
    return row.shows_enrollment and row.status != "planned"


def _order(row: Attempt) -> tuple[int, bool, int, str]:
    # A transfer can only supersede a KSU grade from an earlier term. In a
    # same-term KSU tie the last row wins, so count the smaller load provisionally.
    return term_number(row.term), row.origin != "transfer", -row.credits, row.id


def _simultaneous_repeats(group: list[Attempt], ambiguities: list[str]) -> None:
    for term, items in groupby(group, key=lambda row: row.term):
        rows = [row for row in items if row.recognized or row.accepted is None]
        if len(rows) < 2:
            continue
        label = f"{rows[0].course} in {term}"
        if any(row.origin == "transfer" for row in rows) and any(row.resident for row in rows):
            ambiguities.append(
                f"{label}: KSU and transfer attempts have the same term. An external grade "
                "can exclude only an earlier term here. Confirm the order with KSU."
            )
        weights = defaultdict(set)
        for row in rows:
            if not row.exam_credit:
                weights[row.grade_strength, row.instruction].add(row.credits)
        if any(len(values) > 1 for values in weights.values()):
            ambiguities.append(
                f"{label}: attempts in the same term have different credit amounts. "
                "The estimate uses the smaller amount on a tie. Confirm which attempt counts."
            )


def _exam_notes(
    group: list[Attempt], winner: Attempt, reasons: dict[str, str], ambiguities: list[str]
) -> None:
    """Course credit and exam credit for one equivalency can be earned only once."""
    awards = [row for row in group if row.earned and row.exam_credit]
    if not awards:
        return
    for row in awards:
        if row.id != winner.id:
            reasons[row.id] = (
                "Kept the largest exam credit award for this course once."
                if winner.exam_credit
                else "A completed course at C or above takes precedence over exam credit."
            )
    latest = max(term_number(a.term) for a in awards)
    if any(
        r.grade in {"F", "WF", "V"} and term_number(r.term) <= latest and not r.exam_credit
        for r in group
    ):
        ambiguities.append(
            f"{winner.course}: verify the exam type and posting with KSU. Under §6.7.2 "
            "a previous failure or audit can prevent CLEP or DSST credit."
        )
    if winner.exam_credit and any(r.earned and not r.exam_credit for r in group):
        ambiguities.append(
            f"{winner.course}: this estimate uses the exam award. Confirm which credit applies "
            "when the completed course lacks a confirmed C or higher."
        )


def _repeats(group: list[Attempt], enrollments: set[int], ambiguities: list[str]) -> dict[str, str]:
    """Return exclusions from institutional and term GPA for one course or topic."""
    if len(group) > 1:
        _simultaneous_repeats(group, ambiguities)
    excluded = {}
    best = None
    for row in group:
        if row.origin == "transfer" and best is not None and row.accepted is not False:
            if row.grade not in POINTS:
                if row.earned:
                    ambiguities.append(f"{row.course}: verify the external repeat grade.")
                continue
            effect = transfer_effect(
                row, best.term, POINTS[best.grade], max(enrollments, default=-1)
            )
            if effect == "review":
                ambiguities.append(f"{row.course}: confirm external repeat equivalence and timing.")
            elif effect == "exclude":
                excluded[best.id] = (
                    f"Higher external grade on {row.id}, followed by KSU enrollment."
                )
                best = None
            elif effect == "pending":
                ambiguities.append(f"{row.course}: exclusion starts at the next KSU enrollment.")
            continue
        if not row.resident or row.grade not in POINTS or row.renewal:
            continue
        if best is None:
            best = row
            continue
        if term_number(row.term) < REPEAT_START or row.term == best.term:
            ambiguities.append(f"{row.course}: verify repeat order or pre-Fall 2015 policy.")
        if POINTS[row.grade] < POINTS[best.grade]:
            ambiguities.append(
                f"{row.course}: kept the higher earlier grade. Confirm how KSU treats a lower repeat."
            )
            excluded[row.id] = f"Higher grade on {best.id}."
        else:
            excluded[best.id] = (
                f"Same-term repeat. Provisionally counted {row.id}."
                if row.term == best.term
                else f"Higher or equal grade on later attempt {row.id}."
            )
            best = row
    return excluded


# Changes across the reviewed editions are prompts, never automatic equivalences.
CREDIT_QUESTIONS = (
    *((f"CS {number}", f"AI {number}") for number in (3642, 4267, 4277, 4732, 4742)),
    ("MATH 2332", "STAT 2332"),
    ("COM 1100", "COMM 1100"),
    ("JPN 1002", "JAPN 1002"),
    ("CHNS 1002", "CHIN 1002"),
)


def duplicate_questions(codes: set[str]) -> list[str]:
    return [
        f"Do {old} and {new} carry duplicate credit under graduation §5.6? "
        "Both currently count. Confirm with KSU and record the retained code if needed."
        for old, new in CREDIT_QUESTIONS
        if old in codes and new in codes
    ]


def posted_gpa(
    rows: list[Attempt],
    as_of: Term | None = None,
    *,
    approvals: Sequence[Approval] = (),
    additional_enrollment: Term | None = None,
) -> GpaSnapshot:
    """Evaluate validated attempts, including a solver's additional attempt slots."""
    if as_of is not None:
        cutoff = term_number(as_of)
        rows = [row for row in rows if term_number(row.term) <= cutoff]
    groups = defaultdict(list)
    enrollments = {term_number(additional_enrollment)} if additional_enrollment else set()
    ambiguities = []
    pending = set()
    for row in sorted(rows, key=_order):
        if _enrolled(row):
            enrollments.add(term_number(row.term))
        if row.noncredit:
            if row.credits:
                ambiguities.append(
                    f"{row.course} in {row.term} has zero academic credit. "
                    f"Check the {row.credits} reported hours. Audit or billing hours cannot count toward the degree."
                )
            continue
        if row.learning_support:
            if row.course in {"MATH 0989", "MATH 0998"}:
                ambiguities.append(
                    f"{row.course}: archived Learning Support course. "
                    f"Verify the exclusion on the transcript for {row.term}."
                )
            continue
        if row.status == "in_progress":
            pending.add(row.key)
        if row.status != "completed":
            continue
        groups[row.key].append(row)
        if row.renewal:
            ambiguities.append(
                f"{row.course}: confirm Academic Renewal credit and residence with the Registrar."
            )
        if row.resident and row.grade == "NA":
            ambiguities.append(
                f"{row.course} in {row.term}: NA means never attended and changes to W. "
                "Confirm the enrollment date with KSU. NA alone does not trigger a repeat exclusion here."
            )
        if row.grade in {"WF", "W#", "P"}:
            ambiguities.append(f"{row.course}: verify {row.grade} under the policy for {row.term}.")

    earned_by_course = {}
    exam_notes = {}
    qualifying = set()
    excluded = {}
    for key, group in groups.items():
        excluded.update(_repeats(group, enrollments, ambiguities))
        passing = [row for row in group if row.earned]
        if passing:
            earned_by_course[key] = max(passing, key=lambda r: r.credit_rank)
            if len(group) > 1:
                _exam_notes(group, earned_by_course[key], exam_notes, ambiguities)
        local = [row for row in passing if row.instruction and row.id not in excluded]
        if local:
            qualifying.add(max(local, key=lambda r: r.credit_rank).id)
        if key in pending or (len(group) > 1 and any(row.grade in PENDING for row in group)):
            ambiguities.append(f"{group[0].course}: pending grades can change repeat exclusions.")

    # Credit exclusions leave each graded course in its applicable GPA.
    for left, right in credit_conflicts():
        options = [
            [earned_by_course[c] for c in group if c in earned_by_course] for group in (left, right)
        ]
        if all(options):
            omitted = min(
                options,
                key=lambda option: (
                    sum(row.credits for row in option),
                    sum(POINTS.get(row.grade, 0) * row.credits for row in option),
                    sum(row.credits for row in option if row.instruction),
                ),
            )
            for row in omitted:
                del earned_by_course[row.course]
                qualifying.difference_update(a.id for a in groups[row.key])
            ambiguities.append(
                f"Confirm which {left[0]} or {right[0]} credits apply. Omitted "
                + ", ".join(row.course for row in omitted)
                + " from earned hours."
            )
    suppressed = {}
    for other, retained in duplicate_codes(approvals).items():
        if other in earned_by_course and retained in earned_by_course:
            omitted = earned_by_course.pop(other)
            suppressed[omitted.id] = retained
            qualifying.difference_update(a.id for a in groups[other])
    ambiguities.extend(duplicate_questions(set(earned_by_course)))
    earned = {row.id for row in earned_by_course.values()}
    ledger = []
    for row in rows:
        completed = row.status == "completed"
        cumulative = completed and row.gpa_bearing
        institutional = cumulative and not row.renewal and row.id not in excluded
        credit = row.credits if row.id in earned else 0
        if not completed:
            reason = "No posted grade."
        elif row.noncredit:
            reason = "Enrollment with zero academic credit. No earned, residence or GPA hours."
        elif row.learning_support:
            reason = "Learning Support. Enrollment only, with no degree or GPA hours under §§3.3 and 6.9."
        elif not row.resident:
            reason = "External work contributes no KSU quality points."
        elif not cumulative:
            reason = f"{row.grade} carries no GPA hours."
        elif row.renewal:
            reason = "Academic Renewal. Retained in cumulative GPA."
        else:
            reason = excluded.get(row.id, "Included in both GPAs.")
        if row.id in exam_notes:
            reason += " " + exam_notes[row.id]
        if row.id in suppressed:
            reason += f" Documented duplicate. Only {suppressed[row.id]} contributes earned hours."
        ledger.append(
            GpaLine(
                attempt_id=row.id,
                course=row.course,
                origin=row.origin,
                status=row.status,
                term=row.term,
                grade=row.grade,
                credits=row.credits,
                quality_points=POINTS[row.grade] * row.credits if cumulative else 0,
                cumulative=cumulative,
                institutional=institutional,
                earned_hours=credit,
                instruction_hours=credit if row.instruction else 0,
                qualifying_hours=row.credits if row.id in qualifying else 0,
                reason=reason,
            )
        )
    institutional_lines = [line for line in ledger if line.institutional]
    terms = sorted({row.term for row in rows if row.resident}, key=term_number)
    return GpaSnapshot(
        institutional=_totals(institutional_lines),
        cumulative=_totals([line for line in ledger if line.cumulative]),
        terms={
            term: _totals([line for line in institutional_lines if line.term == term])
            for term in terms
        },
        earned_hours=sum(line.earned_hours for line in ledger),
        qualifying_hours=sum(line.qualifying_hours for line in ledger),
        ledger=ledger,
        ambiguities=ambiguities,
    )


def _needed(
    target: float, totals: GpaTotals, choices: Sequence[tuple[int, Sequence[int]]]
) -> tuple[float | None, TargetPoints | None]:
    hours = sum(h for h, _ in choices)
    if not hours:
        return None, None
    retained = totals.quality_points - 4 * hours
    required = max(Fraction(0), Fraction(threshold(target) * totals.hours, 100) - retained)
    minimum = ceil(required)
    attainable = least_at_least(possible_points(choices), minimum)
    return float(required / hours), TargetPoints(
        graded_hours=hours, minimum_points=minimum, attainable_points=attainable
    )


def _target_choices(
    rows: list[Attempt], future: list[Attempt], all_a: GpaSnapshot, target: float | None
):
    counted = {line.attempt_id: line for line in all_a.ledger}
    variable = {row.id for row in future if counted[row.id].cumulative}
    cumulative = [(row.credits, range(5)) for row in future if row.id in variable]
    groups = defaultdict(list)
    latest = -1
    for row in sorted(rows + future, key=_order):
        if _enrolled(row):
            latest = term_number(row.term)
        if row.status == "completed" and not row.noncredit:
            groups[row.key].append(row)

    institutional = []
    ordinary = []
    repeats = []
    fixed_points = fixed_hours = 0
    for group in groups.values():
        winner = next((a for a in group if counted[a.id].institutional), None)
        variables = [a for a in group if a.id in variable]
        if not variables:
            if winner:
                fixed_hours += winner.credits
                fixed_points += counted[winner.id].quality_points
            continue
        if len(group) == 1 and winner:
            ordinary.append(winner.credits)
            institutional.append((winner.credits, range(5)))
            continue
        choices = outcomes(group, variable, latest)
        if winner and winner.id in variable:
            scores = [w.score for w in choices if w and w.id == winner.id]
            institutional.append((winner.credits, scores))
            if len(variables) == 1 and len(scores) == len(choices) == 5:
                ordinary.append(winner.credits)
                continue
        repeats.append(
            [
                Contribution(cost, w.credits * w.score, w.credits)
                if w
                else Contribution(cost, 0, 0)
                for w, cost in choices.items()
            ]
        )

    return (
        institutional,
        cumulative,
        repeat_range(
            fixed_points,
            fixed_hours,
            sum(h for h, _ in cumulative),
            ordinary,
            repeats,
            target,
        ),
    )


def _progression(request: GpaRequest) -> set[str]:
    end = max(
        [row.term for row in request.projected] + ([request.as_of] if request.as_of else []),
        key=term_number,
    )
    return {
        rule.courses[0]
        for rule in catalog(request.year).rules
        if rule.operator == "course"
        and rule.grade == "B"
        and not progression_approval(rule, request.approvals, request.year, end)
    }


def compute_gpa(request: GpaRequest) -> GpaResult:
    """Use as_of for the posted cutoff. Only projected rows supply scenario grades."""
    rows = [
        row
        for row in request.attempts
        if request.as_of is None or term_number(row.term) <= term_number(request.as_of)
    ]
    pending = unconfirmed_grades(rows + request.projected)

    def snapshot(attempts: list[Attempt]) -> GpaSnapshot:
        result = posted_gpa(attempts, approvals=request.approvals)
        result.credit_review = credit_review(result, pending)
        return result

    result = GpaResult(posted=snapshot(rows), target=request.target)
    if not request.projected:
        if request.target is not None:
            result.notes.append("Select remaining graded courses to estimate the average needed.")
        return result

    scenario = []
    all_a = []
    progression = _progression(request)
    for row in request.projected:
        if row.status != "completed" and row.origin in {"exam", "other"}:
            scenario.append(row)
            all_a.append(row)
            result.notes.append(f"{row.course}: unposted {row.origin} credit stays pending.")
            continue
        grade = row.grade
        if grade is None and row.resident:
            result.notes.append(
                f"{row.course}: no grade assumed. Only the all-A estimate includes it."
            )
        elif grade is None:
            result.notes.append(f"{row.course}: no external repeat grade assumed.")
        elif grade == "C" and row.course in progression:
            result.recheck_attempt_ids.append(row.id)
            result.notes.append(
                f"{row.course} has a published B minimum in {request.year}. "
                "Confirm progression separately from permission to register."
            )
        elif (grade in POINTS and POINTS[grade] < 2) or grade in {"U", "W", "WM", "W#", "NA"}:
            result.recheck_attempt_ids.append(row.id)
        assumed = row.model_copy(update={"status": "completed"}) if grade else row
        scenario.append(assumed)
        if row.resident and (grade is None or grade in POINTS):
            assumed = row.model_copy(update={"status": "completed", "grade": "A"})
        all_a.append(assumed)
    result.projected = snapshot(rows + scenario)
    result.all_a = snapshot(rows + all_a)
    if result.recheck_attempt_ids:
        result.notes.append("Recheck degree credit and prerequisites for the listed grades.")
    institutional, cumulative, result.repeat_range = _target_choices(
        rows, all_a, result.all_a, request.target
    )
    bounds = result.repeat_range
    if bounds and bounds.highest and bounds.highest != result.all_a.institutional.display:
        result.notes.append(
            "A repeat worth fewer hours can replace an earlier grade. A different grade combination "
            "can produce a higher institutional GPA than all A. Confirm repeat treatment with KSU."
        )
    if request.target is not None:
        result.needed_average, result.institutional_target = _needed(
            request.target, result.all_a.institutional, institutional
        )
        result.needed_cumulative_average, result.cumulative_target = _needed(
            request.target, result.all_a.cumulative, cumulative
        )
        result.notes.append(
            "The institutional average needed assumes the same repeat exclusions as the all-A "
            "estimate. Actual grades can change which attempts count."
        )
        if not institutional:
            result.notes.append("No projected hours count toward institutional GPA.")
        elif bounds and bounds.minimum_points is None:
            result.notes.append("No modeled grade combination meets the institutional target.")
        elif not bounds and result.needed_average is not None and result.needed_average > 4:
            result.notes.append("Even all A grades fall short of the institutional target.")
        if result.needed_cumulative_average is not None and result.needed_cumulative_average > 4:
            result.notes.append("Even all A grades fall short of the cumulative target.")
    return result
