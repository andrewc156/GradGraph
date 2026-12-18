"""Finite oracle derived from the six inequalities and the two section options in §1."""

from itertools import product

import pytest

CODES = ("CS 3305", "CS 3502", "CS 4306", "CS 4308", "CS 4504", "CS 4850")


def placements(
    summer=True, hard_mornings=False, work=True, pins=None, deadline=3, caps=(9, 6, 9, 9)
):
    for terms in product(range(deadline + 1), repeat=6):
        data, os, algorithms, languages, parallel, senior = terms
        if not summer and 1 in terms or senior == 1:
            continue
        if data == 0 and hard_mornings and work:
            continue
        if not (data < min(os, algorithms, languages, parallel) and os <= parallel and os < senior):
            continue
        if any(terms.count(t) * 3 > limit for t, limit in enumerate(caps)):
            continue
        if all(terms[CODES.index(c)] == term for c, term in (pins or {}).items()):
            yield terms


CASES = [
    ({}, 60, 2),
    ({"hard_mornings": True}, 6, 3),
    ({"pins": {"CS 3305": 1}}, 6, 3),
    ({"summer": False}, 6, 3),
    ({"hard_mornings": True, "deadline": 2}, 0, None),
]


@pytest.mark.parametrize("options,count,earliest", CASES)
def test_specification(options, count, earliest):
    feasible = list(placements(**options))
    assert len(feasible) == count
    assert min(map(max, feasible), default=None) == earliest


@pytest.mark.parametrize("options,count,earliest", CASES)
def test_api_matches_independent_oracle(options, count, earliest):
    from fastapi.testclient import TestClient

    from apps.api.main import app

    response = TestClient(app).post("/plans", json={"kind": "sample", **options})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["finish"] == earliest
    if not count:
        assert result["status"] == "infeasible" and result["repair_finish"] == 2
        return
    by_code = {item["course"]: item["term"] for item in result["assignments"]}
    assert result["status"] == "optimal" and result["validated"]
    assert tuple(by_code[c] for c in CODES) in set(placements(**options))
    assert max(by_code.values()) == earliest


def test_control_changes_only_one_course():
    from packages.planner.sample import SampleRequest, solve_sample

    fixed = dict(zip(CODES, (0, 1, 2, 2, 1, 2), strict=True))
    for term in (2, 1):
        pins = {**fixed, "CS 4306": term}
        result = solve_sample(SampleRequest(caps=[9, 9, 9, 9], pins=pins))
        assert result.finish == 2 and result.validated
        assert {a.course: a.term for a in result.assignments} == pins


def test_published_move_example_replays_with_the_cli_and_api():
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient

    from apps.api.main import app
    from packages.planner.__main__ import run

    request = json.loads(Path("fixtures/move.json").read_text())
    expected = json.loads(Path("fixtures/move.response.json").read_text())
    assert expected["validated"] and expected["finish"] == 3
    assert expected == run("plans", request)
    assert TestClient(app).post("/plans", json=request).json() == expected
