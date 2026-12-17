"""KSU 2026-27 grading policy, sections 3.1-3.3 and 3.7."""

from collections import defaultdict
from fractions import Fraction
from math import ceil
from typing import Self

from pydantic import Field, model_validator

from .records import POINTS, Attempt, Grade, Model, Record, Term, term_number

GRADING = "https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9271"
REPEAT_START = term_number("Fall 2015")
NON_INSTRUCTION = {"K", "T", "EX"}
PENDING = {"I", "IP", "NR"}


class GpaRequest(Record):
    projected: list[Attempt] = Field(default_factory=list, max_length=300)
    target: float | None = Field(default=None, ge=0, le=4)
    as_of: Term | None = None

    @model_validator(mode="after")
    def scenario_ids(self) -> Self:
        ids = {row.id for row in self.attempts}
        for row in self.projected:
            if row.id in ids:
                raise ValueError("Use a unique attempt ID for each projected course")
            ids.add(row.id)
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


class GpaSnapshot(Model):
    institutional: GpaTotals
    cumulative: GpaTotals
    terms: dict[str, GpaTotals]
    earned_hours: int
    qualifying_hours: int
    ledger: list[GpaLine]
    ambiguities: list[str]


class GpaResult(Model):
    posted: GpaSnapshot
    projected: GpaSnapshot | None = None
    all_a: GpaSnapshot | None = None
    target: float | None = None
    needed_average: float | None = None
    needed_cumulative_average: float | None = None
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


def _order(row: Attempt) -> tuple[int, str]:
    return term_number(row.term), row.id


def _credit_rank(row: Attempt) -> tuple[int, tuple[int, str]]:
    return POINTS.get(row.grade, 0), _order(row)


def _repeats(group: list[Attempt], enrollments: set[int], ambiguities: list[str]) -> dict[str, str]:
    """Return exclusions from institutional and term GPA for one course or topic."""
    excluded = {}
    best = None
    for row in group:
        if row.origin == "transfer" and best is not None and row.accepted is not False:
            if row.grade not in POINTS:
                if row.earned:
                    ambiguities.append(f"{row.course}: verify the external repeat grade.")
                continue
            if POINTS[row.grade] <= POINTS[best.grade]:
                continue
            when = term_number(row.term)
            if not row.recognized or when < REPEAT_START or best.term == row.term:
                ambiguities.append(f"{row.course}: confirm external repeat equivalence and timing.")
            elif any(term > when for term in enrollments):
                excluded[best.id] = (
                    f"Higher external grade on {row.id}, followed by KSU enrollment."
                )
                best = None
            else:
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
            excluded[best.id] = f"Higher or equal grade on later attempt {row.id}."
            best = row
    return excluded


def _snapshot(rows: list[Attempt]) -> GpaSnapshot:
    groups = defaultdict(list)
    enrollments = set()
    ambiguities = []
    pending = set()
    for row in sorted(rows, key=_order):
        if row.resident and row.status != "planned" and row.grade not in NON_INSTRUCTION:
            enrollments.add(term_number(row.term))
        if row.status == "in_progress":
            pending.add(row.key)
        if row.status != "completed":
            continue
        groups[row.key].append(row)
        if row.renewal:
            ambiguities.append(
                f"{row.course}: confirm Academic Renewal credit and residence with the Registrar."
            )
        if row.grade in {"WF", "W#", "P"}:
            ambiguities.append(f"{row.course}: verify {row.grade} under the policy for {row.term}.")

    earned_by_course = {}
    qualifying = set()
    excluded = {}
    for key, group in groups.items():
        excluded.update(_repeats(group, enrollments, ambiguities))
        passing = [row for row in group if row.earned]
        if passing:
            earned_by_course[key] = max(passing, key=_credit_rank)
        local = [
            row
            for row in passing
            if row.resident
            and not row.renewal
            and row.grade not in NON_INSTRUCTION
            and row.id not in excluded
        ]
        if local:
            qualifying.add(max(local, key=_credit_rank).id)
        if key in pending or (len(group) > 1 and any(row.grade in PENDING for row in group)):
            ambiguities.append(f"{group[0].course}: pending grades can change repeat exclusions.")

    # BSCS degree credit uses one physics sequence. GPA still includes both.
    for first, second in (("PHYS 1111", "PHYS 2211"), ("PHYS 1112", "PHYS 2212")):
        options = [
            [
                earned_by_course[course]
                for course in (base, base + "L")
                if course in earned_by_course
            ]
            for base in (first, second)
        ]
        if all(options):
            omitted = min(
                options,
                key=lambda option: (
                    sum(row.credits for row in option),
                    sum(POINTS.get(row.grade, 0) * row.credits for row in option),
                ),
            )
            for row in omitted:
                del earned_by_course[row.course]
                qualifying.discard(row.id)
            ambiguities.append(
                f"Confirm which {first} or {second} credits apply. Omitted "
                + ", ".join(row.course for row in omitted)
                + " from earned hours."
            )
    earned = {row.id for row in earned_by_course.values()}
    ledger = []
    for row in rows:
        completed = row.status == "completed"
        cumulative = completed and row.resident and row.grade in POINTS
        institutional = cumulative and not row.renewal and row.id not in excluded
        credit = row.credits if row.id in earned else 0
        if not completed:
            reason = "No posted grade."
        elif not row.resident:
            reason = "External work contributes no KSU quality points."
        elif not cumulative:
            reason = f"{row.grade} carries no GPA hours."
        elif row.renewal:
            reason = "Academic Renewal. Retained in cumulative GPA."
        else:
            reason = excluded.get(row.id, "Included in both GPAs.")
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
                instruction_hours=credit
                if row.resident and row.grade not in NON_INSTRUCTION and not row.renewal
                else 0,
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


