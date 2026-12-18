"""Capture public Owl Express course details. This tool is separate from the offline app."""

import argparse
import hashlib
import json
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from itertools import chain, pairwise
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

from packages.planner.catalog import YEARS, catalog
from packages.planner.records import normalize_course
from packages.planner.semester import academic_terms, locator, term_for
from scripts.owl_evidence import (
    cases,
    course_detail,
    empty_result,
    missing_cases,
    read_detail,
    reference_cases,
)

INTERVAL = 0.5
THROTTLED_INTERVAL = 2.0
INITIAL_BACKOFF = 6.0
MAX_RETRIES = 7
TERMS = {term for year in YEARS for term in academic_terms(year)}


def seconds(value: str, now: float) -> float:
    if value.isascii() and value.isdecimal():
        return float(value)
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - now)
    except (ValueError, TypeError, OverflowError):
        return 0.0


def server_delay(headers: httpx.Headers, now: float) -> float:
    """Keep server deadlines even when they exceed the local exponential ceiling."""
    if stamp := headers.get("date"):
        try:
            # Account for a server clock behind the local clock on absolute deadlines.
            now = min(now, parsedate_to_datetime(stamp).timestamp())
        except (TypeError, ValueError, OverflowError):
            pass
    wait = max((seconds(v.strip(), now) for v in headers.get_list("retry-after")), default=0.0)
    for prefix in ("ratelimit-", "x-ratelimit-"):
        remaining = headers.get(prefix + "remaining", "").strip()
        reset = headers.get(prefix + "reset", "").strip()
        if not remaining.isdecimal():
            continue
        window = seconds(reset, now)
        if reset.isdecimal() and window >= 1_000_000_000:
            window = max(0, window - now)
        if not window and int(remaining) == 0:
            window = 60.0
        wait = max(wait, window / max(1, int(remaining)))
    return wait


def write(path: Path, data: bytes):
    temp = path.with_name(path.name + ".new")
    temp.write_bytes(data)
    temp.replace(path)


def save_capture(path: Path, url: str, raw: bytes, code: str, course: str):
    """Publish the HTML last. An interrupted publication can finish from the staged page."""
    if len(raw) > 5 * 1024**2:
        raise ValueError("Owl Express page exceeds the offline limit")
    term = term_for(code)
    if not empty_result(raw, term):
        course_detail(raw, course, term)
    pending = path.with_suffix(".captured")
    if not pending.exists():
        write(pending, raw)
    stamp = datetime.fromtimestamp(pending.stat().st_mtime, tz=UTC).isoformat()
    meta = {"url": url, "retrieved_at": stamp, "content_hash": hashlib.sha256(raw).hexdigest()}
    text = "\n".join(BeautifulSoup(raw, "html.parser").stripped_strings) + "\n"
    for sidecar, data in (
        (path.with_suffix(".meta"), json.dumps(meta) + "\n"),
        (path.with_suffix(".txt"), text),
    ):
        if not sidecar.exists():
            write(sidecar, data.encode())
        elif sidecar.read_bytes() != data.encode():
            raise ValueError(f"Preserve and review conflicting file {sidecar.name}")
    pending.replace(path)


def minimum_interval(folder: Path) -> float:
    """A throttle persists across both workers, retries and resumptions of this cache."""
    return THROTTLED_INTERVAL if (folder / ".owl-throttled").exists() else INTERVAL


def request(client: httpx.Client, folder: Path, url: str) -> bytes:
    """Caller holds the shared cache lock. Every HTTP attempt reserves a slot first."""
    state = folder / ".owl-next"
    for attempt in range(MAX_RETRIES + 1):
        if state.exists():
            deadline = float(state.read_text())
            while (delay := deadline - time.time()) > 0:
                time.sleep(delay)
        interval = minimum_interval(folder)
        start = time.time()
        write(state, str(start + interval).encode())
        try:
            response = client.get(url)
            status = response.status_code
            wait = server_delay(response.headers, time.time())
            throttled = status in {429, 503} or (wait > 0 and "retry-after" in response.headers)
            for header in ("ratelimit-remaining", "x-ratelimit-remaining"):
                remaining = response.headers.get(header, "").strip()
                if remaining.isdecimal() and int(remaining) == 0:
                    throttled = True
            if throttled and interval < THROTTLED_INTERVAL:
                write(folder / ".owl-throttled", str(start).encode())
                interval = THROTTLED_INTERVAL
                print("Server limit. Both workers now wait at least two seconds.", flush=True)
            transient = status in {408, 425, 429, 500, 502, 503, 504} or (
                status == 403 and wait > 0
            )
        except httpx.TransportError:
            status, wait, transient = 0, 0.0, True
        if transient:
            wait = max(wait, min(300.0, INITIAL_BACKOFF * 2**attempt))
        finished = time.time()
        deadline = finished + max(interval, wait)
        write(state, str(deadline).encode())
        with (folder / ".owl-requests.jsonl").open("a") as stream:
            print(
                json.dumps(
                    {
                        "url": url,
                        "start": start,
                        "finished": finished,
                        "status": status,
                        "interval": interval,
                        "throttled": interval == THROTTLED_INTERVAL,
                        "next": deadline,
                    }
                ),
                file=stream,
            )
        if transient:
            print(
                f"Retryable HTTP {status or 'transport failure'}. Both workers pause for {wait:g}s.",
                flush=True,
            )
            continue
        if status != 200:
            raise ValueError(f"HTTP {status} at {url}. The queue remains resumable.")
        return response.content
    raise RuntimeError(f"Retry limit reached for {url}. Resume with the same cache.")


