from fastapi.testclient import TestClient

from apps.api.main import app
from fixtures.transcripts import passing_record
from packages.planner.comparison import CatalogComparison, compare_catalogs
from packages.planner.history import Timeline


def test_frozen_timeline_and_fallback_path():
    req = CatalogComparison(
        record=passing_record("2025-2026", "ai"),
        timeline=Timeline(attended=["Fall 2024", "Summer 2026"], complete=False),
        pair=("2025-2026", "2026-2027"),
    )
    before = req.model_dump()
    result = compare_catalogs(req)
    assert before == req.model_dump()
    assert len(result.rows) == 11
    assert result.rows[-2].applied == 120 and result.rows[-2].delta == 0
    assert result.rows[-1].delta == -15
    assert result.rows[0].branch is None and result.rows[0].applied is None
    assert result.difference and result.difference.before == "2025-2026"
    assert any("AI 3642" in q for q in result.rows[-1].questions)
    req.general_if_missing = True
    fallback = compare_catalogs(req)
    assert fallback.rows[0].alternate and fallback.rows[0].branch == "general"
    assert fallback.rows[0].applied is not None


def test_compare_endpoint_does_not_switch_the_current_record():
    client = TestClient(app)
    request = {
        "record": {"year": "2024-2025", "as_of": "Spring 2027"},
        "timeline": {"attended": ["Fall 2024", "Summer 2026", "Spring 2027"], "complete": True},
        "pair": ["2019-2020", "2020-2021"],
    }
    response = client.post("/compare", json=request)
    assert response.status_code == 200
    value = response.json()
    assert value["current"] == "2024-2025"
    assert value["rows"][3]["eligibility"]["label"] == "Hypothetical only"
    assert value["rows"][8]["eligibility"]["label"] == "Current record"
    assert value["rows"][9]["eligibility"]["label"] == "Potentially eligible"
    assert response.headers["cache-control"] == "no-store"
    assert client.post("/compare", json={**request, "pair": ["../", "bad"]}).status_code == 422
