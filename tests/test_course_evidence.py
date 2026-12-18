"""Evidence is matched to individual course descriptions, independently of block totals."""

import hashlib
import json

import pytest

from packages.planner.catalog import CURRENT, catalog
from scripts.catalogs import SOURCES, Facts, compile_edition
from scripts.course_evidence import descriptions, recover, verify

PDF_YEARS = [f"{year}-{year + 1}" for year in range(2017, 2025)] + [CURRENT]


def facts(year):
    return Facts.model_validate_json((SOURCES / f"{year}.json").read_bytes())


@pytest.mark.parametrize("year", PDF_YEARS)
def test_match_the_entire_published_directory_in_each_pdf_edition(year):
    stored = facts(year)
    edition = catalog(year)
    directory = stored.course_details
    assert edition.coverage["course_details"] == "checked"
    assert directory.entries.keys() == edition.courses.keys()
    extra = {"CS 4265", "CHIN 1002"} if year == "2018-2019" else set()
    assert set(directory.sources) == {f"courses.{year}"} | {
        f"course.{code.replace(' ', '')}.{year}" for code in extra
    }
    source = directory.sources[f"courses.{year}"]
    if year != CURRENT:
        program = next(s for s in edition.sources if s.source_id == f"degree.{year}")
        assert source.content_hash == program.content_hash
        assert any(s.source_id == f"historical.passing.{year}" for s in edition.sources)
    for code, entry in directory.entries.items():
        course = edition.courses[code]
        assert entry.title == course.title
        assert entry.hours == sorted({course.credits, *course.variable})
        if code in extra:
            assert entry.page is None
            assert course.detail_url == directory.sources[entry.source_id].url
        else:
            assert entry.page and course.detail_url == source.url + f"#page={entry.page}"
        assert "confirm catalog title" not in course.title


@pytest.mark.parametrize(
    "year,code,page,expected",
    [
        (
            "2017-2018",
            "PORT 1002",
            814,
            "Introduction to Portuguese Language and Lusophone Cultures II",
        ),
        ("2018-2019", "LATN 1002", 777, "Introduction to Latin Language and Culture II"),
        ("2019-2020", "JPN 1002", 1090, "Introduction to Japanese Language and Culture II"),
        ("2020-2021", "JPN 1002", 1141, "Introduction to Japanese Language and Culture II"),
        (
            "2021-2022",
            "PORT 1002",
            1056,
            "Introduction to Portuguese Language and Lusophone Cultures II",
        ),
        ("2022-2023", "PHYS 2211L", 1007, "Principles of Physics Laboratory I"),
        ("2023-2024", "PHYS 2211L", 1169, "Principles of Physics Laboratory I"),
        ("2024-2025", "CSE 3801", 904, "Professional Practices and Ethics"),
    ],
)
def test_original_course_description_titles(year, code, page, expected):
    entry = catalog(year).courses[code]
    assert entry.title == expected
    assert entry.detail_url.endswith(f"#page={page}")
    if code == "PHYS 2211L":
        assert entry.listed_title == "Principles of Physics Laboratory II"


@pytest.mark.parametrize("issue", ["hours", "source", "page", "unreviewed", "edition", "course"])
def test_compiler_refuses_unsubstantiated_course_details(issue):
    data = facts(CURRENT)
    directory = data.course_details
    source = next(iter(directory.sources.values()))
    entry = directory.entries["CS 3305"]
    if issue == "hours":
        entry.hours = [7]
    if issue == "source":
        entry.source_id = "unknown"
    if issue == "page":
        entry.page = None
    if issue == "unreviewed":
        source.review_state = "partial"
    if issue == "edition":
        source.edition = "2025-2026"
    if issue == "course":
        directory.entries["ZZ 4001"] = entry
    with pytest.raises(ValueError):
        compile_edition(data)


def test_page_break_before_contact_hours_preserves_heading_page_and_credit_range():
    source = next(iter(facts("2019-2020").course_details.sources.values()))
    page = (
        "Kennesaw State University\n2019-2020 Undergraduate Catalog\n"
        "• CS 4400: does not establish hours\n\f"
        "CS 4400 : Directed\nStudies\n25\n\f"
        "0 Class Hours 2 Laboratory Hours 1–3 Credit Hours\n"
        "Prerequisite: CS 3305\n"
    )
    found = descriptions(page, {"CS 4400", "CS 3305"}, source)
    assert list(found) == ["CS 4400"]
    assert found["CS 4400"].title == "Directed Studies"
    assert found["CS 4400"].page == 2 and found["CS 4400"].hours == [1, 2, 3]
    with pytest.raises(ValueError):
        descriptions(page + "CS 4400: Different\n4 Credit Hours", {"CS 4400"}, source)


