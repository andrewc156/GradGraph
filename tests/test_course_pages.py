"""Each additional course page stands on its own edition, original URL and review."""

import hashlib
import json

import pytest
from pydantic import ValidationError

from packages.planner.audit import AuditRequest, audit
from packages.planner.catalog import CURRENT, DATA, catalog
from packages.planner.course_pages import PageDirectory, load_pages, page_digest
from packages.planner.directory import (
    business_only,
    credit_citation,
    credit_issue,
    directed_study,
    stem_exclusion,
)
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.records import REPEATS, Attempt
from scripts.course_directory import verify_grants
from scripts.course_pages import compare, inspect
from scripts.registration_report import repeat_sources

YEAR = "2025-2026"
CODE = "AMST 3740"
NOTE = "Course may be repeated for credit provided the content differs entirely from the previous offering."


def fixture(
    tmp_path,
    note=NOTE,
    *,
    heading="2025-2026 Undergraduate Catalog",
    code=CODE,
    title="Synthetic topic",
    hours="3",
):
    page = (
        "Kennesaw State University\nSelect a Publication\n"
        "2026-2027 Undergraduate Catalog\n2025-2026 Undergraduate Catalog\n"
        + heading
        + "\nPublication Search\n"
        + code
        + ": "
        + title
        + "\n"
        + hours
        + " Credit Hours\n"
        + "Notes: "
        + note
        + "\nAdd to Portfolio\n"
    )
    path = tmp_path / "AMST3740.txt"
    path.write_text(page)
    meta = {
        "url": "https://catalog.kennesaw.edu/preview_course_nopop.php?catoid=79&coid=125808",
        "retrieved_at": "2026-08-27T01:00:00+00:00",
        "format": "rendered text",
        "content_hash": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    path.with_suffix(".meta").write_text(json.dumps(meta))
    return path


def make_directory(entries):
    return PageDirectory(edition=YEAR, entries=entries, digest=page_digest(entries))


def test_review_is_required_even_when_the_credit_and_note_match(tmp_path):
    path = fixture(tmp_path)
    row = inspect(path, YEAR, CODE)
    assert row.source.review_state == "partial"
    assert row.repeat(CODE) == REPEATS[YEAR][CODE]
    with pytest.raises(ValidationError):
        make_directory({CODE: row})
    row.source.review_state = "checked"
    book = make_directory({CODE: row})
    compare(tmp_path, book)
    fixture(tmp_path, hours="2-3")
    with pytest.raises(ValueError, match="original capture"):
        compare(tmp_path, book)
    path.write_text(path.read_text() + "X")
    with pytest.raises(ValueError, match="Digest mismatch"):
        inspect(path, YEAR, CODE)


@pytest.mark.parametrize(
    "fault",
    [
        {"heading": "2026-2027 Undergraduate Catalog"},
        {"heading": "2025-2026 Graduate Catalog"},
        {"code": "AMST 3750"},
        {"note": "No restrictions.\nCS 4400: Different class\n1-3 Credit Hours"},
        {"hours": "Undetermined"},
        {"note": "Other publication\f"},
    ],
)
def test_wrong_or_incomplete_page_fails(tmp_path, fault):
    with pytest.raises(ValueError):
        inspect(fixture(tmp_path, **fault), YEAR, CODE)


@pytest.mark.parametrize(
    "note",
    [
        "Cannot be repeated for credit.",
        NOTE + " Maximum of two offerings.",
        NOTE + " With permission only.",
        "May be repeated up to nine hours.",
        "May repeat under a different number.",
        "",
    ],
)
def test_uncertain_capped_or_negative_repeat_rules_never_grant_unlimited_credit(tmp_path, note):
    assert not inspect(fixture(tmp_path, note), YEAR, CODE).repeat_condition


@pytest.mark.parametrize(
    "failure", ["digest", "year", "source", "coid", "grade", "time", "duplicate", "menu", "hours"]
)
def test_public_directory_rejects_stale_and_misdirected_sources(failure):
    row = load_pages(YEAR).entries[CODE].model_copy(deep=True)
    rows = {CODE: row}
    src = row.source
    digest = page_digest(rows)
    if failure == "digest":
        row.title = "Changed"
    if failure == "year":
        src.edition = "2026-2027"
    if failure == "source":
        src.source_id = "course.AMST3741.2025-2026"
    if failure == "coid":
        src.url = src.url.replace("125808", "0")
    if failure == "menu":
        src.url = src.url.replace("catoid=79", "catoid=29")
    if failure == "grade":
        src.review_state = "partial"
    if failure == "time":
        src.retrieved_at = "2026-07-04"
    if failure == "hours":
        row.hours = [1, 1]
    if failure == "duplicate":
        twin = row.model_copy(deep=True)
        twin.source.locator = "AMST 3741 / course description"
        twin.source.source_id = "course.AMST3741.2025-2026"
        rows["AMST 3741"] = twin
    with pytest.raises(ValidationError):
        PageDirectory(
            edition=YEAR, entries=rows, digest=digest if failure == "digest" else page_digest(rows)
        )


def test_directed_course_restrictions_are_specific_to_the_attempt_year(tmp_path, monkeypatch):
    note = "This course may only be used in the Business Electives area of the BBA. Not allowed for STEM majors."
    entry = inspect(fixture(tmp_path, note, title="Directed Study", hours="1-3"), YEAR, CODE)
    entry.source.review_state = "checked"
    pages = make_directory({CODE: entry})
    monkeypatch.setattr(
        "packages.planner.directory.course_pages", lambda y: pages if y == YEAR else None
    )
    row = Attempt(id="one", term="Fall 2025", course=CODE, credits=2, grade="A")
    assert directed_study(row)
    assert business_only(row) == stem_exclusion(CODE, row.term) == entry.source.url
    source = credit_citation(row, catalog(CURRENT))
    assert (
        source.hours == [1, 2, 3] and source.non_stem_url == source.business_url == entry.source.url
    )
    row.term = "Fall 2016"
    assert not directed_study(row)
    assert not business_only(row)
    assert not stem_exclusion(CODE, row.term)


@pytest.mark.parametrize("first", [2016, 2025])
def test_documented_topics_follow_the_term_even_for_a_different_degree(first):
    year = f"{first}-{first + 1}"
    pages = load_pages(year)
    verify_grants(pages)
    a = Attempt(
        id="one",
        term=f"Fall {first}",
        course=CODE,
        credits=3,
        grade="C",
        repeatable=True,
        topic="Sports",
        evidence="Content confirmed",
    )
    b = a.model_copy(
        update={"id": "two", "term": f"Spring {first + 1}", "topic": "Music", "grade": "A"}
    )
    assert compute_gpa(GpaRequest(attempts=[a, b])).posted.institutional.display == "3.00"
    result = audit(AuditRequest(as_of="Fall 2026", attempts=[a, b]))
    assert result.posted.earned == 6 and result.posted.validated
    assert result.posted.applied == 5  # Only five free hours are available in this degree.
    source = credit_citation(a, catalog(CURRENT))
    assert (
        source.edition == year
        and source.url == pages.entries[CODE].source.url
        and source.hours == [3]
    )
    assert "Published hours are 3" in credit_issue(
        a.model_copy(update={"credits": 2}), catalog(CURRENT)
    )
    b.topic = " SPORTS "
    assert compute_gpa(GpaRequest(attempts=[a, b])).posted.earned_hours == 3
    with pytest.raises(ValidationError, match="repeatable credit"):
        Attempt.model_validate({**a.model_dump(), "credits": 2})


@pytest.mark.parametrize("year", [2016, 2025])
def test_open_hours_and_directed_study_come_from_individual_edition_pages(year):
    row = Attempt(id="arch", course="ARCH 1000", credits=2, term=f"Summer {year + 1}", grade="B")
    study = Attempt(id="it", course="IT 4400", credits=3, term=f"Spring {year + 1}", grade="B")
    topical = Attempt(id="sts", course="STS 4400", credits=3, term=f"Spring {year + 1}", grade="B")
    assert not directed_study(row) and directed_study(study)
    assert not directed_study(topical)
    sources = [credit_citation(a, catalog(CURRENT)) for a in (row, study, topical)]
    assert [s.hours for s in sources] == [[2], [1, 2, 3], [3]]
    assert all(s.edition == f"{year}-{year + 1}" for s in sources)
    assert all("preview_course_nopop.php" in s.url for s in sources)
    result = audit(AuditRequest(as_of="Fall 2026", attempts=[row, study]))
    assert result.posted.validated and result.posted.applied == 5
    assert any("§2.13" in note for note in result.posted.review)


def test_every_form_link_resolves_to_its_own_repeat_rule():
    urls = json.loads((DATA / "repeat_links.json").read_text())
    sources = repeat_sources()
    assert set(sources) == set(urls)
    for year, items in REPEATS.items():
        for code, rule in items.items():
            original = sources[rule.source_id]
            assert original.edition == year
            assert original.url.partition("#")[0] == urls[rule.source_id]
            if original.format == "rendered text":
                assert load_pages(year).entries[code].repeat(code) == rule


def test_staging_a_page_cannot_authorize_a_repeat_or_replace_an_existing_review(
    tmp_path, monkeypatch
):
    import sys

    from scripts.course_pages import main

    fixture(tmp_path)
    base = ["course_pages", YEAR, str(tmp_path)]
    candidate = tmp_path / "candidate.json"
    dest = tmp_path / (YEAR + ".pages.json")
    monkeypatch.setattr(sys, "argv", [*base, "--candidate", str(candidate)])
    main()
    raw = json.loads(candidate.read_text())
    assert raw[CODE]["source"]["review_state"] == "partial"
    with pytest.raises(SystemExit) as err:
        main()
    assert err.value.code == 2
    monkeypatch.setattr(sys, "argv", [*base, "--package", str(candidate), str(dest)])
    with pytest.raises(SystemExit):
        main()
    assert not dest.exists()
    raw[CODE]["source"]["review_state"] = "checked"
    raw[CODE]["hours"] = [4]
    candidate.write_text(json.dumps(raw))
    with pytest.raises(SystemExit):
        main()
    assert not dest.exists()
    raw[CODE]["hours"] = [3]
    candidate.write_text(json.dumps(raw))
    main()
    book = load_pages(YEAR, tmp_path)
    assert book.entries[CODE].title == "Synthetic topic"
    with pytest.raises(SystemExit):
        main()
    assert load_pages(YEAR, tmp_path) == book
