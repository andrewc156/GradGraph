"""Recheck each BSCS edition against a local collection of original public captures."""

import argparse
from pathlib import Path
from subprocess import SubprocessError

from packages.planner.catalog import YEARS, catalog
from packages.planner.course_pages import load_pages
from packages.planner.directory import load_directory
from packages.planner.records import REPEATS
from packages.planner.semester import checked, programming_reviews
from scripts import (
    course_directory,
    course_evidence,
    course_pages,
    programming_grades,
    publication_evidence,
    semester_credits,
    topic_evidence,
)
from scripts.catalogs import SOURCES, Facts


def replay(folder: Path, year: str) -> str:
    degree = catalog(year)
    facts = Facts.model_validate_json((SOURCES / f"{year}.json").read_bytes())
    for kind in ("degree", "core", "policies", "graduation", "grading"):
        page = folder / "publications" / year / f"{kind}.txt"
        publication_evidence.review(page, kind, facts)

    primary = programming_grades.course_path(folder, year)
    prefix = f"y{year[2:4]}_"
    supplement = (
        primary != folder
        and facts.course_details
        and any(not entry.page for entry in facts.course_details.entries.values())
    )
    entries = course_evidence.recover(
        primary, facts, prefix, supplement=folder if supplement else None
    )
    if missing := course_evidence.verify(entries, facts):
        raise ValueError(f"Missing original course descriptions for {', '.join(missing)}")

    if primary == folder:
        pages = load_pages(year)
        course_directory.verify_grants(pages)
        course_pages.compare(folder / "wider" / year, pages)
        extra = f"{len(pages.entries)} additional course pages"
    else:
        directory = load_directory(year)
        course_directory.verify_pdf(primary, degree, directory)
        _, text = course_evidence.read_pdf(primary, year, course_directory.publication(degree))
        if topic_evidence.recover(text, directory) != REPEATS.get(year):
            raise ValueError("Repeatable credit differs from the archive")
        extra = f"{len(directory.entries)} indexed PDF entries"

    credits = semester_credits.verify(folder, degree)
    checked(degree, credits)
    autumn = list(credits.entries.values()) + list(credits.unavailable.values())
    later = [v for values in credits.later_terms.values() for v in values]
    if len(autumn) + len(later) != 3 * len(degree.courses):
        raise ValueError("Expected three dated lookups per degree course")
    responses = autumn + later
    blank = sum(r.review_state == "unavailable" for r in responses)
    conflicts = sum(r.review_state == "conflict" for r in responses)
    grades = programming_grades.replay(primary, folder, degree)
    if grades != programming_reviews().get(year):
        raise ValueError("Review the programming grade changes")
    return (
        f"{year} · 5 articles · {len(entries.entries)} named courses · {extra} · "
        f"{len(responses)} semester pages ({blank} blank, {conflicts} different hours) · "
        f"{len(grades)} programming comparisons"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--year", choices=YEARS)
    args = parser.parse_args()
    for year in [args.year] if args.year else YEARS:
        try:
            print(replay(args.folder, year), flush=True)
        except (OSError, KeyError, TypeError, ValueError, SubprocessError, StopIteration) as exc:
            parser.error(f"{year} · {exc}")


if __name__ == "__main__":
    main()