def test_changed_digest_or_page_fails_without_mutating_review_state():
    published = facts(CURRENT)
    candidate = published.course_details.model_copy(deep=True)
    source = next(iter(candidate.sources.values()))
    source.review_state = "partial"
    assert not verify(candidate, published)
    assert source.review_state == "partial"
    candidate.entries["CS 3305"].page += 1
    with pytest.raises(ValueError, match="CS 3305"):
        verify(candidate, published)
    source.content_hash = "0" * 64
    with pytest.raises(ValueError, match="metadata changed"):
        verify(candidate, published)


@pytest.mark.parametrize(
    "change", ["none", "page", "url", "digest", "year", "stamp", "level", "school"]
)
def test_rendered_course_page_requires_exact_identity_and_hash(tmp_path, change):
    raw = (
        "Skip to Content\nExample\n2025-2026 Undergraduate Catalog\n"
        "CSE 1321: Introductory programming\n3 Credit Hours\nKennesaw State University"
    )
    if change == "page":
        raw = raw.replace("1321", "1322")
    if change == "year":
        raw = raw.replace("2025-2026", "2024-2025")
    if change == "level":
        raw = raw.replace("Undergraduate", "Graduate")
    if change == "school":
        raw = raw.replace("Kennesaw State", "Example")
    path = tmp_path / "CSE1321.txt"
    path.write_text(raw)
    url = "https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=128867"
    path.with_suffix(".meta").write_text(
        json.dumps(
            {
                "content_hash": hashlib.sha256(raw.encode()).hexdigest()
                if change != "digest"
                else "0" * 64,
                "url": url if change != "url" else url.replace("79", "84"),
                "retrieved_at": "2026-12-18T00:00:00+00:00" if change != "stamp" else "2026-12-18",
            }
        )
    )
    if change != "none":
        with pytest.raises(ValueError):
            recover(tmp_path, facts("2025-2026"))
        return
    directory = recover(tmp_path, facts("2025-2026"))
    assert list(directory.entries) == ["CSE 1321"]
    course = directory.entries["CSE 1321"]
    assert course.hours == [3] and course.page is None
    assert directory.sources[course.source_id].review_state == "partial"


def test_a_missing_historical_grading_scale_downgrades_only_the_affected_rules():
    stored = facts("2023-2024")
    stored.sources = [s for s in stored.sources if "historical.passing" not in s.source_id]
    edition = compile_edition(stored)
    assert edition.coverage["grades"] == "partial"
    for rule in edition.requirements("general"):
        assert bool(rule.grade_source_id) is (rule.grade != "D")


def test_the_original_cs_artificial_intelligence_course_has_its_own_last_published_entry():
    year = "2025-2026"
    directory = facts(year).course_details
    entry = directory.entries["CS 3642"]
    source = directory.sources[entry.source_id]
    assert source.url.endswith("preview_course.php?catoid=79&coid=128041")
    assert source.edition == year and source.review_state == "checked"
    assert entry.title == "Artificial Intelligence" and entry.hours == [3]
    assert catalog(year).courses["CS 3642"].detail_url == source.url
    assert "CS 3642" not in catalog(CURRENT).courses


@pytest.mark.parametrize("bad", ["homepage", "wrong_year", "reused", "relabel", "blank_id"])
def test_a_reviewed_record_cannot_send_a_student_to_an_unrelated_course_page(bad):
    data = facts("2025-2026")
    directory = data.course_details
    target = directory.entries["CS 3642"]
    source = directory.sources[target.source_id]
    other = directory.entries["CS 3305"]
    if bad == "homepage":
        source.url = "https://catalog.kennesaw.edu/"
    if bad == "wrong_year":
        source.url = source.url.replace("catoid=79", "catoid=84")
    if bad == "reused":
        source.url = directory.sources[other.source_id].url
    if bad == "relabel":
        target.source_id, other.source_id = other.source_id, target.source_id
    if bad == "blank_id":
        source.url += "&coid="
    with pytest.raises(ValueError, match="course (URL|entry|source)"):
        compile_edition(data)


