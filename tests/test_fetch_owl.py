"""Observable behavior of the shared Owl Express request budget, with no live network."""

import csv
import itertools
import json
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from email.utils import format_datetime
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from scripts import fetch_owl as owl

TERM = "202608"
PAGE = b"""<title>Detailed Course Information</title>
<div class="staticheaders">Fall Semester 2026<br></div>
<div class="pagebodydiv">No course to display</div>"""


@pytest.fixture
def clock(monkeypatch):
    state = SimpleNamespace(now=1_800_000_000.0)

    def sleep(seconds):
        state.now += seconds

    monkeypatch.setattr(owl, "time", SimpleNamespace(time=lambda: state.now, sleep=sleep))
    return state


def test_workers_share_retry_deadlines_and_exact_cache_hits(tmp_path, clock):
    starts = []

    def transport(req):
        starts.append(clock.now)
        if len(starts) == 1:
            return httpx.Response(429, headers={"Retry-After": "9"})
        if len(starts) == 2:
            raise httpx.ReadTimeout("synthetic")
        if len(starts) == 3:
            return httpx.Response(503)
        return httpx.Response(200, content=PAGE)

    def worker(course):
        with httpx.Client(transport=httpx.MockTransport(transport)) as client:
            return owl.fetch(client, tmp_path, TERM, course)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(worker, ["CS 3305", "CS 3305", "CS 3410"]))
    assert sorted(outcomes) == ["cached", "unavailable", "unavailable"]
    assert [t - starts[0] for t in starts] == [0, 9, 21, 45, 47]
    cached = {p: p.read_bytes() for p in tmp_path.glob("owl-*")}
    assert len(cached) == 6
    assert worker("CS 3410") == "cached" and len(starts) == 5
    assert all(p.read_bytes() == v for p, v in cached.items())
    assert [
        json.loads(row)["status"]
        for row in (tmp_path / ".owl-requests.jsonl").read_text().splitlines()
    ] == [429, 0, 503, 200, 200]


def _capture_in_process(folder, course):
    stamps = []

    def transport(request):
        stamps.append(time.time())
        time.sleep(0.05)
        response = httpx.Response(200, content=PAGE)
        stamps.append(time.time())
        return response

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        assert owl.fetch(client, folder, TERM, course) == "unavailable"
    return stamps


def test_two_processes_wait_after_the_response_and_reuse_both_pages(tmp_path):
    context = get_context("spawn")
    ready = context.Barrier(2, timeout=30)
    courses = ("CS 3305", "CS 3410")
    with ProcessPoolExecutor(max_workers=2, mp_context=context, initializer=ready.wait) as pool:
        first, second = sorted(pool.map(_capture_in_process, [tmp_path, tmp_path], courses))
    assert second[0] - first[1] >= 0.5
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: pytest.fail("Unexpected request"))
    ) as client:
        for course in courses:
            assert owl.fetch(client, tmp_path, TERM, course) == "cached"
    assert len((tmp_path / ".owl-requests.jsonl").read_text().splitlines()) == 2
    owl.check_cache(tmp_path, [(TERM, course) for course in courses])


@pytest.mark.parametrize(
    "headers,expected",
    [
        ({"Retry-After": "905"}, 905),
        ({"Retry-After": "905.25"}, 905.25),
        ({"RateLimit-Remaining": "1", "RateLimit-Reset": "8.25"}, 8.25),
        ({"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1800000008.25"}, 8.25),
        (
            {
                "Retry-After": format_datetime(
                    datetime.fromtimestamp(1_800_000_700, UTC), usegmt=True
                )
            },
            700,
        ),
        ({"RateLimit-Remaining": "0", "RateLimit-Reset": "70"}, 70),
        ({"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1800000820"}, 820),
        ({"RateLimit-Remaining": "2", "RateLimit-Reset": "60"}, 30),
        ({"Retry-After": "bad"}, 0),
    ],
)
def test_server_deadlines_outlive_local_backoff(headers, expected):
    assert owl.server_delay(httpx.Headers(headers), 1_800_000_000) == expected


