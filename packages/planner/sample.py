"""Four-term synthetic planner. All term indices refer to the original calendar."""

from itertools import pairwise

import networkx as nx
from ortools.sat.python import cp_model

from .sample_check import SAMPLE, Assignment, SampleRequest, SampleResult, Section, check_sample

__all__ = ["SampleRequest", "SampleResult", "solve_sample"]


def _overlaps_work(section: Section) -> bool:
    work = SAMPLE.work
    return bool(work.days & section.days) and section.start < work.end and work.start < section.end


def _plan(request: SampleRequest, reference: SampleResult | None = None) -> SampleResult:
    model = cp_model.CpModel()
    labels = {}

    def assumption(label: str):
        flag = model.new_bool_var(label)
        model.add_assumption(flag)
        labels[flag.index] = label
        return flag

    calendar = range(len(SAMPLE.terms))
    placement = {}
    term = {}
    for course, data in SAMPLE.courses.items():
        choices = [model.new_bool_var(f"{course}@{t}") for t in calendar]
        model.add_exactly_one(choices)
        for t in calendar:
            if t not in data.offered:
                model.add(choices[t] == 0)
        placement[course] = choices
        term[course] = sum(t * choices[t] for t in calendar)
        if course in request.pins:
            pin = request.pins[course]
            label = f"{course} pinned to {SAMPLE.terms[pin]}"
            model.add(choices[pin] == 1).only_enforce_if(assumption(label))

    concurrent_gaps = []
    for rule in SAMPLE.rules:
        if rule.before in SAMPLE.satisfied:
            continue
        gap = term[rule.course] - term[rule.before]
        if rule.kind == "prior":
            model.add(gap >= 1)
        else:
            model.add(gap >= 0)
            concurrent_gaps.append(gap)

    credits = sum(data.credits for data in SAMPLE.courses.values())
    loads = [
        sum(data.credits * placement[c][t] for c, data in SAMPLE.courses.items()) for t in calendar
    ]
    for t, cap in enumerate(request.caps):
        if cap < credits:
            label = f"{SAMPLE.terms[t]} cap of {cap} credits"
            model.add(loads[t] <= cap).only_enforce_if(assumption(label))
    if not request.summer:
        model.add(loads[1] == 0).only_enforce_if(assumption("Summer disabled"))

    selected = {}
    early = []
    for section in SAMPLE.sections:
        take = model.new_bool_var(section.id)
        key = (section.course, section.term)
        selected.setdefault(key, {})[section.id] = take
        if section.start < SAMPLE.morning_cutoff:
            early.append(take)
            if request.hard_mornings:
                label = f"No starts before {SAMPLE.morning_cutoff:%H:%M}"
                model.add(take == 0).only_enforce_if(assumption(label))
        if request.work and _overlaps_work(section):
            model.add(take == 0).only_enforce_if(assumption("Fixed work hours"))
    for (course, t), options in selected.items():
        model.add(sum(options.values()) == placement[course][t])

    last = calendar[-1]
    finish = model.new_int_var(0, last, "finish")
    model.add_max_equality(finish, list(term.values()))
    if request.deadline is not None:
        deadline = assumption(f"Finish by {SAMPLE.terms[request.deadline]}")
        model.add(finish <= request.deadline).only_enforce_if(deadline)

    peak = model.new_int_var(0, credits, "peak")
    model.add_max_equality(peak, loads)
    score = finish * (len(early) + 1) + sum(early)
    score = score * (credits + 1) + peak
    if reference and reference.validated:
        moves = sum(1 - placement[row.course][row.term] for row in reference.assignments)
        score = score * (len(term) + 1) + moves
    score = score * (last * len(concurrent_gaps) + 1) + sum(concurrent_gaps)
    model.minimize(score * (last * len(term) + 1) + sum(last - t for t in term.values()))

    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = 5
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        model.clear_objective()
        conflicts = list(labels.values())
        if solver.solve(model) == cp_model.INFEASIBLE:
            conflicts = [labels[i] for i in solver.sufficient_assumptions_for_infeasibility()]
        return SampleResult(
            status="infeasible",
            conflicts=conflicts,
            explanation="No plan fits these constraints in the four sample terms.",
        )
    if status == cp_model.UNKNOWN:
        return SampleResult(status="unknown", explanation="No solution found within five seconds.")
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return SampleResult(status="error", explanation="The sample model failed to solve.")

    rows = []
    for course, data in SAMPLE.courses.items():
        t = solver.value(term[course])
        options = selected.get((course, t), {})
        section = next((name for name, take in options.items() if solver.value(take)), None)
        rows.append(
            Assignment(
                course=course, title=data.title, term=t, credits=data.credits, section=section
            )
        )
    result = SampleResult(
        status="optimal" if status == cp_model.OPTIMAL else "feasible",
        finish=solver.value(finish),
        assignments=sorted(rows, key=lambda row: row.term),
        explanation="",
    )
    errors = check_sample(request, result.model_dump(mode="json"))
    if errors:
        return SampleResult(status="error", explanation="Plan check failed. " + ". ".join(errors))
    result.validated = True
    return result


