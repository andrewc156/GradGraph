import hashlib
import json
import subprocess
import sys
from datetime import date

import pytest

from packages.planner.catalog import ROOT
from packages.planner.offerings import (
    ImportRequest,
    availability,
    forecast_courses,
    import_sections,
    version,
)
from packages.planner.schedule import Coverage, Section, SectionSnapshot

SUMMER = "Summer 2027"
LECTURE = Section(term=SUMMER, course="CS 4850", crn="03501", status="open", delivery="hybrid")
SCHEDULE = {"source": "Synthetic schedule", "snapshot_date": "2027-03-02", "synthetic": True}


def test_dated_forecast_is_reproducible():
    subprocess.run([sys.executable, "-m", "scripts.forecast", "--check"], cwd=ROOT, check=True)
    courses = forecast_courses()
    assert len(courses) == 2120
    assert {"ENGL 0999", "MATH 0997", "MATH 0999", "STAT 0996"} <= courses
    assert "ARCH 5006" not in courses
    assert {"CPE 3000", "CSE 1321L", "CS 4850", "TPS 3243", "WMBA 1000"} <= courses
    assert "CS 5000" not in courses
    assert version()
    capstone = availability("cs4850", SUMMER)
    assert capstone.snapshot_date == date(2026, 12, 17)
    assert capstone.state == "not_expected" and capstone.complete
    assert availability("CS 4491", SUMMER).state == "not_expected"
    assert availability("RE 4500", "Summer 2026").state == "not_expected"
    assert availability("CS 4850", "Summer 2026").state == "unknown"
    assert availability("WMBA 1000", "Spring 2027").state == "unknown"


@pytest.mark.parametrize(
    "course,term,formats",
    [
        ("CS 3305", "Spring 2027", ["in_person", "online"]),
        ("CS 3502", SUMMER, ["online"]),
        ("CS 4850", "Spring 2028", ["hybrid"]),
        ("PH 2000", "Fall 2026", ["unknown"]),
        ("PSYC 1101", SUMMER, ["online", "unknown"]),
        ("ART 4023", "Fall 2026", ["in_person", "asynchronous", "unknown"]),
        ("ART 3015", "Spring 2027", ["in_person", "asynchronous", "synchronous"]),
    ],
)
def test_forecast_legend(course, term, formats):
    result = availability(course, term)
    assert result.state == "forecast"
    assert result.formats == formats


@pytest.mark.parametrize("term", ["Fall 2028", "Spring 2029", "Summer 2029"])
def test_under_construction_has_positive_evidence_only(term):
    result = availability("CSE 1321L", term)
    assert result.state == "forecast" and not result.complete
    assert availability("CS 4491", term).state == "unknown"
    assert availability("CS 3642", term).state == "unknown"


@pytest.mark.parametrize(
    "course,term",
    [
        ("FILM 3105", SUMMER),
        ("ASIA 3030", "Spring 2027"),
        ("JAPN 1001", SUMMER),
        ("DATA 1501", "Fall 2027"),
        ("DATA 4999", "Fall 2027"),
        ("CS 4850", "Spring 2030"),
        ("ZZZZ 1234", SUMMER),
    ],
)
def test_no_inference_from_notes_groups_blanks_errors_or_missing_coverage(course, term):
    result = availability(course, term)
    assert result.state == "unknown" and not result.complete and not result.formats


@pytest.mark.parametrize(
    "status", ["open", "waitlisted", "full", "closed", "permission", "unknown"]
)
def test_non_canceled_section_overrides_dash_without_promising_a_seat(status):
    schedule = SectionSnapshot(**SCHEDULE, sections=[LECTURE.model_copy(update={"status": status})])
    result = availability("CS 4850", SUMMER, schedule)
    assert result.state == "scheduled" and not result.complete
    assert result.formats == ["hybrid"]
    assert result.snapshot_date == date(2027, 3, 2)
    assert result.source == SCHEDULE["source"]