@pytest.mark.parametrize("bad", ["url", "digest", "advising"])
def test_a_checked_pdf_must_match_the_years_degree_or_full_archive(bad):
    data = facts("2024-2025")
    source = next(iter(data.course_details.sources.values()))
    if bad == "url":
        source.url = "https://catalog.kennesaw.edu/"
    elif bad == "digest":
        source.content_hash = "9" * 64
    else:
        advising = next(s for s in data.sources if s.source_id.startswith("advising."))
        source.url, source.content_hash = advising.url, advising.content_hash
    with pytest.raises(ValueError, match="course directory PDF"):
        compile_edition(data)


@pytest.mark.parametrize("year, expected,catoid", [("2016-2017", 114, 29), ("2025-2026", 144, 79)])
def test_each_rendered_course_has_its_own_verified_link(year, expected, catoid):
    stored = facts(year)
    directory = stored.course_details
    edition = catalog(year)
    assert edition.coverage["course_details"] == "checked"
    assert set(edition.courses) == set(directory.entries) == set(stored.titles)
    assert len({c.detail_url for c in edition.courses.values()}) == expected
    for code, entry in directory.entries.items():
        source = directory.sources[entry.source_id]
        course = edition.courses[code]
        assert source.edition == year and source.review_state == "checked"
        assert entry.hours == sorted({course.credits, *course.variable})
        assert course.title == entry.title
        assert entry.page is None and source.url == course.detail_url
        assert "confirm catalog title" not in course.title
        assert "confirm catalog title" not in (course.listed_title or "")
        if code == "PORT 1002" and year == "2016-2017":
            assert course.title == "Introduction to Portuguese Language and Lusophone Cultures II"
        assert source.url.startswith(
            tuple(
                f"https://catalog.kennesaw.edu/preview_course{suffix}.php?catoid={catoid}&coid="
                for suffix in ("", "_nopop")
            )
        )


@pytest.mark.parametrize(
    "active,complete,valid",
    [
        ("2016-2017 Undergraduate Catalog [ARCHIVED CATALOG]", True, True),
        ("2016-2017 Graduate Catalog [ARCHIVED CATALOG]", True, False),
        ("2026-2027 Undergraduate Catalog", True, False),
        ("", True, False),
        ("2016-2017 Undergraduate Catalog [ARCHIVED CATALOG]", False, False),
        ("Course index for 2016-2017 Undergraduate Catalog", True, False),
    ],
)
def test_full_course_page_requires_its_active_publication_not_a_menu_option(
    active, complete, valid
):
    source = next(iter(facts("2025-2026").course_details.sources.values())).model_copy(
        update={
            "url": "https://catalog.kennesaw.edu/preview_course_nopop.php?catoid=29&coid=48446",
            "edition": "2016-2017",
        }
    )
    page = (
        "Kennesaw State University\nSelect a Publication\n"
        "2026-2027 Undergraduate Catalog\n2026-2027 Graduate Catalog\n"
        "2016-2017 Undergraduate Catalog [ARCHIVED CATALOG]\n"
        "2016-2017 Graduate Catalog [ARCHIVED CATALOG]\nMicro-Credential Inventory\n"
        + active
        + "\n\n"
        + ("Publication Search\n" if complete else "")
        + "Courses\nCHNS 1002:Synthetic course title\n"
        "3 Class Hours 0 Laboratory Hours 3 Credit Hours\n"
    )
    if valid:
        entry = descriptions(page, {"CHNS 1002"}, source)["CHNS 1002"]
        assert entry.title == "Synthetic course title" and entry.hours == [3]
    else:
        with pytest.raises(ValueError):
            descriptions(page, {"CHNS 1002"}, source)


