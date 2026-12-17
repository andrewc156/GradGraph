"""Exercise local source imports with synthetic catalog pages and the public Facts file."""

import hashlib
import json
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from scripts.catalogs import SOURCES
from scripts.import_catalog import main

YEAR = "2026-2027"
PROGRAM = "https://catalog.kennesaw.edu/preview_program.php?catoid=84&poid=11680"
ARCHIVE = (
    "https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/"
    "academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf"
)
STAMP = "2026-12-17T22:32:51Z"
PAGE = """<!doctype html><html><head><meta charset="utf-8"></head>
<body><header>Kennesaw State University
<select><option>2026-2027 Undergraduate Catalog</option><option>Graduate Catalog</option></select>
2026 – 27 Undergraduate Catalog</header>
<nav><a>Computer Science, B.S.</a></nav>
<main><h1>Computer Science (B.S.)</h1>
<h2>Major (40 Credit Hours)</h2>
<h3>Choose one</h3>
<ol><li>Track 1<ul>
<li><a href="preview_course.php?coid=72">CS 4504</a> OR CS 4720<sup>*</sup></li>
<li>CSE 1321 AND CSE 1321L</li></ul></li></ol>
<p class="footnote">* Cannot also count CS 4504 for elective credit.</p>
<h2>Program Total (120 Credit Hours)</h2></main></body></html>"""


def run(path, capsys, year=YEAR, url=PROGRAM, final=None, stamp=STAMP):
    args = [str(path), "--year", year, "--cache", str(path.parent / "cache")]
    if path.suffix != ".json":
        args += ["--url", url, "--final-url", final or url, "--retrieved-at", stamp]
    main(args)
    return Path(capsys.readouterr().out.strip())


def test_html_preserves_structure_and_ledger(tmp_path, capsys):
    page = tmp_path / "program.html"
    page.write_text(PAGE)
    result = run(page, capsys, url=PROGRAM + "&returnto=9371")
    revision = json.loads(result.read_bytes())
    assert revision["review_state"] == "candidate"
    assert revision["source_id"] == "degree.2026-2027"
    assert revision["content_hash"] == hashlib.sha256(PAGE.encode()).hexdigest()
    assert revision["retrieved_at"] == STAMP
    assert (revision["effective_from"], revision["effective_until"]) == ("Fall 2026", "Summer 2027")
    assert result.with_name("source.html").read_bytes() == page.read_bytes()
    blocks = revision["blocks"]
    assert blocks[1]["hours"] == ["40"]
    choice, lab = [b for b in blocks if b["depth"] == 2]
    assert choice["kind"] == "li"
    assert choice["headings"] == [
        "Computer Science (B.S.)",
        "Major (40 Credit Hours)",
        "Choose one",
    ]
    assert choice["courses"] == ["CS 4504", "CS 4720"]
    assert choice["connectors"] == ["OR"]
    assert choice["superscripts"] == ["*"]
    assert choice["links"] == ["https://catalog.kennesaw.edu/preview_course.php?coid=72"]
    assert choice["locator"].startswith("line 10,")
    assert lab["courses"] == ["CSE 1321", "CSE 1321L"]
    assert lab["connectors"] == ["AND"]
    assert blocks[-2]["kind"] == "footnote"
    assert "Cannot also count CS 4504" in blocks[-2]["text"]


def test_shorthand_lab_and_exclusion_stay_together(tmp_path, capsys):
    page = tmp_path / "program.html"
    page.write_text(
        PAGE.replace(
            "Cannot also count CS 4504 for elective credit.",
            "Cannot take both PHYS 1111/1111L and PHYS 2211/2211L.",
        )
    )
    note = json.loads(run(page, capsys).read_bytes())["blocks"][-2]
    assert note["courses"] == ["PHYS 1111", "PHYS 1111L", "PHYS 2211", "PHYS 2211L"]
    assert note["text"].startswith("* Cannot take both")


def test_import_is_immutable_and_diff_shows_text_and_link_changes(tmp_path, capsys):
    page = tmp_path / "program.html"
    page.write_text(PAGE)
    first = run(page, capsys)
    before = first.read_bytes()
    assert run(page, capsys, stamp="2026-12-19T11:00:00Z") == first
    page.write_text(PAGE.replace(" OR ", " AND ").replace("coid=72", "coid=99"))
    second = run(page, capsys)
    assert second != first
    assert (
        json.loads(second.read_bytes())["previous_hash"]
        == hashlib.sha256(PAGE.encode()).hexdigest()
    )
    diff = second.with_name("changes.diff").read_text().splitlines()
    assert any(line.startswith("-") and " OR " in line and "coid=72" in line for line in diff)
    assert any(line.startswith("+") and " AND " in line and "coid=99" in line for line in diff)
    page.write_text(PAGE)
    assert run(page, capsys) == first
    assert first.read_bytes() == before
    assert first.with_name("source.html").read_text() == PAGE


