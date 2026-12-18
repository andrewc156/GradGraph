"""A directory entry can establish credit values, without creating degree eligibility."""

import hashlib
from pathlib import Path

import pytest

from packages.planner.catalog import CURRENT, DATA, catalog
from packages.planner.directory import course_directory, load_directory
from scripts.course_directory import encode, extract, publication, verify


def pages(text):
    return "Kennesaw State University\n2026-2027 Undergraduate Catalog\n" + text


def test_only_exact_credit_lines_in_the_reviewed_page_range_support_credit():
    text = pages(
        "CS 3305: Example elsewhere\n9 Credit Hours\n\f"
        "1\nCS 3305: Example\n3 Class Hours 0 Laboratory Hours 3 Credit Hours\n"
        "Description\nReference to an unrelated course.\n"
        "ART 3441: Name in a prerequisite\n"
        "ART 3443: Real title wraps\n\f2\nover two pages\n3 Credit Hours\n"
        "CYBR 3397: Discrete choices\n3, 6 or 9 Credit Hours\n"
        "EE 4400: Variable range\nVariable 1 to 4 credit hours Credit Hours\n"
        "IS 3397: Optional credit\n0 or 3 Credit Hours\n"
        "ENGR 3398: Not positive\n0 Credit Hours\n"
        "PSYC 3398: Parentheses\n(2-6) Credit Hours\n"
        "MUSI 1999: No credit line\n1 Class Hours\n"
        "CS 3223: Ambiguous\n3-0-3 Credit Hours\n"
        "CS 4400: Conflicting\n1-3 Credit Hours\nCS 4400: Conflicting\n4 Credit Hours\n"
        "PHYS 3230: Same entry\n3 Credit Hours\nPHYS 3230: Same entry\n3 Credit Hours\n"
        "ABCD 3000: Example\nPrerequisite: Must have 3 Credit Hours\n"
        "XTRA 4000: Example\nCredit Hours\n"
        "\f3\nAB 3777: Not in range\n3 Credit Hours"
    )
    entries, omitted = extract(text, publication(catalog(CURRENT)), 2, 3)
    assert sorted(entries) == [
        "ART 3443",
        "CS 3305",
        "CYBR 3397",
        "EE 4400",
        "ENGR 3398",
        "IS 3397",
        "PHYS 3230",
        "PSYC 3398",
    ]
    assert entries["CS 3305"].hours == [3]
    assert entries["ART 3443"].page == 2
    assert entries["ART 3443"].title == "Real title wraps over two pages"
    assert entries["EE 4400"].hours == [1, 2, 3, 4]
    assert entries["CYBR 3397"].hours == [3, 6, 9]
    assert entries["IS 3397"].hours == [0, 3]
    assert entries["ENGR 3398"].hours == [0]
    assert entries["PSYC 3398"].hours == [2, 3, 4, 5, 6]
    assert set(omitted) == {"ART 3441", "CS 4400", "CS 3223", "MUSI 1999", "ABCD 3000", "XTRA 4000"}


@pytest.mark.parametrize("fault", ["level", "date", "school", "bounds", "empty"])
def test_wrong_publication_or_no_evidence_never_produces_a_directory(fault):
    text = pages("CS 3305: Intro\n3 Credit Hours")
    if fault == "level":
        text = text.replace("Undergraduate", "Graduate")
    if fault == "date":
        text = text.replace("2026-2027", "2025-2026")
    if fault == "school":
        text = text.replace("Kennesaw State", "Example")
    if fault == "empty":
        text = text.replace("Credit", "Lecture")
    with pytest.raises(ValueError):
        extract(text, publication(catalog(CURRENT)), 1, 2 if fault == "bounds" else 1)


@pytest.mark.parametrize(
    "year,total,page",
    [
        ("2017-2018", 2770, 661),
        ("2018-2019", 2826, 713),
        ("2019-2020", 2843, 1001),
        ("2020-2021", 2895, 1037),
        ("2021-2022", 3004, 849),
        ("2022-2023", 3038, 853),
        ("2023-2024", 3081, 964),
        ("2024-2025", 3105, 1168),
        ("2026-2027", 3159, 1086),
    ],
)
def test_each_supplement_matches_its_own_bs_cs_and_pages(year, total, page):
    book = course_directory(year)
    verify(book, catalog(year))
    assert len(book.entries) == book.manifest.count == total
    row = book.entries["HIST 3304"]
    assert row.hours == [3] and row.page == page and row.title == "History of Georgia"
    assert book.manifest.source.edition == year
    assert book.manifest.source.review_state == "partial"
    assert book.manifest.content_hash == hashlib.sha256(encode(book.entries)).hexdigest()
    assert "FILM 2290" in book.manifest.unresolved
    assert "CS 4999" not in book.entries


