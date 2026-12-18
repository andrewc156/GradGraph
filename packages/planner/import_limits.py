"""Size limits apply to the whole JSON file, including a saved plan's baseline."""

import json
from pathlib import Path
from typing import NoReturn

REQUEST_BYTES = 2_000_000
PLAN_FILE_BYTES = 12_000_000


def _object(pairs: list[tuple[str, object]]) -> dict:
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("Duplicate JSON field. Supply each field only once.")
    return values


def _invalid_number(_: str) -> NoReturn:
    raise ValueError("Invalid JSON number. Enter a finite value.")


def decode_json(raw: bytes | str):
    """Decode at the first boundary, before a repeated field can erase its predecessor."""
    try:
        return json.loads(raw, object_pairs_hook=_object, parse_constant=_invalid_number)
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as error:
        raise ValueError("Invalid JSON request") from error


def read_request(path: Path, limit: int) -> dict:
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Request exceeds the limit of {limit} bytes")
    payload = decode_json(raw)
    if not isinstance(payload, dict):
        raise TypeError("Provide a request object")
    return payload