@pytest.mark.parametrize("complete,expected", [(True, "not_expected"), (False, "unknown")])
def test_canceled_and_missing_sections_need_explicit_complete_coverage(complete, expected):
    schedule = SectionSnapshot(
        **SCHEDULE,
        sections=[LECTURE.model_copy(update={"status": "canceled"})],
        coverage=[Coverage(term=SUMMER, subject="CS", complete=complete)],
    )
    for course in ["CS 4850", "CS 3305"]:
        result = availability(course, SUMMER, schedule)
        assert result.state == expected and result.complete == complete
        assert not result.formats
    assert availability("CS 4850", "Spring 2027", schedule).state == "forecast"
    assert availability("CSE 1321", SUMMER, schedule).state == "forecast"


def test_csv_and_json_share_one_dated_schedule_and_course_specific_coverage():
    csv, snapshot = [
        import_sections(
            ImportRequest(format=fmt, content=(ROOT / f"fixtures/sections.{fmt}").read_text())
        )
        for fmt in ("csv", "json")
    ]
    assert csv == snapshot
    assert snapshot.synthetic and snapshot.snapshot_date == date(2026, 12, 17)
    lecture, lab = snapshot.sections
    assert lecture.links == {"CSE 1321L": [lab.crn]}
    assert lab.links == {"CSE 1321": [lecture.crn]}
    assert date(2027, 1, 18) not in lecture.meetings[0].dates()
    assert date(2027, 1, 20) in lecture.meetings[0].dates()
    assert availability("CSE 1321", "Spring 2027", snapshot).complete
    assert availability("CSE 1322", "Spring 2027", snapshot).state == "forecast"


@pytest.mark.parametrize(
    "fmt,content",
    [
        (
            "csv",
            "source,source,snapshot_date,term,subject,kind\nA,B,2027-01-01,Fall 2027,CS,coverage",
        ),
        ("csv", "source,snapshot_date,term,subject,kind\nA,2027-01-01,Fall 2027,CS,coverage,extra"),
        (
            "csv",
            'source,snapshot_date,term,subject,kind\n"private,2027-01-01,Fall 2027,CS,coverage',
        ),
        (
            "csv",
            "source,snapshot_date,term,subject,kind\nA,2027-01-01,Fall 2027,CS,coverage\nB,2027-01-01,Fall 2027,CS,coverage",
        ),
        (
            "csv",
            "source,snapshot_date,term,subject,kind\n=private,2027-01-01,Fall 2027,CS,coverage",
        ),
        ("json", "{"),
        ("json", "[" * 2000 + "]" * 2000),
        (
            "json",
            '{"source":"A","source":"B","snapshot_date":"2027-01-01","coverage":[{"term":"Fall 2027","subject":"CS"}]}',
        ),
        ("json", json.dumps(SCHEDULE)),
    ],
)
def test_invalid_uploads_do_not_echo_file_contents(fmt, content):
    with pytest.raises(ValueError) as exc:
        import_sections(ImportRequest(format=fmt, content=content))
    assert "private" not in str(exc.value)


@pytest.mark.parametrize(
    "update",
    [
        {"links": {"CSE1321L": ["10002"], "cse 1321l": ["50000"]}},
        {"topic": "  @formula"},
        {"topic": "<script>"},
        {"student_name": "private"},
        {"status": "available"},
        {"credits": True},
        {"permission": "false"},
        {
            "meetings": [
                {
                    "days": [0],
                    "first": "2027-05-10",
                    "last": "2027-07-30",
                    "campus": "Online",
                    "start": 600,
                    "end": 590,
                }
            ]
        },
    ],
)
def test_invalid_section_rejects_entire_import(update):
    rows = [LECTURE.model_dump(), dict(LECTURE.model_dump(), crn="03502", **update)]
    with pytest.raises(ValueError):
        import_sections(
            ImportRequest(format="json", content=json.dumps(dict(SCHEDULE, sections=rows)))
        )


@pytest.mark.parametrize(
    "fmt,content", [("txt", "{}"), ("csv", " " * 1000001), ("json", "é" * 500001)]
)
def test_invalid_file_type_or_size(fmt, content):
    with pytest.raises(ValueError):
        ImportRequest(format=fmt, content=content)


