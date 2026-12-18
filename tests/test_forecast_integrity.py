"""An unchanged version must identify the exact evidence used by a solve."""

import json
import shutil

import pytest

from fixtures.transcripts import passing_record
from packages.planner import offerings
from packages.planner.catalog import DATA
from packages.planner.offerings import availability, forecast_courses, version
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import Section, SectionSnapshot
from packages.planner.solve import solve_plan

COURSE = "CS 4850"
TERM = "Summer 2027"


@pytest.fixture
def local(tmp_path, monkeypatch):
    for folder in ("offerings", "sources"):
        (tmp_path / folder).mkdir()
    for path in ("sources/forecast.json", "offerings/forecast.json", "offerings/2026-12-17.csv"):
        shutil.copy(DATA / path, tmp_path / path)
    monkeypatch.setattr(offerings, "DATA", tmp_path)
    offerings._forecast.cache_clear()
    try:
        yield tmp_path
    finally:
        offerings._forecast.cache_clear()


@pytest.mark.parametrize(
    "problem",
    [
        "missing",
        "truncated",
        "changed_csv",
        "changed_index",
        "changed_legend",
        "changed_date",
        "wrong_school",
        "changed_source",
        "invalid_timestamp",
        "missing_index",
        "changed_coverage",
    ],
)
def test_missing_or_stale_forecasts_cannot_claim_or_deny_an_offering(local, problem):
    csv = local / "offerings/2026-12-17.csv"
    compiled = local / "offerings/forecast.json"
    source = local / "sources/forecast.json"
    index = json.loads(compiled.read_bytes())
    facts = json.loads(source.read_bytes())
    if problem == "missing":
        csv.unlink()
    if problem == "truncated":
        csv.write_bytes(csv.read_bytes()[:300])
    if problem == "changed_csv":
        text = csv.read_text().replace("CS 4850,,F,F,-,", "CS 4850,,F,F,F,")
        assert text != csv.read_text()
        csv.write_text(text)
    if problem == "changed_index":
        index["formats"]["F"] = "asynchronous"
    if problem == "changed_coverage":
        index["complete"]["CS"].remove(TERM)
    if problem == "changed_legend":
        facts["legend"]["F"] = "asynchronous"
    if problem == "changed_date":
        index["snapshot_date"] = "2027-06-01"
    if problem == "changed_source":
        facts["content_hash"] = "1" * 64
    if problem == "wrong_school":
        facts["url"] = "https://example.org/"
    if problem == "invalid_timestamp":
        facts["retrieved_at"] = "2026-12-17"
    if problem == "missing_index":
        compiled.unlink()
    else:
        compiled.write_text(json.dumps(index, indent=2) + "\n")
    source.write_text(json.dumps(facts, indent=2) + "\n")

    assert version() == "unavailable"
    assert forecast_courses() == set()
    for t in (TERM, "Spring 2027"):
        result = availability(COURSE, t)
        assert result.state == "unknown" and not result.complete and not result.formats
        assert not result.snapshot_date and "forecast" in result.detail.lower()
        assert str(local) not in result.detail


def test_only_the_missing_evidence_is_withheld(local):
    (local / "offerings/forecast.json").unlink()
    record = passing_record("2022-2023")
    record.attempts = [a for a in record.attempts if a.course != COURSE]
    req = PlanRequest(record=record, settings={"start": TERM, "terms": 1})
    plan = solve_plan(req, repairs=False)
    assert plan.validated and plan.finish == TERM and not plan.complete_weeks
    assert plan.assignments[0].offering.state == "unknown"
    assert plan.version.forecast == "unavailable"
    assert "forecast" in " ".join(plan.limits).lower()
    req.settings.allow_unknown = False
    blocked = solve_plan(req, repairs=False)
    assert blocked.status == "incomplete"
    req.snapshot = SectionSnapshot(
        source="Synthetic public schedule",
        snapshot_date="2027-04-01",
        synthetic=True,
        sections=[
            Section(course=COURSE, term=TERM, crn="CAP", status="open", delivery="asynchronous")
        ],
    )
    req.settings.strict_terms = [TERM]
    known = solve_plan(req, repairs=False)
    assert known.validated and known.complete_weeks == [TERM]
    assert known.assignments[0].crn == "CAP"
    assert known.assignments[0].offering.state == "scheduled"


def test_unchanged_forecast_still_excludes_the_summer_capstone(local):
    assert len(version()) == 64
    assert availability(COURSE, TERM).state == "not_expected"
    assert availability(COURSE, "Spring 2027").formats == ["in_person"]
