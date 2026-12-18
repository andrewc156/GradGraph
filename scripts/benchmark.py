"""Measure warm serial local requests. Keep profiling separate from timed trials."""

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import time
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from ortools.sat.python import cp_model

from apps.api.main import app
from packages.planner.__main__ import run
from packages.planner.catalog import ROOT, YEARS

WORKLOADS = {
    "sample": ("plans", {"kind": "sample"}),
    "first_year": ("plans", {"kind": "degree", "record": {}, "settings": {"time_limit": 6}}),
    "comparison": (
        "compare",
        json.loads((ROOT / "fixtures/degree.json").read_text()) | {"kind": "catalogs"},
    ),
}


FIRST_YEAR_CAPS = {
    "Spring 2027": 18,
    "Summer 2027": 13,
    "Fall 2027": 18,
    "Spring 2028": 18,
    "Summer 2028": 13,
    "Fall 2028": 18,
    "Spring 2029": 18,
    "Summer 2029": 13,
}


def _applied(*, core: int, field: int, major: int, additional: int = 0) -> int:
    software_electives = 6
    free_electives = 5
    return core + field + major + additional + software_electives + free_electives


APPLIED = {
    "2016-2017": _applied(core=36, field=6, major=5, additional=9),
    "2017-2018": _applied(core=36, field=6, major=5, additional=9),
    "2018-2019": _applied(core=36, field=14, major=11, additional=9),
    "2019-2020": _applied(core=36, field=14, major=11, additional=9),
    "2020-2021": _applied(core=39, field=18, major=19),
    "2021-2022": _applied(core=39, field=18, major=22),
    "2022-2023": _applied(core=42, field=18, major=22),
    "2023-2024": _applied(core=42, field=18, major=22),
    "2024-2025": _applied(core=42, field=18, major=22),
    "2025-2026": _applied(core=42, field=18, major=22),
    "2026-2027": _applied(core=42, field=18, major=22),
}


def verify(name: str, body: dict) -> dict:
    """Fail the run if a rejection, timeout or omitted edition looks like a fast response."""
    if name == "comparison":
        rows = body["rows"]
        if [row["eligibility"]["year"] for row in rows] != list(YEARS) or list(APPLIED) != list(
            YEARS
        ):
            raise ValueError("Missing catalog comparison")
        result = {}
        for row in rows:
            year = row["eligibility"]["year"]
            if (
                row["applied"] != APPLIED[year]
                or row["delta"] != APPLIED[year] - 93
                or not row["version_used"]
                or row["version_used"]["degree"] != row["version"]
            ):
                raise ValueError(f"Missing audit or wrong degree in {year}")
            if year < "2021-2022":
                if (
                    row["status"] != "incomplete"
                    or row["validated"]
                    or row["finish"] is not None
                    or row["remaining_load"] is not None
                    or not row["questions"]
                ):
                    raise ValueError(f"Unsupported comparison claim for {year}")
            elif (
                row["status"] != "optimal"
                or not row["validated"]
                or row["finish"] != ("Spring 2028" if year == "2021-2022" else "Fall 2027")
                or row["remaining_load"] != 120 - APPLIED[year]
            ):
                raise ValueError(f"Unverified result for {year}")
            result[year] = [row["status"], row["finish"], row["remaining_load"]]
        return {
            "rows": result,
            "applied": {row["eligibility"]["year"]: row["applied"] for row in rows},
            "proofs": dict(Counter(row["status"] for row in rows)),
            "versions": {row["eligibility"]["year"]: row["version"] for row in rows},
            "controls": rows[-1]["version_used"],
        }
    if body["status"] != "optimal" or not body["validated"]:
        raise ValueError(f"Unverified {name} result")
    if name == "sample":
        sections = {a["course"]: a["section"] for a in body["assignments"] if a["section"]}
        if (
            body["finish"] != 2
            or len(body["assignments"]) != 6
            or sections != {"CS 3305": "MW 09:00"}
        ):
            raise ValueError("Changed six-course result")
        return {"proof": body["status"], "finish": "Fall 2027", "version": body["fixture_version"]}
    loads = {term: hours for term, hours in body["loads"].items() if hours}
    if (
        body["finish"] != "Summer 2029"
        or body["finish_index"] != 7
        or loads.keys() != FIRST_YEAR_CAPS.keys()
        or any(not 0 < hours <= FIRST_YEAR_CAPS[term] for term, hours in loads.items())
        or body["audit"]["applied"] != 120
        or not body["audit"]["validated"]
        or not body["objectives"]
        or not all(stage["proven"] for stage in body["objectives"])
        or sum(body["loads"].values()) != 120
        or max(body["loads"].values()) != 17
    ):
        raise ValueError("Missing first-year degree proof")
    return {
        "proof": body["status"],
        "finish": body["finish"],
        "hours": sum(loads.values()),
        "peak": max(loads.values()),
        "capacity_before_finish": sum(list(FIRST_YEAR_CAPS.values())[:-1]),
        "capacity_with_peak_16": sum(min(16, cap) for cap in FIRST_YEAR_CAPS.values()),
        "courses": len(body["assignments"]),
        "version": body["version"],
    }