def fetch(client: httpx.Client, folder: Path, code: str, course: str) -> str:
    """Serialize sends across processes, including the response that can change the next slot."""
    import fcntl

    if code not in TERMS or course != normalize_course(course):
        raise ValueError("Expected a catalog semester and canonical course code")
    key, url = locator(code, course)
    path = folder / (key.replace(".", "-") + ".html")
    # Completed captures are immutable. A second worker can read them during a retry.
    if path.exists():
        read_detail(folder, code, course)
        return "cached"
    with (folder / ".owl-lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists():
            read_detail(folder, code, course)
            return "cached"
        pending = path.with_suffix(".captured")
        if not pending.exists() and (
            path.with_suffix(".meta").exists() or path.with_suffix(".txt").exists()
        ):
            raise ValueError(f"Preserve and review incomplete cache for {key}")
        raw = pending.read_bytes() if pending.exists() else request(client, folder, url)
        save_capture(path, url, raw, code, course)
        read_detail(folder, code, course)
        return "unavailable" if b"No course to display" in raw else "captured"


def targets(part: str):
    for year in YEARS:
        terms = academic_terms(year)
        for course in sorted(catalog(year).courses):
            for term in terms[:1] if part == "fall" else terms[1:]:
                yield term, course
    if part == "later":
        yield from cases()
        yield from missing_cases()
        yield from reference_cases()


def check_cache(folder: Path, todo: list[tuple[str, str]]):
    """Verify both workers' shared timing history and check the requested files offline."""
    events = [
        json.loads(line) for line in (folder / ".owl-requests.jsonl").read_text().splitlines()
    ]
    floor = INTERVAL
    for event in events:
        if event.get("throttled") or event["status"] in {429, 503}:
            floor = THROTTLED_INTERVAL
        # Earlier logs recorded only the start and the shared three-second deadline.
        finished = event.get("finished", event["start"])
        interval = event.get("interval", 3.0)
        if not (
            finished >= event["start"]
            and interval >= floor
            and event["next"] >= finished + interval
        ):
            raise ValueError("Invalid shared request deadline")
    for previous, current in pairwise(events):
        if not current["start"] >= previous["next"]:
            raise ValueError("A request started before the shared deadline")
    waits = [
        cur["start"] - prev["finished"] for prev, cur in pairwise(events) if "finished" in prev
    ]
    print(f"{len(events)} recorded attempts. Shared minimum {minimum_interval(folder):g}s.")
    if waits:
        print(f"Measured waits after a response · {len(waits)}. Shortest wait {min(waits):.4f}s.")
    blanks = 0
    for code, course in todo:
        raw, _, _ = read_detail(folder, code, course)
        if empty_result(raw, term_for(code)):
            blanks += 1
        else:
            course_detail(raw, course, term_for(code))
    print(f"{len(todo)} dated responses verified, including {blanks} blank listings.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("part", choices=["fall", "later"])
    parser.add_argument(
        "--include",
        type=Path,
        help="Additional JSON pairs of semester code and course, checked first",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify shared timing and the selected queue without downloading",
    )
    args = parser.parse_args()
    extra = json.loads(args.include.read_bytes()) if args.include else []
    todo = list(dict.fromkeys(chain(map(tuple, extra), targets(args.part))))
    for code, course in todo:
        if code not in TERMS or course != normalize_course(course):
            parser.error("Expected a catalog semester and canonical course code")
    if args.check:
        check_cache(args.cache, todo)
        return
    args.cache.mkdir(parents=True, exist_ok=True)
    print(
        f"{len(todo)} unique requests in {args.part}. Shared minimum delay {minimum_interval(args.cache):g}s.",
        flush=True,
    )
    with httpx.Client(timeout=35, follow_redirects=False) as client:
        for i, (code, course) in enumerate(todo, 1):
            result = fetch(client, args.cache, code, course)
            print(i, datetime.now(UTC).isoformat(), code, course, result, flush=True)


if __name__ == "__main__":
    main()
