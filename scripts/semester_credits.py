"""Cross-check degree course hours against dated Owl Express listings."""

import argparse
from pathlib import Path

from packages.planner.catalog import YEARS, Edition, catalog
from packages.planner.semester import (
    DIRECTORY,
    Listing,
    SemesterCredits,
    academic_terms,
    checked,
    listing,
    locator,
    term_for,
    unavailable_listing,
)
from scripts.owl_evidence import course_detail, empty_result, read_detail


def capture(folder: Path, degree: Edition) -> SemesterCredits:
    """Compare the opening fall and any later lookups for the same course and edition."""
    fall, spring, summer = academic_terms(degree.year)
    review = SemesterCredits(edition=degree.year, entries={})
    for code in sorted(degree.courses):
        for semester in (fall, spring, summer):
            key, _ = locator(semester, code)
            path = folder / (key.replace(".", "-") + ".html")
            if not path.exists():
                if semester == fall:
                    break
                continue
            raw, stamp, digest = read_detail(folder, semester, code)
            term = term_for(semester)
            if empty_result(raw, term):
                row = unavailable_listing(degree, code, stamp, digest, semester=semester)
            else:
                title, hours, _ = course_detail(raw, code, term)
                row = listing(degree, code, title, hours, stamp, digest, semester=semester)
            if semester != fall:
                review.later_terms.setdefault(code, []).append(row)
            elif isinstance(row, Listing):
                review.entries[code] = row
            else:
                review.unavailable[code] = row
    return review


def stage(folder: Path, degree: Edition, candidate: Path) -> SemesterCredits:
    review = capture(folder, degree)
    if not review.entries and not review.unavailable:
        raise ValueError(f"No dated course detail pages for Fall {degree.year[:4]}")
    checked(degree, review)
    with candidate.open("x", encoding="utf-8") as f:
        f.write(review.model_dump_json(indent=2) + "\n")
    return review


def verify(folder: Path, degree: Edition) -> SemesterCredits:
    review = SemesterCredits.model_validate_json((DIRECTORY / (degree.year + ".json")).read_bytes())
    if capture(folder, degree) != review:
        raise ValueError("The semester evidence differs. Stage a new candidate for review.")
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
            review = verify(args.folder, degree)
        matches, different, missing = checked(degree, review)
        print(
            f"{args.year} · {matches} match · {different} differ · {missing} without fall hours"
            f" · {sum(map(len, review.later_terms.values()))} later checks"
        )
        for code, row in review.unavailable.items():
            print(code, row.finding)
        for code, row in review.entries.items():
            if row.review_state != "checked":
                print(code, row.finding)
        for code, rows in review.later_terms.items():
            for row in rows:
                if row.review_state != "checked":
                    print(code, row.effective_from, row.finding)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
