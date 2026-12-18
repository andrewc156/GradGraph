"""Institutional GPA under every possible ordering of repeat grades."""

from collections.abc import Iterable
from fractions import Fraction
from math import ceil
from typing import Literal, NamedTuple

from .records import POINTS, Attempt, Model, term_number

REPEAT_START = term_number("Fall 2015")


class RepeatRange(Model):
    """KSU points across all projected letter grades, including attempts later excluded."""

    graded_hours: int
    minimum_points: int | None
    highest: str | None


def threshold(target: float) -> int:
    return ceil(Fraction(str(target)) * 100)


def transfer_effect(
    transfer: Attempt, prior_term: str, prior_score: int, last_enrollment: int
) -> Literal["review", "exclude", "pending"] | None:
    if transfer.accepted is False or POINTS[transfer.grade] <= prior_score:
        return None
    when = term_number(transfer.term)
    if not transfer.recognized or when < REPEAT_START or prior_term == transfer.term:
        return "review"
    return "exclude" if last_enrollment > when else "pending"


class Winner(NamedTuple):
    id: str
    term: str
    credits: int
    score: int


def outcomes(
    ordered: list[Attempt], variable: set[str], last_enrollment: int
) -> dict[Winner | None, int]:
    """Future repeats see only the current winner. Keep the cheapest way to reach each."""
    states: dict[Winner | None, int] = {None: 0}
    for row in ordered:
        if row.grade not in POINTS:
            continue
        new = {}
        if row.origin == "transfer":
            for winner, cost in states.items():
                if (
                    winner
                    and transfer_effect(row, winner.term, winner.score, last_enrollment)
                    == "exclude"
                ):
                    winner = None
                if winner not in new or cost < new[winner]:
                    new[winner] = cost
        elif row.resident and not row.renewal:
            changing = row.id in variable
            for score in range(5) if changing else [POINTS[row.grade]]:
                current = Winner(row.id, row.term, row.credits, score)
                for previous, cost in states.items():
                    winner = previous if previous and previous.score > score else current
                    total = cost + (score * row.credits if changing else 0)
                    if winner not in new or total < new[winner]:
                        new[winner] = total
        else:
            continue
        states = new
    return states


class Contribution(NamedTuple):
    cost: int
    points: int
    hours: int

    def margin(self, goal: int) -> tuple[int, int]:
        return 100 * self.points - goal * self.hours, self.hours


def _highest(points: int, hours: int, repeats: list[list[Contribution]]) -> str | None:
    # At a fixed hundredth each group can maximize its own surplus. A zero
    # surplus requires a nonempty denominator, hence the tie-break on hours.
    low, high = -1, 401
    while high - low > 1:
        goal = (low + high) // 2
        margin, weight = 100 * points - goal * hours, hours
        for group in repeats:
            gain, counted = max(row.margin(goal) for row in group)
            margin += gain
            weight += counted
        if margin >= 0 and weight:
            low = goal
        else:
            high = goal
    return f"{low // 100}.{low % 100:02d}" if low >= 0 else None


def possible_points(choices: Iterable[tuple[int, Iterable[int]]]) -> int:
    """Bit n is set exactly when a combination of whole grades earns n points."""
    possible = 1
    for credits, scores in choices:
        previous, possible = possible, 0
        for score in scores:
            possible |= previous << (score * credits)
    return possible


def least_at_least(bits: int, minimum: int) -> int | None:
    tail = bits >> minimum
    return minimum + (tail & -tail).bit_length() - 1 if tail else None


def _minimum(
    points: int, hours: int, repeats: list[list[Contribution]], ordinary: list[int], goal: int
) -> int | None:
    # For each number of points earned, retain the greatest surplus toward
    # the GPA goal. A cheaper state with at least that surplus dominates it.
    frontier = {0: (100 * points - goal * hours, hours)}
    for group in repeats:
        best = {}
        for option in group:
            gain, weight = option.margin(goal)
            for cost, (surplus, prior) in frontier.items():
                total = cost + option.cost
                value = surplus + gain, prior + weight
                if total not in best or value > best[total]:
                    best[total] = value
        frontier = {}
        peak = None
        for cost, state in sorted(best.items()):
            if peak is None or state > peak:
                peak = frontier[cost] = state

    bits = possible_points((h, range(5)) for h in ordinary)
    totals = []
    for cost, (surplus, weight) in frontier.items():
        if weight:
            extra = least_at_least(bits, max(0, -(surplus // 100)))
            if extra is not None:
                totals.append(cost + extra)
    return min(totals, default=None)


def repeat_range(
    fixed_points: int,
    fixed_hours: int,
    graded_hours: int,
    ordinary: list[int],
    repeats: list[list[Contribution]],
    target: float | None,
) -> RepeatRange | None:
    if not repeats:
        return None
    hours = fixed_hours + sum(ordinary)
    highest = _highest(fixed_points + 4 * sum(ordinary), hours, repeats)
    return RepeatRange(
        graded_hours=graded_hours,
        highest=highest,
        minimum_points=(
            _minimum(fixed_points, hours, repeats, ordinary, threshold(target))
            if target is not None
            else None
        ),
    )
