"""Serve the web client's requests entirely in the Python worker."""

import json

from pydantic import ValidationError

from packages.planner.__main__ import run
from packages.planner.catalog import YEARS, catalog
from packages.planner.directory import credit_directory
from packages.planner.enrollment import rulebook
from packages.planner.import_limits import PLAN_FILE_BYTES, REQUEST_BYTES, decode_json
from packages.planner.semester import compare_credits

COMMANDS = {
    "/plans": "plans",
    "/audit": "audit",
    "/restore": "restore",
    "/sections/import": "sections",
    "/compare": "compare",
    "/gpa": "gpa",
    "/explain": "explain",
}


def read(path):
    if path == "/catalogs":
        return run("catalogs", {})
    if path == "/registration":
        return rulebook().model_dump(mode="json")
    match path.split("/"):
        case ["", "catalogs", year] if year in YEARS:
            result = catalog(year)
        case ["", "catalogs", year, "credit-checks"] if year in YEARS:
            result = compare_credits(year)
        case ["", "course-credits", year] if year in YEARS:
            result = credit_directory(year)
        case _:
            raise ValueError("Unknown catalog request")
    return result.model_dump(mode="json") if result is not None else None


def request(path, body):
    if body is None:
        return read(path)
    if path not in COMMANDS:
        raise ValueError("Unknown planner request")
    limit = PLAN_FILE_BYTES if path == "/restore" else REQUEST_BYTES
    if len(body.encode()) > limit:
        raise ValueError(f"Request exceeds the limit of {limit} bytes")
    data = decode_json(body)
    if not isinstance(data, dict):
        raise TypeError("Provide a request object")
    return run(COMMANDS[path], data)


def dispatch(path, body):
    try:
        result = {"value": request(path, body)}
    except ValidationError as error:
        result = {"error": ". ".join(item["msg"] for item in error.errors()[:4])}
    except (ValueError, TypeError) as error:
        result = {"error": str(error)}
    return json.dumps(result, separators=(",", ":"), allow_nan=False)
