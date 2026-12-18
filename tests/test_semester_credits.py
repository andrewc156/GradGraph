"""Published degree and semester evidence are compared by edition, code and allowed hours."""

import hashlib
import json

import pytest

from packages.planner.catalog import CURRENT, YEARS, catalog
from packages.planner.semester import DIRECTORY, SemesterCredits, checked, locator
from scripts.semester_credits import capture, stage


def page(folder, year, course, label, name="Synthetic course", term=None):
    stamp = year[:4] + "08"
    key, url = locator(stamp, course)
    stem = folder / (key.replace(".", "-") + ".html")
    raw = f"""
    <div class="staticheaders">{term or "Fall Semester " + year[:4]}<br>Dec 18, 2026</div>
    <table><tr><td class="nttitle">{course} - {name}</td></tr>
    <tr><td>{label} Credit hours<br>3.000 Lecture hours<br>4.000 Lab hours<br>Levels: Undergraduate Semester</td></tr></table>"""
    stem.write_text(raw)
    stem.with_suffix(".meta").write_text(
        json.dumps(
            {
                "url": url,
                "retrieved_at": "2026-12-18T07:00:00+00:00",
                "content_hash": hashlib.sha256(stem.read_bytes()).hexdigest(),
            }
        )
    )
    return stem


@pytest.mark.parametrize("year", YEARS)
def test_two_or_four_hour_changes_cannot_disappear_into_a_matching_block_total(tmp_path, year):
    subject = "CS 3304" if year < "2018-2019" else "CS 3305"
    expected = 4 if year < "2018-2019" else 3
    page(tmp_path, year, subject, f"{expected}.000", "Data Structures")
    page(tmp_path, year, "CS 4850", "2.000 OR 4.000", "Senior Project")
    evidence = capture(tmp_path, catalog(year))
    assert evidence.edition == year
    assert set(evidence.entries) == {subject, "CS 4850"}
    row = evidence.entries[subject]
    assert row.review_state == "checked" and row.hours == [expected]
    assert row.title == "Data Structures" and row.content_hash
    assert row.effective_from == row.effective_until == "Fall " + year[:4]
    assert row.url == locator(year[:4] + "08", subject)[1]
    conflict = evidence.entries["CS 4850"]
    assert conflict.review_state == "conflict" and conflict.hours == [2, 4]
    assert "3" in conflict.finding
    assert catalog(year).courses["CS 4850"].credits == 3
    assert checked(catalog(year), evidence) == (1, 1, len(catalog(year).courses) - 2)


def test_separate_upper_division_labs_are_visible_only_in_the_corresponding_editions(tmp_path):
    for year in YEARS[2:5]:
        page(tmp_path, year, "CS 3305L", "1.000")
        page(tmp_path, year, "CS 3305", "3.000")
        index = capture(tmp_path, catalog(year))
        assert ("CS 3305L" in index.entries) == (year in YEARS[2:4])


@pytest.mark.parametrize(
    "label,match", [("1.000 TO 3.000", True), ("1.000 OR 3.000", False), ("3.000", False)]
)
def test_variable_hour_detail_requires_the_complete_set_of_allowed_values(tmp_path, label, match):
    year = YEARS[0]
    page(tmp_path, year, "CS 4400", label)
    control = capture(tmp_path, catalog(year)).entries["CS 4400"]
    assert (control.review_state == "checked") == match


def test_replay_rejects_a_changed_semester_or_undated_capture(tmp_path):
    path = page(tmp_path, CURRENT, "CSE 3801", "2.000", term="Spring Semester 2027")
    with pytest.raises(ValueError, match="semester"):
        capture(tmp_path, catalog(CURRENT))
    path.with_suffix(".meta").unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        capture(tmp_path, catalog(CURRENT))