def test_lookup_keeps_real_credit_differences_and_variable_choices():
    active = course_directory(CURRENT).entries
    assert active["MATH 1189"].hours == [1]
    assert active["CYBR 3397"].hours == [3, 6, 9]
    assert active["IS 3397"].hours == [0, 3]
    assert active["PH 4750"].hours == [6, 9]
    assert active["ART 3443"].title == "Intermediate Photography III"
    assert course_directory("2017-2018").entries["ECE 3340"].hours == [3]
    assert course_directory("2017-2018").entries["ECE 3340"].page == 551
    assert "MATH 1189" not in course_directory("2022-2023").entries
    assert "CS 3642" in course_directory("2024-2025").entries
    assert "CS 3642" not in active
    for y, page in enumerate([863, 927, 1322, 1368], 2017):
        option = course_directory(f"{y}-{y + 1}").entries["TPS 3320"]
        assert option.page == page and option.hours == [0, 1]
    joined = course_directory("2022-2023").entries
    assert joined["ENGR 4490"].hours == [2, 3, 4]
    assert joined["HIST 4451"].hours == [3]
    assert joined["MAED 4490"].hours == list(range(1, 7))


@pytest.mark.parametrize(
    "problem", ["csv", "meta", "year", "count", "range", "directed", "unknown_page", "collision"]
)
def test_a_stale_supplement_cannot_supply_credits(tmp_path, problem):
    import json

    for suffix in [".csv", ".json"]:
        path = Path(CURRENT + suffix)
        (tmp_path / path).write_bytes((DATA / "sources/course_hours" / path).read_bytes())
    data = tmp_path / (CURRENT + ".csv")
    info = tmp_path / (CURRENT + ".json")
    meta = json.loads(info.read_text())
    if problem == "csv":
        data.write_bytes(data.read_bytes() + b"\n")
    if problem == "meta":
        meta["content_hash"] = "0" * 64
    if problem == "year":
        meta["source"]["edition"] = "2025-2026"
    if problem == "count":
        meta["count"] -= 1
    if problem == "range":
        meta["last"] = 1000
    if problem == "directed":
        meta["directed_study"].remove("IT 4400")
    if problem == "unknown_page":
        meta["unresolved"]["FILM 2290"]["page"] = 1
    if problem == "collision":
        meta["unresolved"]["IT 4400"] = None
    info.write_text(json.dumps(meta))
    with pytest.raises(ValueError):
        load_directory(CURRENT, tmp_path)


def test_public_credit_index_has_exact_pages_or_individual_course_links():
    from fastapi.testclient import TestClient

    from apps.api.main import app

    client = TestClient(app)
    result = client.get("/course-credits/2026-2027").json()
    assert result["manifest"]["source"]["edition"] == "2026-2027"
    assert result["entries"]["HIST 3304"] == {
        "title": "History of Georgia",
        "hours": [3],
        "page": 1086,
    }
    assert result["entries"]["CYBR 3397"]["hours"] == [3, 6, 9]
    for year, query in [
        ("2016-2017", "catoid=29&coid=48186"),
        ("2025-2026", "catoid=79&coid=125808"),
    ]:
        pages = client.get("/course-credits/" + year).json()
        assert pages["edition"] == year
        course = pages["entries"]["AMST 3740"]
        assert course["hours"] == [3] and "entirely different" in course["repeat_condition"]
        assert course["source"]["url"].endswith(query)
    assert client.get("/course-credits/invalid").status_code == 404


def test_joined_heading_and_optional_zero_hour_footnote_keep_the_explicit_credit_line():
    text = pages(
        "ENGR 4490: Special Topics in Engineering2-4 Class Hours 0 Laboratory Hours 2-4\nCredit Hours\n"
        "HIST 4451: Civil War and Reconstruction3 Class Hours 0 Laboratory Hours 3 Credit\nHours\n"
        "MAED 4490: Special Topics in Mathematics Education1-6 Credit Hours\n"
        "TPS 3320: Musical Theatre Performance: Applied Voice\n"
        "0 Class Hours 1 Laboratory Hours 1 (may be elected as 0 hours after taken\ntwice) Credit Hours\n"
        "ART 4000: Field 2\n3 Credit Hours\n"
        "ENED 4000: Field practice1-3 Class Hours\nPrerequisite: Approval\n"
        "FILM 2290: Special Topics\n1-12 Class Hours\n"
        "ENGR 3398: Experiential Internship\nvariable 3-12 audit hours, but 0 billing hours Credit Hours\n"
        "CS 3223: Computer Architecture\n3-0-3 Credit Hours\n"
        "HIST 4500: Unclear\nPrerequisite: Complete3 Credit Hours\n"
    )
    entries, omitted = extract(text, publication(catalog(CURRENT)), 1, 1)
    assert entries["ENGR 4490"].hours == [2, 3, 4]
    assert entries["HIST 4451"].title == "Civil War and Reconstruction"
    assert entries["MAED 4490"].hours == [1, 2, 3, 4, 5, 6]
    assert entries["TPS 3320"].hours == [0, 1]
    assert entries["ART 4000"].title == "Field 2"
    assert set(omitted) == {"ENED 4000", "FILM 2290", "ENGR 3398", "CS 3223", "HIST 4500"}


def test_a_missing_pdf_credit_cannot_be_excused_with_an_unreviewed_link():
    year = "2018-2019"
    degree = catalog(year).model_copy(deep=True)
    original = course_directory(year)
    rows = dict(original.entries)
    rows.pop("CS 3305")
    short = original.model_copy(update={"entries": rows})
    with pytest.raises(ValueError, match="Wrong course URL"):
        verify(short, degree)
    degree.courses[
        "CS 3305"
    ].detail_url = "https://catalog.kennesaw.edu/preview_course.php?catoid=38&coid=1"
    with pytest.raises(ValueError, match="Missing reviewed course page"):
        verify(short, degree)
