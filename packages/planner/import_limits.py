"""Size limits apply to the whole JSON file, including a saved plan's baseline."""

import json
from pathlib import Path

REQUEST_BYTES = 2_000_000
PLAN_FILE_BYTES = 12_000_000


def read_request(path: Path, limit: int) -> dict:
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Request exceeds the limit of {limit} bytes")
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid JSON request") from error
    if not isinstance(payload, dict):
        raise TypeError("Provide a request object")
    return payload
