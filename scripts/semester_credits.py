"""Cross-check degree course hours against a separate Fall Owl Express listing."""

import argparse
from pathlib import Path

from bs4 import BeautifulSoup

from packages.planner.catalog import YEARS, Edition, catalog
from packages.planner.semester import (
    DIRECTORY,
    SemesterCredits,
    checked,
    listing,
    locator,
    term_for,
    unavailable_listing,
)
from scripts.owl_evidence import course_detail, read_detail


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
            unavailable[code] = unavailable_listing(degree, code, stamp, digest)
            continue
        title, hours, _ = course_detail(raw, code, term_for(semester))
        entries[code] = listing(degree, code, title, hours, stamp, digest)
    return SemesterCredits(edition=degree.year, entries=entries, unavailable=unavailable)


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