def test_quota_on_success_applies_to_a_second_client_and_the_next_process(tmp_path, clock):
    starts = []

    def transport(request):
        starts.append(clock.now)
        return httpx.Response(200, headers={"Retry-After": "400"}, content=PAGE)

    for code in ["CS 3305", "CS 3410"]:
        with httpx.Client(transport=httpx.MockTransport(transport)) as client:
            assert owl.fetch(client, tmp_path, TERM, code) == "unavailable"
    assert starts[1] - starts[0] == 400
    requests = [(TERM, "CS 3305"), (TERM, "CS 3410")]
    owl.check_cache(tmp_path, requests)
    with pytest.raises(FileNotFoundError):
        owl.check_cache(tmp_path, [*requests, (TERM, "CS 3503")])
    log = tmp_path / ".owl-requests.jsonl"
    a, b = map(json.loads, log.read_text().splitlines())
    b["start"] -= 1
    log.write_text(json.dumps(a) + "\n" + json.dumps(b) + "\n")
    with pytest.raises(ValueError, match="deadline"):
        owl.check_cache(tmp_path, requests)


def test_exhausted_budget_resumes_without_accepting_an_error_page(tmp_path, clock):
    starts = []

    def transport(request):
        starts.append(clock.now)
        return (
            httpx.Response(503, content=PAGE)
            if len(starts) <= 8
            else httpx.Response(200, content=PAGE)
        )

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        with pytest.raises(RuntimeError, match="Retry limit"):
            owl.fetch(client, tmp_path, TERM, "CS 3305")
        assert not list(tmp_path.glob("*.html"))
        assert owl.fetch(client, tmp_path, TERM, "CS 3305") == "unavailable"
    assert [b - a for a, b in itertools.pairwise(starts)] == [6, 12, 24, 48, 96, 192, 300, 300]


@pytest.mark.parametrize("status", [200, 301, 403, 404])
def test_access_pages_and_redirects_do_not_replace_public_evidence(tmp_path, clock, status):
    sends = []

    def transport(request):
        sends.append(request.url)
        return httpx.Response(
            status, content=b"Please sign in", headers={"Location": "https://example.com/"}
        )

    with (
        httpx.Client(transport=httpx.MockTransport(transport)) as client,
        pytest.raises(ValueError),
    ):
        owl.fetch(client, tmp_path, TERM, "CS 3305")
    assert len(sends) == 1 and not list(tmp_path.glob("owl-*"))


def test_restart_after_partial_sidecars_and_corrupt_cache_keeps_original_bytes(
    tmp_path, clock, monkeypatch
):
    sends = []

    def transport(request):
        sends.append(request.url)
        return httpx.Response(200, content=PAGE)

    write = owl.write

    def interrupt(path, data):
        if path.suffix == ".txt":
            raise InterruptedError()
        write(path, data)

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        monkeypatch.setattr(owl, "write", interrupt)
        with pytest.raises(InterruptedError):
            owl.fetch(client, tmp_path, TERM, "CS 3305")
        monkeypatch.setattr(owl, "write", write)
        assert owl.fetch(client, tmp_path, TERM, "CS 3305") == "unavailable"
        (page,) = tmp_path.glob("*.html")
        assert page.read_bytes() == PAGE
        page.write_bytes(b"changed")
        with pytest.raises(ValueError):
            owl.fetch(client, tmp_path, TERM, "CS 3305")
        assert page.read_bytes() == b"changed"
        assert len(sends) == 1


def test_absolute_retry_deadline_uses_the_server_clock_if_behind():
    headers = httpx.Headers(
        {
            "Date": "Fri, 18 Dec 2026 20:00:00 GMT",
            "Retry-After": "Fri, 18 Dec 2026 20:05:00 GMT",
        }
    )
    assert owl.server_delay(headers, datetime(2026, 12, 18, 20, 3, tzinfo=UTC).timestamp()) == 300


def test_the_two_queues_cover_every_edition_semester_and_registration_control():
    fall = set(owl.targets("fall"))
    later = set(owl.targets("later"))
    assert set(owl.cases()) | set(owl.missing_cases()) | set(owl.reference_cases()) <= later
    assert len(fall | later) == 4338
    for year in owl.YEARS:
        first, spring, summer = owl.academic_terms(year)
        for code in owl.catalog(year).courses:
            assert (first, code) in fall
            assert {(spring, code), (summer, code)} <= later