def _strict_chain() -> tuple[list[str], list[str]]:
    graph = nx.DiGraph()
    for rule in SAMPLE.rules:
        if rule.kind == "prior" and rule.before in SAMPLE.courses:
            graph.add_edge(rule.before, rule.course, id=rule.id)
    chain = nx.dag_longest_path(graph)
    return chain, [graph[a][b]["id"] for a, b in pairwise(chain)]


def _explain(request: SampleRequest, result: SampleResult, original: SampleResult | None) -> None:
    rows = {row.course: row for row in result.assignments}
    chain, result.rule_ids = _strict_chain()
    terms = SAMPLE.terms
    sentences = []
    assert result.finish is not None
    if (
        original
        and result.status == original.status == "optimal"
        and original.finish is not None
        and result.finish > original.finish
        and len(chain) == 3
        and set(request.pins) == {chain[0]}
    ):
        before = {row.course: row for row in original.assignments}
        first, middle, last = (rows[c] for c in chain)
        earlier = before[first.course]
        if (
            earlier.section
            and last.term == result.finish
            and all(before[c].term < rows[c].term for c in chain)
        ):
            result.explanation = (
                f"With {first.title} pinned to {terms[first.term]}, "
                f"{middle.title} moves to {terms[middle.term]}. "
                f"{last.title} requires {middle.title} first, so it moves to {terms[last.term]}. "
                f"Keeping the {earlier.section} section preserves the {terms[original.finish]} finish."
            )
            return
    for section in SAMPLE.sections:
        row = rows[section.course]
        label = f"The {section.id} section"
        if row.section == section.id:
            sentences.append(f"{label} fits {terms[section.term]}.")
        elif request.work and _overlaps_work(section):
            sentences.append(f"{label} conflicts with work.")
        elif request.hard_mornings and section.start < SAMPLE.morning_cutoff:
            sentences.append(f"{label} starts before {SAMPLE.morning_cutoff:%H:%M}.")
    if not request.summer:
        sentences.append(f"{terms[1]} is disabled.")
    for course, t in request.pins.items():
        sentences.append(f"{rows[course].title} is pinned to {terms[t]}.")
    sequence = [f"{rows[c].title} in {terms[rows[c].term]}" for c in chain]
    sentences.append(
        f"Prerequisites require {len(chain)} separate terms. Take " + ", then ".join(sequence) + "."
    )
    finish = terms[result.finish]
    if result.status == "optimal":
        sentences.append(f"The earliest finish is {finish}.")
        if original and original.status == "optimal" and original.finish is not None:
            if result.finish == original.finish:
                sentences.append("The finish stays the same as the original plan.")
            else:
                sentences.append(f"The original plan finishes in {terms[original.finish]}.")
    else:
        sentences.append(f"The best plan found in five seconds finishes in {finish}.")
    result.explanation = " ".join(sentences)


def solve_sample(request: SampleRequest) -> SampleResult:
    original = None
    if request.pins:
        original = _plan(request.model_copy(update={"pins": {}}))
    elif request.hard_mornings or not request.summer:
        original = _plan(request.model_copy(update={"hard_mornings": False, "summer": True}))
    result = _plan(request, original)
    if result.validated:
        _explain(request, result, original)
    elif result.status == "infeasible" and request.hard_mornings:
        softened = request.model_copy(update={"hard_mornings": False})
        repair = _plan(softened)
        if repair.validated and repair.finish is not None:
            _, result.rule_ids = _strict_chain()
            result.repair_finish = repair.finish
            result.explanation += (
                f" Making the morning limit a preference restores a "
                f"{SAMPLE.terms[repair.finish]} finish with all other constraints unchanged."
            )
    return result
