"""An inventory URL survives lost, outdated, or mismatched local evidence."""

import json
import shutil

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from fixtures.transcripts import passing_record
from packages.planner import catalog as books
from packages.planner.catalog import CURRENT, EDITIONS, YEARS, catalog
from packages.planner.enrollment import enrollment_check
from scripts.registration_report import report as registration_report


@pytest.fixture
def archive(tmp_path, monkeypatch):
    base = tmp_path / "data"
    shutil.copytree(books.DATA, base)
    monkeypatch.setattr(books, "DATA", base)
    catalog.cache_clear()
    books.policy_sources.cache_clear()
    try:
        yield base
    finally:
        catalog.cache_clear()
        books.policy_sources.cache_clear()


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
    posted = client.post("/gpa", json={**record, "attempts": [attempt]})
    assert posted.status_code == 200
    assert posted.json()["posted"]["institutional"]["quality_points"] == 6
    assert not posted.json()["posted"].get("credit_review")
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


@pytest.mark.parametrize("damage", ["degree", "facts", "both"])
@pytest.mark.parametrize("action", ["audit", "plans", "compare", "gpa", "enrollment"])
def test_loss_of_the_current_degree_does_not_erase_current_policies(archive, damage, action):
    if damage != "facts":
        (archive / "catalogs" / CURRENT / "degree.json").unlink()
    if damage != "degree":
        (archive / "sources" / "editions" / f"{CURRENT}.json").unlink()

    client = TestClient(app, raise_server_exceptions=False)
    year = "2025-2026"
    record = passing_record(year)
    inventory = client.get("/catalogs").json()
    assert all(row["available"] for row in inventory[:-1])
    assert not inventory[-1]["available"]
    if action == "gpa":
        # The current exclusion still applies to the two calculus grades and
        # the matching physics pairs, even on the oldest transcript.
        credits = {
            "MATH 1179": 4,
            "MATH 1190": 4,
            "PHYS 1111": 3,
            "PHYS 1111L": 1,
            "PHYS 2211": 3,
            "PHYS 2211L": 1,
        }
        rows = [
            {"id": str(i), "course": code, "term": "Fall 2026", "credits": c, "grade": "B"}
            for i, (code, c) in enumerate(credits.items())
        ]
        result = client.post("/gpa", json={"year": YEARS[0], "attempts": rows})
        assert result.status_code == 200, result.text[:180]
        posted = result.json()["posted"]
        assert posted["earned_hours"] == posted["qualifying_hours"] == 8
        assert posted["institutional"]["hours"] == 16
        assert posted["institutional"]["display"] == "3.00"
        return
    if action == "enrollment":
        proof = enrollment_check("MATH 1179", "Spring 2030", record.attempts, [])
        assert proof.qualified and proof.advising_caution
        return
    if action == "audit":
        result = client.post("/audit", json=record.model_dump(mode="json"))
        assert result.status_code == 200, result.text[:180]
        posted = result.json()["posted"]
        assert posted["validated"] and posted["complete"] and posted["applied"] == 120
        return
    if action == "plans":
        record.attempts = [a for a in record.attempts if a.course != "CS 4850"]
        req = {
            "record": record.model_dump(mode="json"),
            "settings": {"start": "Fall 2030", "terms": 1},
        }
        result = client.post("/plans", json=req)
        assert result.status_code == 200, result.text[:180]
        assert result.json()["validated"] and result.json()["finish"] == "Fall 2030"
        return

    result = client.post(
        "/compare", json={"record": record.model_dump(mode="json"), "pair": [year, CURRENT]}
    )
    assert result.status_code == 200, result.text[:180]
    comparison = result.json()
    assert comparison["difference"] is None and comparison["current"] == year
    assert all(row["delta"] is not None for row in comparison["rows"][:-1])
    assert comparison["rows"][-2]["applied"] == 120
    assert comparison["rows"][-1]["applied"] is None and comparison["rows"][-1]["questions"]


@pytest.mark.parametrize(
    "corruption", ["missing", "partial", "unreadable", "self_exclusion", "wrong_year", "duplicate"]
)
def test_unusable_policy_evidence_cannot_award_credit_or_disclose_private_paths(
    archive, corruption
):
    path = archive / "sources" / "policy.json"
    sources = json.loads(path.read_text())
    item = next(s for s in sources if s.get("exclusions"))
    if corruption == "missing":
        path.unlink()
    elif corruption == "unreadable":
        path.write_text("{")
    else:
        if corruption == "partial":
            item["review_state"] = "partial"
        if corruption == "self_exclusion":
            item["exclusions"] = [["MATH 1179", "MATH 1179"]]
        if corruption == "wrong_year":
            item["edition"] = YEARS[0]
        if corruption == "duplicate":
            sources.append(item)
        path.write_text(json.dumps(sources))
    result = TestClient(app, raise_server_exceptions=False).post("/gpa", json={"attempts": []})
    assert result.status_code == 422
    assert "policy evidence" in result.text and str(archive) not in result.text


@pytest.mark.parametrize("limit", ["cautions", "exclusions"])
def test_publication_detects_diverging_credit_rules_or_guidance(archive, limit):
    path = archive / "sources" / "policy.json"
    sources = json.loads(path.read_text())
    item = next(s for s in sources if s.get(limit))
    item[limit].pop()
    path.write_text(json.dumps(sources))
    with pytest.raises(ValueError, match="credit exclusions"):
        registration_report()
