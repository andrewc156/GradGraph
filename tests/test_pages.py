"""Cross-check the static planner's wire model and JSON request boundary."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from ortools.sat.python import cp_model as native

from apps.api.main import app
from apps.pages import cp_model as browser
from apps.pages.dispatch import dispatch
from packages.planner.catalog import YEARS
from packages.planner.domain import domain
from packages.planner.elective_bound import project
from packages.planner.import_limits import REQUEST_BYTES
from packages.planner.model import PlanningModel
from packages.planner.scenario import PlanRequest
from scripts.build_pages import samples


def normalize_signs(proto):
    def flip(bound):
        if bound == browser.MIN:
            return browser.MAX
        if bound == browser.MAX:
            return browser.MIN
        return -bound

    for row in proto.constraints:
        if row.HasField("linear"):
            linear = row.linear
            if linear.coeffs and linear.coeffs[0] < 0:
                linear.coeffs[:] = [-x for x in linear.coeffs]
                linear.domain[:] = [flip(x) for x in reversed(linear.domain)]


def compare_models(standard, web, tmp_path):
    path = tmp_path / "model.bin"
    assert standard.export_to_file(str(path))
    proto = browser.CpModelProto.FromString(path.read_bytes())
    normalize_signs(proto)
    normalize_signs(web.proto)
    for i, (expected, actual) in enumerate(
        zip(proto.constraints, web.proto.constraints, strict=True)
    ):
        assert expected == actual, f"Constraint {i} differs"
    assert proto == web.proto


@pytest.mark.parametrize("first_year", [False, True])
def test_browser_and_native_degree_models_have_identical_constraints(
    monkeypatch, tmp_path, first_year
):
    request = PlanRequest.model_validate_json(Path("fixtures/degree.json").read_bytes())
    if first_year:
        request.record.attempts = []
        request = PlanRequest(record=request.record, settings={"start": "Spring 2027"})
    options = domain(request)
    pool = None
    if first_year:
        options, pool = project(request, options)
        assert pool

    def make_model():
        instance = PlanningModel(request, options, explain=True, pool=pool)
        instance.model.minimize(sum(instance.objectives.values()))
        return instance.model

    standard = make_model()
    monkeypatch.setattr(native, "CpModel", browser.CpModel)
    compare_models(standard, make_model(), tmp_path)


def test_boolean_literals_hints_minimum_and_maximization_match_native(tmp_path):
    def make_model(api):
        model = api.CpModel()
        a, b = (model.new_bool_var(name) for name in "ab")
        x = model.new_int_var(-8, 8, "work")
        y = model.new_int_var(-10, 10, "load")
        model.add_exactly_one([a, ~b])
        model.add_at_most_one(a, b)
        model.add_assumption(a)
        model.add(x > 1).only_enforce_if([a, ~b])
        model.add(3 * x < 2 * y + 3)
        model.add_min_equality(y, [x - 2, 4 * ~a + 3, -1])
        model.add_hint(a, 1)
        model.minimize(2 * x + 1)
        copy = model.clone()
        copy.clear_hints()
        copy.add_hint(b, 0)
        copy.maximize(api.LinearExpr.weighted_sum([x, ~b], [3, -7]) + 4)
        assert model.proto.solution_hint.values[0] == 1
        return copy

    compare_models(make_model(native), make_model(browser), tmp_path)


@pytest.mark.parametrize("year", YEARS)
def test_all_published_catalog_requests_match_the_local_api(year):
    client = TestClient(app)
    for path in [f"/catalogs/{year}", f"/catalogs/{year}/credit-checks", f"/course-credits/{year}"]:
        response = client.get(path)
        assert response.status_code == 200
        assert json.loads(dispatch(path, None)) == {"value": response.json()}


def test_only_checked_examples_are_inlined():
    examples = json.loads(samples())
    assert len(examples) == 2
    for item in examples:
        response = TestClient(app).post("/plans", json=item["request"])
        assert response.status_code == 200
        assert response.json() == item["result"]


@pytest.mark.parametrize(
    ("path", "body", "message"),
    [
        ("/restore", '{"inputs":1,"inputs":2}', "Duplicate JSON field"),
        ("/gpa", '{"record":Infinity}', "Invalid JSON number"),
        ("/plans", "null", "request object"),
        ("/catalogs/../registration", None, "Unknown catalog"),
        ("/registration", "{}", "Unknown planner request"),
        ("/plans", '{"kind":"sample","extra":"personal-note"}', "Extra inputs"),
    ],
)
def test_invalid_requests_are_rejected_in_the_worker(path, body, message):
    response = json.loads(dispatch(path, body))
    assert list(response) == ["error"]
    assert message in response["error"]
    assert "personal-note" not in response["error"]


def test_request_size_limit_measures_utf8_bytes():
    data = '{"kind":"sample","extra":"' + "é" * (REQUEST_BYTES // 2) + '"}'
    assert "exceeds the limit" in json.loads(dispatch("/plans", data))["error"]
    assert "exceeds the limit" not in json.loads(dispatch("/restore", data))["error"]
