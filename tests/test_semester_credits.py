"""Published degree and semester evidence are compared by edition, code and allowed hours."""

import hashlib
import json

import pytest

from packages.planner.catalog import CURRENT, YEARS, catalog
from packages.planner.semester import DIRECTORY, SemesterCredits, checked, locator
from scripts.semester_credits import capture, stage


def page(folder, year, course, label, name="Synthetic course", term=None, stamp=None):
    stamp = stamp or year[:4] + "08"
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


def test_reviewed_semesters_need_the_original_later_terms_as_well_as_fall(tmp_path, monkeypatch):
    from scripts import semester_credits

    monkeypatch.setattr(semester_credits, "DIRECTORY", tmp_path)
    degree = catalog(CURRENT)
    fall = page(tmp_path, CURRENT, "CSE 3801", "2.000")
    spring = page(
        tmp_path, CURRENT, "CSE 3801", "2.000", term="Spring Semester 2027", stamp="202701"
    )
    file = tmp_path / (CURRENT + ".json")
    reviewed = stage(tmp_path, degree, file)
    assert semester_credits.verify(tmp_path, degree) == reviewed
    spring.unlink()
    with pytest.raises(ValueError, match="differs"):
        semester_credits.verify(tmp_path, degree)
    assert fall.exists() and SemesterCredits.model_validate_json(file.read_bytes()) == reviewed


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


# Reviewed against the returned term and course detail, including both language prefixes.
BLANK_LISTINGS = {
    ("CS 4472", "Fall 2016"),
    ("CS 4472", "Spring 2017"),
    ("CS 4472", "Summer 2017"),
    ("CS 4365", "Fall 2018"),
    ("CS 4365", "Spring 2019"),
    ("CS 4365", "Summer 2019"),
    ("CHIN 1002", "Fall 2018"),
    ("CHNS 1002", "Spring 2019"),
    ("CHNS 1002", "Summer 2019"),
}


@pytest.mark.parametrize(
    "year,count",
    [
        ("2016-2017", 114),
        ("2017-2018", 114),
        ("2018-2019", 121),
        ("2019-2020", 118),
        ("2020-2021", 119),
        ("2021-2022", 112),
        ("2022-2023", 112),
        ("2023-2024", 113),
        ("2024-2025", 126),
        ("2025-2026", 144),
        ("2026-2027", 158),
    ],
)
def test_credit_comparison_links_each_course_to_all_three_terms_and_publication(year, count):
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
    assert len(body["courses"]) == count
    for code, row in body["courses"].items():
        assert row["course"] == degree.courses[code].model_dump(mode="json")
        if degree.courses[code].detail_url:
            assert row["captured"] and len(row["content_hash"]) == 64
        else:
            assert row["captured"] is row["content_hash"] is None
        terms = [row["semester"], *row["later_terms"]]
        expected = {
            "Fall " + year[:4]: year[:4] + "08",
            "Spring " + year[-4:]: year[-4:] + "01",
            "Summer " + year[-4:]: year[-4:] + "05",
        }
        assert [s["effective_from"] for s in terms] == list(expected)
        for source in terms:
            term = source["effective_from"]
            assert source["effective_until"] == term
            assert source["url"] == locator(expected[term], code)[1]
            assert source["retrieved_at"] and len(source["content_hash"]) == 64
            if (code, term) in BLANK_LISTINGS:
                assert source["review_state"] == "unavailable"
                assert "hours" not in source
            else:
                assert source["review_state"] == "checked"
                assert source["hours"] == sorted(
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
        candidate = any(missing[year] in r.candidates for r in degree.requirements("general"))
        assert candidate == (year == "2016-2017")
    if year == "2018-2019":
        assert any(
            "CS 4365" in lead.courses and "4265" in lead.question for lead in degree.review_leads
        )
        for code, expected in {
            "CS 4265": [3, 3, 3],
            "CS 4365": [None, None, None],
            "CHIN 1002": [None, 3, 3],
            "CHNS 1002": [3, None, None],
        }.items():
            course = body["courses"][code]
            terms = [course["semester"], *course["later_terms"]]
            assert [r["url"] for r in terms] == [
                locator(t, code)[1] for t in ("201808", "201901", "201905")
            ]
            assert [r.get("hours", [None])[0] for r in terms] == expected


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


def three_terms(tmp_path):
    degree = catalog(CURRENT)
    page(tmp_path, CURRENT, "CS 3305", "3.000")
    page(tmp_path, CURRENT, "CS 3305", "4.000", term="Spring Semester 2027", stamp="202701")
    page(tmp_path, CURRENT, "CS 3305", "3.000", term="Summer Semester 2027", stamp="202705")
    return degree, stage(tmp_path, degree, tmp_path / "review.json")


def test_a_changed_spring_listing_neither_rewrites_the_degree_nor_inflates_the_fall_count(tmp_path):
    degree, review = three_terms(tmp_path)
    assert checked(degree, review) == (1, 0, len(degree.courses) - 1)
    assert degree.courses["CS 3305"].credits == 3
    assert review.entries["CS 3305"].effective_from == "Fall 2026"
    assert review.entries["CS 3305"].hours == [3]
    spring, summer = review.later_terms["CS 3305"]
    assert spring.hours == [4] and spring.review_state == "conflict"
    assert summer.hours == [3] and summer.review_state == "checked"
    assert spring.url == locator("202701", "CS 3305")[1]
    assert summer.url == locator("202705", "CS 3305")[1]
    assert capture(tmp_path, degree) == review


@pytest.mark.parametrize(
    "fault",
    [
        "reordered",
        "repeated",
        "other year",
        "absent fall",
        "rewritten",
        "url",
        "wrong course",
        "unknown term",
    ],
)
def test_later_terms_require_their_own_identity_and_same_year_fall_record(tmp_path, fault):
    degree, review = three_terms(tmp_path)
    key = "CS 3305"
    rows = review.later_terms[key]
    match fault:
        case "reordered":
            rows.reverse()
        case "repeated":
            rows[1] = rows[0]
        case "other year":
            rows[0].effective_from = "Spring 2028"
        case "absent fall":
            review.entries.clear()
        case "rewritten":
            rows[0].hours = [3]
        case "url":
            rows[1].url = rows[0].url
        case "wrong course":
            review.later_terms = {"CS 3304": rows}
        case "unknown term":
            rows[0].effective_from = "May 2027"
    with pytest.raises(ValueError):
        checked(degree, review)


def test_later_lookups_keep_a_blank_response_separate_from_three_hour_credit():
    from packages.planner.semester import compare_credits

    entry = compare_credits("2016-2017").courses["CS 4472"]
    assert entry.course.credits == 3
    all_terms = [entry.semester, *entry.later_terms]
    assert [s.effective_from for s in all_terms] == ["Fall 2016", "Spring 2017", "Summer 2017"]
    assert all(s.review_state == "unavailable" and not hasattr(s, "hours") for s in all_terms)
    assert len({s.source_id for s in all_terms}) == len({s.url for s in all_terms}) == 3
