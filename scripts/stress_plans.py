"""Run eight deterministic perturbations of every synthetic degree pathway."""

import argparse
import json
from collections import Counter
from random import Random

from fixtures.transcripts import CASES, PATHS, passing_record
from packages.planner.plan_check import check_plan
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan

PATHWAYS = [
    (year, branch)
    for year in CASES
    for branch in (["general", *PATHS] if year >= "2020-2021" else ["general"])
]
VARIANTS = (
    "missing",
    "low_grades",
    "withdrawals",
    "commitments",
    "residence",
    "skip_summer",
    "transfer_grades",
    "short_limit",
)
CASE_COUNT = len(VARIANTS) * len(PATHWAYS)


def problem(case: int) -> PlanRequest:
    if not 0 <= case < CASE_COUNT:
        raise ValueError(f"Select a case from 0 to {CASE_COUNT - 1}")
    variant, path = divmod(case, len(PATHWAYS))
    rng = Random(9000 + case)
    record = passing_record(*PATHWAYS[path])
    rows = record.attempts
    settings = {
        "start": "Fall 2030",
        "cap": rng.choice([9, 12, 15, 18]),
        "terms": rng.choice([2, 3, 4]),
        "time_limit": 2,
        "seed": case,
    }
    match VARIANTS[variant]:
        case "missing":
            rows.remove(rng.choice(rows))
        case "low_grades":
            for a in rng.sample(rows, 2):
                a.grade = "D"
        case "withdrawals":
            for a in rng.sample(rows, 3):
                a.grade = "D" if a.level >= 3000 else rng.choice(["W", "F", "D"])
        case "commitments":
            for a in rng.sample(rows, 3):
                if a.level >= 3000 or a.course.startswith("CSE "):
                    a.term = settings["start"]
                    a.status = "in_progress"
                    a.grade = rng.choice(["C", "D", "F", "B"])
                else:
                    rows.remove(a)
        case "residence":
            for a in rows:
                if a.level >= 3000 and rng.random() < 0.8:
                    a.origin, a.accepted = "transfer", True
            settings["minimum"] = rng.choice([0, 3, 6, 12])
        case "skip_summer":
            for a in rng.sample(rows, 6):
                rows.remove(a)
            settings.update(summer=False, minimum=rng.choice([3, 6]))
        case "transfer_grades":
            for a in rng.sample(rows, 3):
                a.origin, a.accepted, a.grade = "transfer", True, "T"
                a.approved = rng.choice([False, "C", "B"])
                a.evidence = "Synthetic evidence"
            rows.remove(next(a for a in rows if a.course == "CS 4850"))
            settings.update(
                terms=3, deadline="Summer 2031", objective=rng.choice(["trips", "balanced"])
            )
        case "short_limit":
            for a in rng.sample(rows, 8):
                rows.remove(a)
            settings.update(time_limit=rng.choice([0.45, 0.75, 1.25]), terms=5)
    return PlanRequest(record=record.model_dump(), settings=settings)


def run_case(case: int) -> dict:
    req = problem(case)
    before = req.model_dump_json()
    plan = solve_plan(req, repairs=False)
    if req.model_dump_json() != before:
        raise RuntimeError(f"case {case} changed its inputs")
    if plan.status in {"error", "invalid"}:
        raise RuntimeError(f"case {case} failed with status {plan.status}")
    if plan.validated != (plan.status in {"optimal", "feasible"}):
        raise RuntimeError(f"case {case} has inconsistent validation status")
    if plan.validated:
        errors = check_plan(req, json.loads(plan.model_dump_json()))
        if errors:
            raise RuntimeError(f"case {case} did not pass replay: {errors}")
    elif plan.assignments or plan.finish:
        raise RuntimeError(f"case {case} displayed an unverified recommendation")
    return {
        "case": case,
        "variant": VARIANTS[case // len(PATHWAYS)],
        "year": req.record.year,
        "branch": req.record.branch,
        "limit_seconds": req.settings.time_limit,
        "status": plan.status,
        "finish": plan.finish,
        "replayed": plan.validated,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, help=f"Replay just one case (0 to {CASE_COUNT - 1})")
    args = parser.parse_args()
    if args.case is not None and not 0 <= args.case < CASE_COUNT:
        parser.error(f"Select a case from 0 to {CASE_COUNT - 1}")
    selected = [args.case] if args.case is not None else range(CASE_COUNT)
    rows = [run_case(case) for case in selected]
    print(
        json.dumps(
            {
                "status_counts": Counter(r["status"] for r in rows),
                "replayed": sum(r["replayed"] for r in rows),
                "cases": rows,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