def test_rendered_page_can_fill_an_archive_gap_but_never_overwrite_the_pdf(tmp_path, monkeypatch):
    year = "2018-2019"
    edition = facts(year)
    archive = edition.course_details.sources["courses." + year]
    heading = "Kennesaw State University 2018-2019 Undergraduate Catalog\n"
    pdf_text = heading + "CS 3305: Sample course\n3 Credit Hours\n"
    monkeypatch.setattr("scripts.course_evidence.read_pdf", lambda path, year: (archive, pdf_text))
    path = tmp_path / "catalog.pdf"
    folder = tmp_path / "pages"
    folder.mkdir()

    def entry(number):
        raw = heading + f"CS {number}: Second sample\n3 Credit Hours\n"
        text = folder / f"verified_CS{number}.txt"
        text.write_text(raw)
        meta = {
            "content_hash": hashlib.sha256(raw.encode()).hexdigest(),
            "url": f"https://catalog.kennesaw.edu/preview_course.php?catoid=38&coid={number}",
            "retrieved_at": "2026-12-18T00:00:00+00:00",
        }
        text.with_suffix(".meta").write_text(json.dumps(meta))

    entry("3502")
    mixed = recover(path, edition, "verified_", supplement=folder)
    assert set(mixed.entries) == {"CS 3305", "CS 3502"}
    assert mixed.entries["CS 3305"].page == 1
    assert mixed.entries["CS 3502"].page is None
    separate = mixed.sources[mixed.entries["CS 3502"].source_id]
    assert separate.edition == year and separate.review_state == "partial"
    entry("3305")
    with pytest.raises(ValueError, match="PDF course entry"):
        recover(path, edition, "verified_", supplement=folder)
    with pytest.raises(ValueError, match="separate directory"):
        recover(folder, edition, supplement=folder)


@pytest.mark.parametrize("change", ["rule", "duplicate", "url", "state", "omitted"])
def test_prefer_an_online_rule_only_when_its_own_publication_has_been_reviewed(change):
    data = facts("2018-2019")
    source = next(s for s in data.sources if s.source_id == "live.core.2018-2019")
    if change == "rule":
        data.online_rules.append("unknown")
    elif change == "duplicate":
        data.online_rules.append("core.choice")
    elif change == "url":
        source.url = next(s for s in data.sources if s.source_id == "live.2018-2019").url
    elif change == "state":
        source.review_state = "partial"
    else:
        data.sources.remove(source)
    with pytest.raises(ValueError, match="online"):
        compile_edition(data)


@pytest.mark.parametrize("change", ["id", "format", "folder", "host", "query"])
def test_usg_council_pdf_cannot_impersonate_a_ksu_publication(change):
    from packages.planner.catalog import Source

    data = facts("2018-2019")
    s = next(s for s in data.sources if s.source_id == "usg.actions.2018-2019")
    item = s.located().model_dump()
    assert Source.model_validate(item).url.endswith(".pdf#page=2")
    if change == "id":
        item["source_id"] = "degree.2018-2019"
    elif change == "format":
        item["format"] = "rendered text"
    elif change == "folder":
        item["url"] = s.url.replace("/minutes/", "/other/")
    elif change == "host":
        item["url"] = s.url.replace(".net/", ".net.invalid/")
    else:
        item["url"] = s.url + "?next=other"
    with pytest.raises(ValueError):
        Source.model_validate(item)


@pytest.mark.parametrize(
    "amount,options", [("0 or 3", [0, 3]), ("1 OR 4", [1, 4]), ("1-4", [1, 2, 3, 4])]
)
@pytest.mark.parametrize("separator", ["\n", " "])
def test_a_discrete_credit_choice_cannot_leak_into_the_title_or_become_a_range(
    amount, options, separator
):
    source = next(iter(facts("2024-2025").course_details.sources.values()))
    page = (
        "Kennesaw State University\n2024-2025 Undergraduate Catalog\n"
        f"IS 3397: Experiential Learning in\nInformation Systems{separator}{amount} Credit Hours\n"
    )
    row = descriptions(page, {"IS 3397"}, source)["IS 3397"]
    assert row.title == "Experiential Learning in Information Systems"
    assert row.hours == options
    for invalid in ("3 or 3", "5 or 3", "0 or 19"):
        with pytest.raises(ValueError, match="Unsupported credit options"):
            descriptions(page.replace(amount, invalid), {"IS 3397"}, source)
    for unreviewed in ("0 or 3 or 6", "1 to 5", "0, 3", "1-3 or 5"):
        with pytest.raises(ValueError, match="Ambiguous credit options"):
            descriptions(page.replace(amount, unreviewed), {"IS 3397"}, source)
