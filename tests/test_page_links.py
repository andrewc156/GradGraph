"""A page label and the link shown to the student must point to the same source page."""

import re

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from packages.planner.catalog import policy_sources
from scripts.coverage_report import report as coverage_report
from scripts.registration_report import report as registration_report


@pytest.mark.parametrize("report", [coverage_report, registration_report])
def test_each_published_pdf_location_opens_at_the_claimed_page(report):
    links = re.findall(r"\[([^][]*?PDF pp?\. (\d+)[^][]*)\]\((https://[^)]+)\)", report())
    assert len(links) > 20
    for locator, page, url in links:
        assert url.partition("#")[2] == "page=" + page, locator


def test_all_graph_course_links_include_the_specific_entry():
    book = TestClient(app).get("/registration").json()
    assert len(book["courses"]) >= 198
    for course in book["courses"].values():
        src = book["sources"][course["source_id"]]
        url = course["detail_url"]
        if src["format"] == "PDF":
            page = course["locator"].split("PDF p. ")[-1]
            assert page.isdecimal() and url == src["url"].partition("#")[0] + "#page=" + page
        else:
            assert url == src["url"]


def test_policy_links_are_stable_when_the_same_locator_is_applied_twice():
    for source in policy_sources():
        if source.format == "PDF":
            assert "#page=" in source.url
            assert source.located() == source