def test_recorded_owl_timing_across_both_workers():
    capture = Path(__file__).resolve().parents[1] / "docs/benchmarks/owl.csv"
    with capture.open(newline="") as file:
        events = list(csv.DictReader(file))

    queues = {name: set(owl.targets(name)) for name in ("fall", "later")}
    additional = {"CHEM 1211K", "FL 1001", "JPN 1001", "MATH 1501", "PHYS 1211K", "PHYS 2211K"}
    linked = set(itertools.product(owl.academic_terms("2026-2027"), additional))
    assert linked <= queues["later"]
    assert linked == {
        (e["term"], e["course"])
        for e in events
        if e["worker"] == "fall" and (e["term"], e["course"]) not in queues["fall"]
    }
    queues["fall"].update(linked)
    assert len(events) == len({(e["term"], e["course"]) for e in events}) == 2995
    for e in events:
        assert (e["term"], e["course"]) in queues[e["worker"]]
        assert e["status"] == "200" and e["throttled"] in {"false", ""}
        start, deadline = Decimal(e["start"]), Decimal(e["next"])
        if e["finished"]:
            finish = Decimal(e["finished"])
            assert start <= finish and deadline >= finish + Decimal(e["interval"])
        else:
            assert not e["interval"] and deadline >= start + 3

    waits, handoffs = [], []
    for previous, current in itertools.pairwise(events):
        start = Decimal(current["start"])
        assert start >= Decimal(previous["next"])
        if current["interval"] == "0.5":
            gap = start - Decimal(previous["finished"])
            waits.append(gap)
            if previous["interval"] == "0.5" and current["worker"] != previous["worker"]:
                handoffs.append(gap)

    assert len(waits) == 2222 and min(waits) >= Decimal("0.50007")
    assert len(handoffs) == 381 and min(handoffs) >= Decimal("0.50020")


def test_resume_after_three_second_worker_respects_old_reservation_and_response_time(
    tmp_path, clock, capsys
):
    log = tmp_path / ".owl-requests.jsonl"
    legacy = {"start": clock.now, "next": clock.now + 3, "status": 200, "url": "prior"}
    log.write_text(json.dumps(legacy) + "\n")
    (tmp_path / ".owl-next").write_text(str(legacy["next"]))
    starts = []

    def transport(request):
        starts.append(clock.now)
        clock.now += 0.75
        return httpx.Response(200, content=PAGE)

    requests = [(TERM, "CS 3305"), (TERM, "CS 3410")]
    for term, code in requests:
        with httpx.Client(transport=httpx.MockTransport(transport)) as client:
            assert owl.fetch(client, tmp_path, term, code) == "unavailable"
    assert [t - legacy["start"] for t in starts] == [3, 4.25]
    events = [json.loads(line) for line in log.read_text().splitlines()]
    assert events[0] == legacy
    assert all(e["interval"] == 0.5 and e["next"] == e["finished"] + 0.5 for e in events[1:])
    owl.check_cache(tmp_path, requests)
    summary = capsys.readouterr().out
    assert "3 recorded attempts. Shared minimum 0.5s." in summary
    assert "Measured waits after a response · 1. Shortest wait 0.5000s." in summary
    events[-1]["next"] = events[-1]["start"] + 0.5
    log.write_text("".join(json.dumps(e) + "\n" for e in events))
    with pytest.raises(ValueError, match="deadline"):
        owl.check_cache(tmp_path, requests)


@pytest.mark.parametrize(
    "status,headers,wait",
    [
        (429, {}, 6),
        (503, {"Retry-After": "17"}, 17),
        (200, {"Retry-After": "12"}, 12),
        (200, {"Retry-After": "12.5"}, 12.5),
        (200, {"RateLimit-Remaining": "0", "RateLimit-Reset": "1"}, 2),
        (200, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "70"}, 70),
    ],
)
def test_live_throttle_changes_the_floor_for_retries_other_workers_and_restarts(
    tmp_path, clock, status, headers, wait
):
    starts = []

    def transport(request):
        starts.append(clock.now)
        if len(starts) == 2:
            return httpx.Response(status, content=PAGE, headers=headers)
        return httpx.Response(200, content=PAGE)

    assert owl.minimum_interval(tmp_path) == 0.5
    for course in ("CS 3305", "CS 3410", "CS 3502", "CS 3503"):
        with httpx.Client(transport=httpx.MockTransport(transport)) as client:
            assert owl.fetch(client, tmp_path, TERM, course) == "unavailable"
    assert owl.minimum_interval(tmp_path) == 2
    assert [b - a for a, b in itertools.pairwise(starts)] == [0.5, wait] + [2] * (len(starts) - 3)
    owl.check_cache(tmp_path, [(TERM, "CS 3305")])
    log = tmp_path / ".owl-requests.jsonl"
    events = [json.loads(line) for line in log.read_text().splitlines()]
    events[-1].update(interval=0.5, throttled=False, next=events[-1]["finished"] + 0.5)
    log.write_text("".join(json.dumps(e) + "\n" for e in events))
    with pytest.raises(ValueError, match="deadline"):
        owl.check_cache(tmp_path, [])
