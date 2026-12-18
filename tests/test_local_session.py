"""Local imports are bounded in bytes. Validation must not echo private input."""

import json

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app

JSON = {"Content-Type": "application/json"}
client = TestClient(app, raise_server_exceptions=False)


def assert_private(response, status):
    assert response.status_code == status
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    policy = response.headers["Content-Security-Policy"].split("; ")
    assert {"default-src 'self'", "connect-src 'self'", "script-src 'self'"} <= set(policy)
    assert "private-note" not in response.text


def test_chunked_throwaway_request_is_still_accepted():
    def chunks():
        yield b'{"attempts":'
        yield b"[]}"

    result = client.post("/gpa", content=chunks(), headers=JSON)
    assert_private(result, 200)
    assert result.json()["posted"]["earned_hours"] == 0


@pytest.mark.parametrize("length", [None, "5", "2000001"])
def test_actual_byte_limit_includes_chunked_and_underreported_uploads(length):
    def chunks():
        yield b'{"attempts":'
        for _ in range(4):
            yield b" " * 500_000
        yield b"[]}"

    headers = JSON if length is None else JSON | {"Content-Length": length}
    response = client.post("/gpa", content=chunks(), headers=headers)
    assert_private(response, 413)


@pytest.mark.parametrize("length", ["-1", "broken", "9" * 5000])
def test_invalid_content_length_is_a_client_error(length):
    response = client.post("/gpa", content=b"{}", headers=JSON | {"Content-Length": length})
    assert_private(response, 400)


def test_rejects_wrong_content_type_without_caching_a_private_response():
    assert_private(client.post("/plans", content=b"private-note"), 415)


@pytest.mark.parametrize(
    "data",
    [{"private-note": 1}, {"attempts": [{"id": "private-note"}]}, {"attempts": "private-note"}],
)
def test_error_paths_omit_user_controlled_keys_and_values(data):
    result = client.post("/audit", json=data)
    assert_private(result, 422)
    assert result.json()["detail"][0]["msg"]


def test_too_many_unknown_fields_do_not_amplify_the_response():
    body = json.dumps({f"private-note-{i}": "example" for i in range(1000)})
    result = client.post("/plans", content=body, headers=JSON)
    assert_private(result, 422)
    assert len(result.json()["detail"]) <= 20


def test_plan_file_limit_is_separate_from_an_ordinary_scenario():
    body = b" " * 2_000_100 + b"{}"
    result = client.post("/restore", content=body, headers=JSON)
    assert_private(result, 422)
    assert result.json()["detail"][0]["msg"]