def test_a_candidate_cannot_overwrite_a_review_and_reports_a_missing_capture(tmp_path):
    degree = catalog(CURRENT)
    page(tmp_path, CURRENT, "CSE 3801", "2.000")
    candidate = tmp_path / "new.json"
    stage(tmp_path, degree, candidate)
    saved = SemesterCredits.model_validate_json(candidate.read_bytes())
    assert checked(degree, saved) == (1, 0, 157)
    page(tmp_path, CURRENT, "CSE 3801", "3.000")
    with pytest.raises(FileExistsError):
        stage(tmp_path, degree, candidate)
    assert SemesterCredits.model_validate_json(candidate.read_bytes()) == saved
    assert capture(tmp_path, degree) != saved


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("edition", YEARS[0]),
        ("url", "https://catalog.kennesaw.edu/"),
        ("source_id", "wrong"),
        ("locator", "Wrong course"),
        ("hours", [3]),
        ("review_state", "conflict"),
        ("effective_from", "Fall 2019"),
        ("effective_until", "Spring 2027"),
        ("retrieved_at", "20251201"),
        ("content_hash", None),
        ("format", "PDF"),
    ],
)
def test_reject_inconsistent_controls(tmp_path, kind, value):
    degree = catalog(CURRENT)
    page(tmp_path, CURRENT, "CSE 3801", "2.000")
    payload = capture(tmp_path, degree).model_dump()
    payload["entries"]["CSE 3801"][kind] = value
    with pytest.raises(ValueError):
        checked(degree, SemesterCredits.model_validate(payload))


def test_crossed_catalogs_or_an_unlisted_code_fail_closed(tmp_path):
    page(tmp_path, CURRENT, "CSE 3801", "2.000")
    control = capture(tmp_path, catalog(CURRENT))
    with pytest.raises(ValueError):
        checked(catalog(YEARS[0]), control)
    control.entries["FAKE 1234"] = control.entries["CSE 3801"]
    with pytest.raises(ValueError):
        checked(catalog(CURRENT), control)


def test_staging_an_empty_or_oversized_capture_does_not_publish_evidence(tmp_path):
    candidate = tmp_path / "never.json"
    with pytest.raises(ValueError, match="No dated"):
        stage(tmp_path, catalog(CURRENT), candidate)
    path = page(tmp_path, CURRENT, "CSE 3801", "2.000")
    with path.open("ab") as stream:
        stream.truncate(5 * 1024**2 + 1)
    with pytest.raises(ValueError, match="limit"):
        stage(tmp_path, catalog(CURRENT), candidate)
    assert not candidate.exists()


def test_an_altered_page_cannot_keep_the_previous_digest(tmp_path):
    path = page(tmp_path, CURRENT, "CSE 3801", "2.000")
    path.write_text(path.read_text().replace("2.000 Credit hours", "3.000 Credit hours"))
    with pytest.raises(ValueError, match="digest"):
        capture(tmp_path, catalog(CURRENT))


def no_listing(
    tmp_path,
    *,
    term="Fall Semester 2016",
    title="Detailed Course Information",
    message="No course to display",
    extra="",
):
    path = page(tmp_path, YEARS[0], "CS 4472", "3.000")
    path.write_text(f"""<html><head><title>{title}</title></head><body>
    <div class="staticheaders">{term}<br>Dec 18, 2026</div>
    <div class="pagebodydiv">{message}{extra}</div></body></html>""")
    metadata = path.with_suffix(".meta")
    sidecar = json.loads(metadata.read_bytes())
    sidecar["content_hash"] = hashlib.sha256(path.read_bytes()).hexdigest()
    metadata.write_text(json.dumps(sidecar))


def test_a_dated_negative_lookup_cannot_remove_an_elective_or_certify_its_hours(tmp_path):
    degree = catalog(YEARS[0])
    no_listing(tmp_path)
    review = stage(tmp_path, degree, tmp_path / "empty-response.json")
    assert not review.entries
    assert checked(degree, review) == (0, 0, len(degree.courses))
    row = review.unavailable["CS 4472"]
    assert row.url == locator("201608", "CS 4472")[1]
    assert row.review_state == "unavailable"
    assert row.content_hash and row.retrieved_at and degree.courses["CS 4472"].credits == 3
    assert any("CS 4472" in rule.candidates for rule in degree.pathways["general"])
    row.effective_until = "Fall 2017"
    with pytest.raises(ValueError, match="unavailable"):
        checked(degree, review)


@pytest.mark.parametrize(
    "params",
    [
        {"title": "Sign in"},
        {"term": "Spring Semester 2017"},
        {"message": "Check back later"},
        {"extra": "<span>3.000 Credit hours</span>"},
        {"extra": '<div class="nttitle">Different course</div>'},
    ],
)
def test_do_not_confuse_a_broken_capture_with_a_dated_no_result(tmp_path, params):
    no_listing(tmp_path, **params)
    with pytest.raises(ValueError):
        capture(tmp_path, catalog(YEARS[0]))


