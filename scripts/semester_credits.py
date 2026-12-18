"""Cross-check degree course hours against a separate Fall Owl Express listing."""

import argparse
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup
from pydantic import Field, StrictInt

from packages.planner.catalog import DATA, YEARS, Edition, Source, catalog
from packages.planner.records import CourseCode, Model
from scripts.owl_evidence import course_detail, locator, read_detail, term_for

DIRECTORY = DATA / "sources" / "semester_credits"


class Listing(Source):
    title: str = Field(min_length=1, max_length=200)
    hours: list[StrictInt] = Field(min_length=1, max_length=19)


class SemesterCredits(Model):
    edition: str
    entries: dict[CourseCode, Listing]
    unavailable: dict[CourseCode, Source] = Field(
        default_factory=dict, exclude_if=lambda rows: not rows
    )


def listing(
    degree: Edition, course: str, title: str, hours: list[int], retrieved: str, digest: str
) -> Listing:
    if (
        course not in degree.courses
        or hours != sorted(set(hours))
        or not hours
        or min(hours) < 0
        or max(hours) > 18
        or not digest
        or not retrieved
        or datetime.fromisoformat(retrieved).tzinfo is None
    ):
        raise ValueError(f"Check the dated credit entry for {course}")
    semester = degree.year[:4] + "08"
    key, url = locator(semester, course)
    term = term_for(semester)
    expected = degree.courses[course]
    values = sorted({expected.credits, *expected.variable})
    same = hours == values
    return Listing(
        source_id=key + ".hours",
        url=url,
        edition=degree.year,
        locator=f"Owl Express · {course} · {term} credit hours",
        retrieved_at=retrieved,
        content_hash=digest,
        effective_from=term,
        effective_until=term,
        review_state="checked" if same else "conflict",
        format="HTML",
        title=title,
        hours=hours,
        finding="The semester and catalog credit options agree."
        if same
        else (
            f"The catalog allows {', '.join(map(str, values))} hours. "
            f"The semester record lists {', '.join(map(str, hours))}. Confirm the award with KSU."
        ),
    )


def _empty_result(raw: bytes, term: str) -> bool:
    marker = "No course to display"
    if marker.encode() not in raw:
        return False
    page = BeautifulSoup(raw, "html.parser")
    headers = page.select(".staticheaders")
    return bool(
        len(headers) == 1
        and next(headers[0].stripped_strings, "") == term.replace(" ", " Semester ")
        and page.title
        and page.title.get_text(strip=True) == "Detailed Course Information"
        and (body := page.select_one(".pagebodydiv"))
        and marker in body.stripped_strings
        and not page.select(".nttitle")
        and "Credit hours" not in page.get_text()
    )


def _missing(degree: Edition, code: str, stamp: str | None, digest: str | None) -> Source:
    if (
        code not in degree.courses
        or not stamp
        or not digest
        or datetime.fromisoformat(stamp).tzinfo is None
    ):
        raise ValueError(f"Check the missing listing for {code}")
    semester = degree.year[:4] + "08"
    key, url = locator(semester, code)
    term = term_for(semester)
    return Source(
        source_id=key + ".hours",
        url=url,
        edition=degree.year,
        locator=f"Owl Express · {code} · {term} course detail request",
        retrieved_at=stamp,
        content_hash=digest,
        effective_from=term,
        effective_until=term,
        review_state="unavailable",
        format="HTML",
        finding="No semester entry was displayed. The degree option is unchanged.",
    )


def capture(folder: Path, degree: Edition) -> SemesterCredits:
    """Read only named courses from this term. Preserve the catalog as a separate authority."""
    semester = degree.year[:4] + "08"
    entries = {}
    unavailable = {}
    for code in sorted(degree.courses):
        key, _ = locator(semester, code)
        path = folder / (key.replace(".", "-") + ".html")
        if not path.exists():
            continue
        raw, stamp, digest = read_detail(folder, semester, code)
        if _empty_result(raw, term_for(semester)):
            unavailable[code] = _missing(degree, code, stamp, digest)
            continue
        title, hours, _ = course_detail(raw, code, term_for(semester))
        entries[code] = listing(degree, code, title, hours, stamp, digest)
    return SemesterCredits(edition=degree.year, entries=entries, unavailable=unavailable)


def checked(degree: Edition, review: SemesterCredits) -> tuple[int, int, int]:
    """Rebuild all derived metadata and flag a stale comparison after a catalog change."""
    if degree.year != review.edition:
        raise ValueError("Semester comparison belongs to a different catalog")
    if review.entries.keys() & review.unavailable.keys():
        raise ValueError("A listing cannot also be unavailable")
    for code, source in review.unavailable.items():
        if source != _missing(degree, code, source.retrieved_at, source.content_hash):
            raise ValueError(f"Check unavailable semester source for {code}")
    matches = 0
    for code, entry in review.entries.items():
        expected = listing(
            degree, code, entry.title, entry.hours, entry.retrieved_at, entry.content_hash
        )
        if entry != expected:
            raise ValueError(f"Review changed semester evidence for {code} in {degree.year}")
        matches += int(entry.review_state == "checked")
    total = len(review.entries)
    return matches, total - matches, len(degree.courses) - total


def stage(folder: Path, degree: Edition, candidate: Path) -> SemesterCredits:
    review = capture(folder, degree)
    if not review.entries and not review.unavailable:
        raise ValueError(f"No dated course detail pages for Fall {degree.year[:4]}")
    checked(degree, review)
    with candidate.open("x", encoding="utf-8") as f:
        f.write(review.model_dump_json(indent=2) + "\n")
    return review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="Local folder with public course details and metadata"
    )
    parser.add_argument("--year", choices=YEARS, required=True)
    parser.add_argument(
        "--candidate", type=Path, help="Write a separate candidate for manual comparison"
    )
    args = parser.parse_args()
    try:
        degree = catalog(args.year)
        if args.candidate:
            review = stage(args.folder, degree, args.candidate)
        else:
            review = SemesterCredits.model_validate_json(
                (DIRECTORY / (args.year + ".json")).read_bytes()
            )
            if capture(args.folder, degree) != review:
                raise ValueError("The semester evidence differs. Stage a new candidate for review.")
        matches, different, missing = checked(degree, review)
        print(
            f"{args.year} · {matches} match · {different} differ · {missing} without a semester check"
        )
        for code, row in review.unavailable.items():
            print(code, row.finding)
        for code, row in review.entries.items():
            if row.review_state != "checked":
                print(code, row.finding)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
