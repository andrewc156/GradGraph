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
