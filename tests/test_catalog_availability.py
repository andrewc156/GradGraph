"""An inventory URL survives lost, outdated, or mismatched local evidence."""

import json
import shutil

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from packages.planner import catalog as books
from packages.planner.catalog import CURRENT, EDITIONS, YEARS, catalog


@pytest.fixture
def archive(tmp_path, monkeypatch):
    base = tmp_path / "data"
    shutil.copytree(books.DATA, base)
    monkeypatch.setattr(books, "DATA", base)
    catalog.cache_clear()
    try:
        yield base
    finally:
        catalog.cache_clear()


def change(base, kind):
    year = YEARS[0]
    path = base / "catalogs" / year / "degree.json"
    facts = base / "sources" / "editions" / f"{year}.json"
    if kind == "missing":
        path.unlink()
    if kind == "missing_source":
        facts.unlink()
    if kind == "unreadable":
        path.write_text("{")
    if kind == "wrong_year":
        shutil.copyfile(base / "catalogs" / CURRENT / "degree.json", path)
    if kind == "stale":
        raw = json.loads(facts.read_text())
        raw["notes"].append("A newly identified conflict")
        facts.write_text(json.dumps(raw))
    if kind == "changed_grade":
        raw = json.loads(path.read_text())
        row = next(rule for rule in raw["rules"] if rule["id"] == "major.CS4850")
        assert row["grade"] == "C"
        row["grade"] = "D"
        path.write_text(json.dumps(raw))


@pytest.mark.parametrize(
    "kind", ["missing", "missing_source", "unreadable", "wrong_year", "stale", "changed_grade"]
)
def test_unusable_edition_is_listed_without_an_audit_or_server_error(archive, kind):
    change(archive, kind)
    client = TestClient(app, raise_server_exceptions=False)
    year = YEARS[0]
    inventory = client.get("/catalogs")
    assert inventory.status_code == 200
    absent, *others = inventory.json()
    assert not absent["available"] and not absent["version"] and not absent["coverage"]
    assert absent["url"] == EDITIONS[year]["bs_cs_url"]
    assert absent["notes"] and "catalog" in absent["notes"][0].lower()
    assert all(row["available"] for row in others)
    assert client.get(f"/catalogs/{year}").status_code == 404
    record = {"year": year, "attempts": []}
    assert client.post("/gpa", json=record).status_code == 200  # No progression check needed.
    attempt = {
        "id": "planned",
        "term": "Spring 2027",
        "course": "CSE 1321",
        "credits": 3,
        "grade": "C",
    }
    for route, payload in [
        ("/audit", record),
        ("/plans", {"record": record}),
        ("/gpa", {**record, "projected": [attempt]}),
    ]:
        refusal = client.post(route, json=payload)
        assert refusal.status_code == 422, (route, refusal.text[:150])
        assert year in refusal.text and str(archive) not in refusal.text


def test_comparison_skips_missing_rule_files_and_does_not_change_its_baseline(archive):
    change(archive, "changed_grade")
    year = YEARS[0]
    result = TestClient(app).post(
        "/compare", json={"record": {"year": year}, "pair": [year, CURRENT]}
    )
    assert result.status_code == 200
    data = result.json()
    assert data["current"] == year and data["difference"] is None
    assert not data["rows"][0]["version"] and data["rows"][0]["questions"]
    assert data["rows"][-1]["applied"] == 0
    assert all(row["delta"] is None for row in data["rows"])


def test_public_schema_requires_no_third_party_documentation_scripts():
    client = TestClient(app)
    assert "/plans" in client.get("/openapi.json").json()["paths"]
    for endpoint in ["/docs", "/redoc"]:
        assert client.get(endpoint).status_code == 404
