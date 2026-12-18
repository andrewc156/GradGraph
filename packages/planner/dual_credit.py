"""Resolve overlapping credit restrictions after selecting one award for each repeat."""

from collections import defaultdict
from collections.abc import Sequence
from functools import cache

from .catalog import credit_conflicts, policy_sources
from .records import Approval, Attempt, duplicate_codes

# A change between editions is a question, never an automatic equivalence.
CREDIT_QUESTIONS = (
    *((f"CS {number}", f"AI {number}") for number in (3642, 4267, 4277, 4732, 4742)),
    ("MATH 2332", "STAT 2332"),
    ("COM 1100", "COMM 1100"),
    ("JPN 1002", "JAPN 1002"),
    ("CS 4365", "CS 4265"),
    ("CS 3304", "CS 3305"),
    ("CS 3501", "CS 3503"),
    ("CS 4242", "CS 3642"),
    ("CS 4242", "AI 3642"),
    ("ECON 2100", "ECON 2106"),
    ("PERS 2700", "ISD 2700"),
    ("SCI 1101", "SCI 1101K"),
)


def duplicate_questions(codes: set[str]) -> list[str]:
    pairs = [pair for s in policy_sources() for pair in s.review_pairs]
    return [
        f"Do {old} and {new} carry duplicate credit under graduation §5.6? "
        "Both currently count. Confirm with KSU and record the retained code if needed."
        for old, new in (*CREDIT_QUESTIONS, *pairs)
        if old in codes and new in codes
    ]


def _components(neighbors):
    pending = set(neighbors)
    while pending:
        todo = {min(pending)}
        group = set()
        while todo:
            code = todo.pop()
            group.add(code)
            todo.update(neighbors[code] - group)
        pending -= group
        yield frozenset(group)


def _retained(group, neighbors, awards, preferred):
    """Maximum independent set on one small credit component, including any lab edges."""

    def score(codes):
        rows = [awards[c] for c in codes]
        return (
            len(preferred & codes),
            sum(a.credits for a in rows),
            sum(a.grade_strength * a.credits for a in rows),
            sum(a.credits for a in rows if a.instruction),
            tuple(sorted(codes)),
        )

    @cache
    def best(remaining):
        if not remaining:
            return remaining
        code = min(remaining)
        others = remaining - {code}
        take = best(others - neighbors[code]) | {code}
        if not neighbors[code] & others:
            return take
        return max(take, best(others), key=score)

    return best(group)


def dual_credit(
    awards: dict[str, Attempt], approvals: Sequence[Approval]
) -> tuple[dict[str, str], list[str]]:
    """Return omitted credit identities and any decisions that still need confirmation."""
    neighbors = defaultdict(set)
    decisions = duplicate_codes(approvals)

    def link(a, b):
        if a in awards and b in awards:
            neighbors[a].add(b)
            neighbors[b].add(a)

    for left, right in credit_conflicts():
        for a in left:
            for b in right:
                link(a, b)
    for other, kept in decisions.items():
        link(other, kept)
    preferred = {kept for other, kept in decisions.items() if other in awards and kept in awards}
    omitted = {}
    questions = []
    for group in _components(neighbors):
        chosen = _retained(group, neighbors, awards, preferred)
        provisional = []
        for code in sorted(group - chosen):
            if decisions.get(code) in chosen:
                omitted[code] = (
                    f"Documented duplicate. Only {decisions[code]} contributes earned hours."
                )
            else:
                retained = ", ".join(sorted(neighbors[code] & chosen))
                omitted[code] = f"Excluded from earned hours under §5.6. Retained {retained}."
                provisional.append(code)
        if provisional:
            questions.append(
                f"Confirm which credits apply under graduation §5.6 for {', '.join(sorted(group))}. "
                f"Omitted {', '.join(provisional)} from earned hours."
            )
    questions.extend(duplicate_questions(awards.keys() - omitted.keys()))
    return omitted, questions