def test_a_course_cannot_be_both_present_and_unavailable(tmp_path):
    degree = catalog(YEARS[0])
    no_listing(tmp_path)
    review = capture(tmp_path, degree)
    page(tmp_path, YEARS[0], "CS 4472", "3.000")
    review.entries = capture(tmp_path, degree).entries
    with pytest.raises(ValueError, match="cannot also"):
        checked(degree, review)


def test_every_reviewed_semester_has_individual_major_and_math_controls():
    for year in (y for y in YEARS if y <= CURRENT):
        path = DIRECTORY / f"{year}.json"
        review = SemesterCredits.model_validate_json(path.read_bytes())
        degree = catalog(year)
        same, different, missing = checked(degree, review)
        assert same + different + missing == len(degree.courses)
        assert {
            "CS 4850",
            "MATH 2345",
            "CS 3304" if year < "2018-2019" else "CS 3305",
        } <= review.entries.keys()
        assert all(row.content_hash and row.retrieved_at for row in review.entries.values())
        assert not set(review.entries) & set(review.unavailable)
    first = SemesterCredits.model_validate_json((DIRECTORY / "2016-2017.json").read_bytes())
    assert "CS 4472" in first.unavailable


@pytest.mark.parametrize("year", [y for y in YEARS if y <= CURRENT])
def test_credit_comparison_links_each_course_to_its_own_fall_and_publication(year):
    from fastapi.testclient import TestClient

    from apps.api.main import app

    r = TestClient(app).get(f"/catalogs/{year}/credit-checks")
    assert r.status_code == 200
    body = r.json()
    degree = catalog(year)
    assert body["year"] == year
    assert body["degree_version"] == degree.version
    path = DIRECTORY / f"{year}.json"
    assert body["semester_version"] == hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    assert list(body["courses"]) == sorted(degree.courses)
    for code, row in body["courses"].items():
        assert row["course"] == degree.courses[code].model_dump(mode="json")
        if degree.courses[code].detail_url:
            assert row["captured"] and len(row["content_hash"]) == 64
        else:
            assert row["captured"] is row["content_hash"] is None
        item = row["semester"]
        if item is not None:
            assert item["url"] == locator(year[:4] + "08", code)[1]
            if item["review_state"] == "checked":
                assert item["hours"] == sorted(
                    {row["course"]["credits"], *row["course"]["variable"]}
                )
    key = "CS 3304" if year < "2018-2019" else "CS 3305"
    assert body["courses"][key]["semester"]["hours"] == ([4] if key == "CS 3304" else [3])
    missing = {"2016-2017": "CS 4472", "2018-2019": "CS 4365"}
    if year in missing:
        entry = body["courses"][missing[year]]
        assert entry["course"]["credits"] == 3
        assert entry["semester"]["review_state"] == "unavailable"
        assert "hours" not in entry["semester"]
        assert any(missing[year] in r.candidates for r in degree.requirements("general"))
    if year == "2018-2019":
        assert any(
            "CS 4265" in lead.courses and "4365" in lead.question for lead in degree.review_leads
        )
        assert "CS 4265" not in body["courses"]


def test_missing_or_stale_comparison_cannot_leak_another_edition_or_break_audit(
    tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient

    from apps.api.main import app
    from packages.planner import semester

    monkeypatch.setattr(semester, "DIRECTORY", tmp_path)
    client = TestClient(app)
    path = f"/catalogs/{CURRENT}/credit-checks"
    assert client.get("/catalogs/missing/credit-checks").status_code == 404
    semester.compare_credits.cache_clear()
    try:
        body = client.get(path).json()
        assert body["semester_version"] is None
        assert all(r["semester"] is None for r in body["courses"].values())
        assert body["courses"]["CS 3305"]["captured"]
        page(tmp_path, CURRENT, "CS 3305", "2.000")
        dest = tmp_path / f"{CURRENT}.json"
        stage(tmp_path, catalog(CURRENT), dest)
        semester.compare_credits.cache_clear()
        row = client.get(path).json()["courses"]["CS 3305"]
        assert row["semester"]["review_state"] == "conflict"
        assert row["course"]["credits"] == 3
        assert row["semester"]["hours"] == [2]
        assert "programming" not in row
        dest.write_bytes((DIRECTORY / f"{YEARS[0]}.json").read_bytes())
        semester.compare_credits.cache_clear()
        assert client.get(path).status_code == 503
        assert client.get(f"/catalogs/{CURRENT}").status_code == 200
        assert client.post("/audit", json={"year": CURRENT, "attempts": []}).status_code == 200
    finally:
        semester.compare_credits.cache_clear()