@pytest.mark.parametrize(
    ("original", "bad"),
    [
        ("Computer Science (B.S.)", "Applied Computer Science, B.S."),
        ("Computer Science (B.S.)", "Computer Science Minor"),
        ("Computer Science (B.S.)", "Computer Science, M.S."),
        ("Computer Science (B.S.)", "Catalog Home"),
        ("Computer Science (B.S.)", '<a href="/preview_program.php">Computer Science, B.S.</a>'),
        ("Kennesaw State University", "Another University"),
        ("2026 – 27", "2025-2026"),
        ("2026 – 27 Undergraduate", "2026-2027 Graduate"),
        ("120 Credit Hours", "121 Credit Hours"),
        ("<h2>Program Total", "<h2>Applied Computer Science, BS</h2><h2>Program Total"),
        ("</main>", "<p>Program Total (118 Hours)</p></main>"),
        ("<main>", "<main><h1>Applied Computer Science, B.S.</h1>"),
        (
            "</head>",
            '<link rel="canonical" href="/preview_program.php?catoid=79&poid=10777"></head>',
        ),
        ("</head>", '<meta http-equiv="Refresh" content="0; url=/"></head>'),
    ],
)
def test_reject_other_publications_and_programs(tmp_path, capsys, original, bad):
    page = tmp_path / "program.html"
    page.write_text(PAGE.replace(original, bad))
    with pytest.raises(SystemExit) as error:
        run(page, capsys)
    assert error.value.code == 2
    assert not (tmp_path / "cache").exists()


@pytest.mark.parametrize(
    "options",
    [
        {"final": "https://catalog.kennesaw.edu/"},
        {"url": PROGRAM.replace("kennesaw.edu", "kennesaw.edu.example.org")},
        {"final": PROGRAM.replace("84", "79")},
        {"final": PROGRAM.replace("11680", "10777")},
        {"final": PROGRAM + "&poid=10777"},
        {"stamp": "unknown"},
        {"stamp": "2026-12-17T14:00:00"},
    ],
)
def test_reject_invalid_provenance(tmp_path, capsys, options):
    page = tmp_path / "program.html"
    page.write_text(PAGE)
    with pytest.raises(SystemExit) as error:
        run(page, capsys, **options)
    assert error.value.code == 2


def test_html_without_redirect_record_stays_unstaged(tmp_path):
    path = tmp_path / "program.html"
    path.write_text(PAGE)
    with pytest.raises(SystemExit) as error:
        main(
            [
                str(path),
                "--url",
                PROGRAM,
                "--year",
                YEAR,
                "--retrieved-at",
                STAMP,
                "--cache",
                str(tmp_path / "cache"),
            ]
        )
    assert error.value.code == 2
    assert not (tmp_path / "cache").exists()


def make_pdf(path, title="Computer Science B.S.", total=120):
    writer = PdfWriter()
    for _ in range(166):
        writer.add_blank_page(600, 800)
    for number, lines in {
        1: ["Kennesaw State University", "2024-2025 Undergraduate Catalog"],
        162: ["Other Degree", "CS 1000", "Program Total: 120 Hours", title, "CS 3502 OR CS 4504"],
        166: [
            f"Program Total: {total} Hours",
            "Statistics B.S.",
            "STAT 2010",
            "Program Total: 120 Hours",
        ],
    }.items():
        page = writer.pages[number - 1]
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {
                        NameObject("/F1"): DictionaryObject(
                            {
                                NameObject("/Type"): NameObject("/Font"),
                                NameObject("/Subtype"): NameObject("/Type1"),
                                NameObject("/BaseFont"): NameObject("/Helvetica"),
                            }
                        )
                    }
                )
            }
        )
        stream = DecodedStreamObject()
        body = "".join(f"0 -16 Td ({line}) Tj " for line in lines)
        stream.set_data(f"BT /F1 12 Tf 10 780 Td {body}ET".encode())
        page[NameObject("/Contents")] = stream
    writer.write(path)


def test_pdf_tracks_page_and_excludes_neighbors(tmp_path, capsys):
    path = tmp_path / "archive.pdf"
    make_pdf(path)
    result = run(path, capsys, year="2024-2025", url=ARCHIVE)
    revision = json.loads(result.read_bytes())
    assert revision["locator"].startswith("page 162,")
    assert revision["blocks"][-1]["locator"].startswith("page 166,")
    assert [c for b in revision["blocks"] for c in b["courses"]] == ["CS 3502", "CS 4504"]


@pytest.mark.parametrize("options", [{"title": "Applied Computer Science B.S."}, {"total": 123}])
def test_pdf_cannot_borrow_a_neighboring_total(tmp_path, capsys, options):
    path = tmp_path / "archive.pdf"
    make_pdf(path, **options)
    with pytest.raises(SystemExit) as error:
        run(path, capsys, year="2024-2025", url=ARCHIVE)
    assert error.value.code == 2


def test_facts_stay_candidates_and_have_a_readable_diff(tmp_path, capsys):
    path = tmp_path / "review.json"
    path.write_bytes((SOURCES / f"{YEAR}.json").read_bytes())
    first = run(path, capsys)
    assert json.loads(first.read_bytes())["review_state"] == "candidate"
    facts = json.loads(path.read_bytes())
    facts["notes"].append("New elective restriction")
    path.write_text(json.dumps(facts))
    second = run(path, capsys)
    diff = second.with_name("changes.diff").read_text()
    assert any(
        line.startswith("+") and "New elective restriction" in line for line in diff.splitlines()
    )


@pytest.mark.parametrize("field", ["year", "sources", "major", "total"])
def test_invalid_hand_authored_facts_do_not_stage(tmp_path, capsys, field):
    path = tmp_path / "review.json"
    facts = json.loads((SOURCES / f"{YEAR}.json").read_bytes())
    if field == "sources":
        next(s for s in facts["sources"] if s["source_id"] == f"degree.{YEAR}")["url"] = (
            PROGRAM.replace("84", "72")
        )
    else:
        facts[field] = {"year": "2024-2025", "major": [], "total": 121}[field]
    path.write_text(json.dumps(facts))
    with pytest.raises(SystemExit) as error:
        run(path, capsys)
    assert error.value.code == 2
    assert not (tmp_path / "cache").exists()