def test_cli_files_enforce_the_same_limits_and_keep_invalid_fields_private(tmp_path):
    from subprocess import run
    from sys import executable

    source = tmp_path / "input.json"
    for data, expected in [
        (b'{"private-note":true}', "Extra inputs"),
        (b" " * 2_000_000 + b"{}", "2000000 bytes"),
        (b"[" * 2000 + b"private-note", "Invalid JSON"),
    ]:
        source.write_bytes(data)
        result = run(
            [executable, "-m", "packages.planner", "audit", source],
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 2 and expected in result.stderr
        assert "private-note" not in result.stderr and not result.stdout


@pytest.mark.parametrize("path", ["/gpa", "/audit", "/plans", "/restore"])
def test_duplicate_json_members_are_rejected_before_any_grade_can_be_selected(path):
    body = (
        rb'{"attempts":[{"id":"private-note","course":"CS 3305","term":"Fall 2026",'
        rb'"credits":3,"grade":"D","gra\u0064e":"A"}]}'
    )
    if path == "/plans":
        body = b'{"record":' + body + b"}"
    elif path == "/restore":
        body = (
            b'{"format":"gradgraph.plan","revision":1,"timeline":{},'
            b'"inputs":{"record":' + body + b"}}"
        )
    result = client.post(path, content=body, headers=JSON)
    assert_private(result, 422)
    assert "duplicate" in result.json()["detail"][0]["msg"].lower()


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_json_numbers_must_be_finite_before_validation(value):
    result = client.post("/gpa", content='{"target":' + value + "}", headers=JSON)
    assert_private(result, 422)
    assert "JSON" in result.json()["detail"][0]["msg"]


def test_cli_rejects_duplicate_fields_and_empty_nonobject_payloads(tmp_path):
    from packages.planner.import_limits import read_request

    path = tmp_path / "inputs.json"
    path.write_text('{"record":{"private-note":false,"private-note":true}}')
    with pytest.raises(ValueError, match="(?i)duplicate") as rejected:
        read_request(path, 1024)
    assert "private-note" not in str(rejected.value)
    path.write_text("[]")
    with pytest.raises(TypeError, match="request object"):
        read_request(path, 1024)
    with pytest.raises(ValueError, match="limit"):
        read_request(path, 1)
    path.write_text('{"target": NaN}')
    with pytest.raises(ValueError, match="JSON"):
        read_request(path, 1024)


def test_similar_names_in_distinct_rows_and_ordinary_repeated_values_remain_legal():
    rows = [
        {
            "id": code,
            "course": code,
            "term": "Fall 2026",
            "credits": 3,
            "grade": "B",
            "evidence": 'Private label with JSON punctuation such as "grade": and { or }.',
        }
        for code in ("CS3305", "CS3503")
    ]
    result = client.post("/gpa", json={"attempts": rows, "target": 3})
    assert_private(result, 200)
    assert result.json()["posted"]["institutional"]["quality_points"] == 18


@pytest.mark.parametrize(
    "settings",
    [
        {"pins": {"CS3305": "Spring 2027", "cs 3305": "Fall 2027"}},
        {"grades": {"CS3305": "B", "CS 3305": "D"}},
        {"standing": {"Summer2027": "probation", "Summer 2027": "good"}},
        {"caps": {"Fall2027": 9, "Fall 2027": 12}},
        {
            "requested": ["CS 4850"],
            "requested_after": {"CS4850": "Spring 2027", "CS 4850": "Fall 2027"},
        },
        {"pins": {"CS3305": "Spring 2027"}, "section_locks": {"CS3305": "A", "CS 3305": "B"}},
    ],
)
def test_normalizing_course_and_term_labels_cannot_overwrite_a_student_choice(settings):
    response = client.post(
        "/plans", json={"record": {}, "settings": {"time_limit": 0.002, **settings}}
    )
    assert_private(response, 422)
    assert "duplicate" in response.text.lower()


@pytest.mark.parametrize(
    "payload",
    [
        {
            "record": {
                "attempts": [
                    {
                        "id": "a",
                        "course": "CS 3305",
                        "term": "Fall 2026",
                        "credits": 3,
                        "grade": "C",
                    }
                ],
                "allocation_pins": {"a": "free", "a ": "major.CS3305"},
            }
        },
        {
            "record": {},
            "snapshot": {
                "snapshot_date": "2026-12-17",
                "source": "Synthetic",
                "sections": [
                    {
                        "course": "CSE 1321",
                        "term": "Fall 2027",
                        "crn": "a",
                        "status": "open",
                        "delivery": "asynchronous",
                        "links": {"CSE1321L": ["b"], "CSE 1321L": ["c"]},
                    }
                ],
            },
        },
    ],
)
def test_ambiguous_requirement_pins_and_linked_crns_are_rejected_in_full_plan_requests(payload):
    response = client.post("/plans", json=payload | {"settings": {"time_limit": 0.002}})
    assert_private(response, 422)
    assert "duplicate" in response.text.lower()


@pytest.mark.parametrize(
    "settings",
    [
        {"caps": {"Fall 2027": False}},
        {"hard_start": 1},
        {"waitlist": "yes"},
        {"time_limit": True},
        {"travel": {"hard": "false"}},
        {"allow_unknown": "true"},
    ],
)
def test_constraint_switches_are_distinct_from_numeric_limits(settings):
    from pydantic import ValidationError

    from packages.planner.scenario import PlanSettings

    with pytest.raises(ValidationError):
        PlanSettings.model_validate(settings)


@pytest.mark.parametrize(
    "values",
    [
        {"target": True},
        {
            "attempts": [
                {
                    "id": "a",
                    "course": "CS 3305",
                    "term": "Fall 2026",
                    "origin": "transfer",
                    "credits": 3,
                    "grade": "B",
                    "accepted": "yes",
                }
            ]
        },
        {
            "attempts": [
                {
                    "id": "a",
                    "course": "CS 3305",
                    "term": "Fall 2026",
                    "credits": 3,
                    "grade": "B",
                    "renewal": 1,
                }
            ]
        },
    ],
)
def test_numbers_or_strings_cannot_implicitly_approve_credit_or_gpa_changes(values):
    assert_private(client.post("/gpa", json=values), 422)