def sample(client, name):
    route, payload = WORKLOADS[name]
    cpu = time.process_time_ns()
    start = time.perf_counter_ns()
    response = client.post("/" + route, json=payload)
    body = response.json()
    elapsed = time.perf_counter_ns() - start
    used = time.process_time_ns() - cpu
    response.raise_for_status()
    proof = verify(name, body)
    return {
        "wall_ms": round(elapsed / 1e6, 3),
        "cpu_ms": round(used / 1e6, 3),
        "http": response.status_code,
        "response_bytes": len(response.content),
    }, proof


def profile() -> dict:
    """Instrument the native CP-SAT boundary on a separate untimed CLI pass."""
    original = cp_model.CpSolver.solve
    output = {}
    durations = []

    def measured(*args, **kwargs):
        start = time.perf_counter()
        value = original(*args, **kwargs)
        durations.append(time.perf_counter() - start)
        return value

    for name, (route, payload) in WORKLOADS.items():
        verify(name, run(route, payload))
        durations.clear()
        with patch.object(cp_model.CpSolver, "solve", measured):
            start = time.perf_counter()
            result = run(route, payload)
            elapsed = time.perf_counter() - start
        verify(name, result)
        output[name] = {
            "calls": len(durations),
            "fraction_in_cp_sat": round(sum(durations) / elapsed, 4),
        }
    return output


def hardware():
    if platform.system() == "Darwin":
        return subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    cpu = Path("/proc/cpuinfo")
    if cpu.exists():
        for line in cpu.read_text().splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.processor() or platform.machine()


def benchmark(rounds: int):
    data = {
        "timestamp": datetime.now(UTC).isoformat(),
        "cpu": hardware(),
        "cores": os.cpu_count(),
        "os": platform.platform(),
        "load": os.getloadavg(),
        "python": platform.python_version(),
        "versions": {key: version(key) for key in ("ortools", "fastapi", "pydantic")},
        "seed": 0,
        "workers": 1,
        "limit_seconds_per_solve": {"sample": 5, "first_year": 6, "comparison": 6},
        "warmups_per_workload": 1,
        "rounds": rounds,
        "workloads": {},
    }
    with TestClient(app) as client:
        for name, (_, payload) in WORKLOADS.items():
            _, proof = sample(client, name)
            data["workloads"][name] = {
                "proof": proof,
                "request_sha256": hashlib.sha256(
                    json.dumps(payload, sort_keys=True).encode()
                ).hexdigest(),
                "trials": [],
            }
        for _ in range(rounds):
            for name, stats in data["workloads"].items():
                trial, proof = sample(client, name)
                if proof != stats["proof"]:
                    raise ValueError(f"Changed result for {name}")
                stats["trials"].append(trial)
    for stats in data["workloads"].values():
        for metric in ("wall_ms", "cpu_ms"):
            values = [r[metric] for r in stats["trials"]]
            stats[metric] = {
                "median": statistics.median(values),
                "min": min(values),
                "max": max(values),
            }
    data["errors"] = sum(
        trial["http"] != 200 for case in data["workloads"].values() for trial in case["trials"]
    )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile", action="store_true", help="Use a separate instrumented CLI pass"
    )
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if args.rounds < 5:
        parser.error("Use at least five rounds")
    print(json.dumps(profile() if args.profile else benchmark(args.rounds), indent=2))