def _needed(target: float, totals: GpaTotals, future_hours: int) -> float | None:
    if not future_hours:
        return None
    retained_points = totals.quality_points - 4 * future_hours
    threshold = Fraction(ceil(Fraction(str(target)) * 100), 100)
    required = threshold * totals.hours - retained_points
    return max(0.0, float(required / future_hours))


def compute_gpa(request: GpaRequest) -> GpaResult:
    """Use as_of for the posted cutoff. Only projected rows supply scenario grades."""
    rows = [
        row
        for row in request.attempts
        if request.as_of is None or term_number(row.term) <= term_number(request.as_of)
    ]
    result = GpaResult(posted=_snapshot(rows), target=request.target)
    if not request.projected:
        if request.target is not None:
            result.notes.append("Select remaining graded courses to estimate the average needed.")
        return result

    scenario = []
    all_a = []
    for row in request.projected:
        grade = row.grade
        if grade is None and row.resident:
            result.notes.append(
                f"{row.course}: no grade assumed. Only the all-A estimate includes it."
            )
        elif grade is None:
            result.notes.append(f"{row.course}: no external repeat grade assumed.")
        elif (grade in POINTS and POINTS[grade] < 2) or grade in {"U", "W", "WM", "W#"}:
            result.recheck_attempt_ids.append(row.id)
        assumed = row.model_copy(update={"status": "completed"}) if grade else row
        scenario.append(assumed)
        if row.resident and (grade is None or grade in POINTS):
            assumed = row.model_copy(update={"status": "completed", "grade": "A"})
        all_a.append(assumed)
    result.projected = _snapshot(rows + scenario)
    result.all_a = _snapshot(rows + all_a)
    if result.recheck_attempt_ids:
        result.notes.append("Recheck degree credit and prerequisites for the listed grades.")
    if request.target is not None:
        ids = {row.id for row in all_a}
        lines = [line for line in result.all_a.ledger if line.attempt_id in ids]
        hours = sum(line.credits for line in lines if line.institutional)
        cumulative_hours = sum(line.credits for line in lines if line.cumulative)
        result.needed_average = _needed(request.target, result.all_a.institutional, hours)
        result.needed_cumulative_average = _needed(
            request.target, result.all_a.cumulative, cumulative_hours
        )
        result.notes.append(
            "The institutional average needed assumes the same repeat exclusions as the all-A "
            "estimate. Actual grades can change which attempts count."
        )
        if not hours:
            result.notes.append("No projected hours count toward institutional GPA.")
        elif result.needed_average is not None and result.needed_average > 4:
            result.notes.append("Even all A grades fall short of the institutional target.")
        if result.needed_cumulative_average is not None and result.needed_cumulative_average > 4:
            result.notes.append("Even all A grades fall short of the cumulative target.")
    return result