@pytest.fixture
def local_table(tmp_path):
    html = tmp_path / "forecast.html"
    legend = "".join(
        f'<td data-label="Abbreviation">{code}</td>'
        for code in ["F", "H", "O(S)", "O(A)", "O", "*", "-", "FA", "SP", "SU"]
    )
    html.write_text(f"""<p>Page Under Construction</p><span>FA28, SP29, SU29.</span>
        <table><tr>{legend}</tr></table>
        <table><tr><th>Course</th><th>FA26</th><th>SP27</th><th>SU27</th></tr>
        <tr><th>CS 4850</th><td colspan="2">F</td><td>-</td></tr>
        <tr><th>CS 8000</th><td colspan="3">O</td></tr></table>""")
    return html


def test_local_html_candidate_requires_matching_digest_and_keeps_merged_columns(
    tmp_path, local_table
):
    html = local_table
    meta = html.with_suffix(".meta")
    candidate = tmp_path / "review"
    command = [
        sys.executable,
        "-m",
        "scripts.forecast",
        "--html",
        html,
        "--meta",
        meta,
        "--candidate",
        candidate,
    ]
    capture = {"url": "https://campus.kennesaw.edu/", "retrieved_at": "2026-12-17T12:00:00+00:00"}
    meta.write_text(json.dumps(dict(capture, content_hash="0" * 64)))
    assert subprocess.run(command, check=False, cwd=ROOT, capture_output=True).returncode != 0
    assert not candidate.exists()
    meta.write_text(
        json.dumps(dict(capture, content_hash=hashlib.sha256(html.read_bytes()).hexdigest()))
    )
    subprocess.run(command, cwd=ROOT, check=True)
    assert (candidate / "2026-12-17.csv").read_text().splitlines() == [
        "course,Fall 2026,Spring 2027,Summer 2027",
        "CS 4850,F,F,-",
    ]
    assert json.loads((candidate / "forecast.json").read_text())["construction"] == [
        "Fall 2028",
        "Spring 2029",
        "Summer 2029",
    ]


def test_original_forecast_replay_rejects_a_changed_table_or_source(
    tmp_path, monkeypatch, local_table
):
    from scripts import forecast

    meta = local_table.with_suffix(".meta")
    capture = {
        "url": "https://campus.kennesaw.edu/",
        "retrieved_at": "2026-12-17T12:00:00+00:00",
        "content_hash": hashlib.sha256(local_table.read_bytes()).hexdigest(),
    }
    meta.write_text(json.dumps(capture))
    monkeypatch.setattr(forecast, "DATA", tmp_path)
    forecast.extract(local_table, meta, tmp_path / "sources")
    table = tmp_path / "offerings/2026-12-17.csv"
    table.parent.mkdir()
    (tmp_path / "sources" / table.name).rename(table)

    forecast.replay(tmp_path)
    table.write_text(table.read_text().replace("F,F,-", "F,F,F"))
    with pytest.raises(ValueError, match="cells"):
        forecast.replay(tmp_path)
    assert "F,F,F" in table.read_text()
    meta.write_text(json.dumps(capture | {"retrieved_at": "2026-12-17T14:00:00+00:00"}))
    with pytest.raises(ValueError, match="metadata"):
        forecast.replay(tmp_path)


def test_import_rejects_duplicate_crns_and_excess_rows_even_under_byte_limit():
    row = LECTURE.model_dump()
    large = [dict(row, crn=str(i)) for i in range(2501)]
    for sections in ([row, row], large):
        request = ImportRequest(
            format="json", content=json.dumps(dict(SCHEDULE, sections=sections))
        )
        with pytest.raises(ValueError):
            import_sections(request)


def test_specific_coverage_takes_precedence_within_subject():
    schedule = SectionSnapshot(
        **SCHEDULE,
        coverage=[
            Coverage(term=SUMMER, subject="CS", complete=False),
            Coverage(term=SUMMER, subject="CS", complete=True, course="CS 3305"),
        ],
    )
    assert availability("CS 3305", SUMMER, schedule).state == "not_expected"
    assert availability("CS 3502", SUMMER, schedule).state == "unknown"
