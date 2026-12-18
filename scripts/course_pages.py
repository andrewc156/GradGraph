"""Replay selected KSU course descriptions from individually captured catalog pages."""

import argparse
import json
import re
from pathlib import Path

from packages.planner.catalog import YEARS
from packages.planner.course_pages import PageDirectory, PageEntry, load_pages, page_digest
from packages.planner.records import normalize_course
from scripts.course_directory import BUSINESS_ONLY, HEADING, NON_STEM, extract, verify_grants
from scripts.course_evidence import evidence, pages_of
from scripts.topic_evidence import topic_rule


def inspect(path: Path, year: str, code: str) -> PageEntry:
    if path.stat().st_size > 5 * 1024**2 or path.with_suffix(".meta").stat().st_size > 1024**2:
        raise ValueError("Use a single course entry and dated metadata")
    raw = path.read_bytes()
    source = evidence(path, raw, year, code)
    text = raw.decode("utf-8")
    pages = pages_of(text, source)
    if len(pages) != 1 or len(list(HEADING.finditer(pages[0]))) != 1:
        raise ValueError(f"Expected one course heading on the page for {code}")
    entries, unknown = extract(text, source, 1, 1)
    if unknown or set(entries) != {code}:
        raise ValueError(f"Expected a full course entry for {code}")
    row = entries[code]
    header = HEADING.search(pages[0])
    body = pages[0][header.end() :]
    # Catalog navigation follows a second copy of the course action toolbar.
    body = re.split(r"\n(?:Add to Portfolio|Print-Friendly Page|Add to My Favorites)\b", body, 1)[0]
    grant = topic_rule(body)
    source.finding = (
        "Published title, hours and credit restrictions. Confirm enrollment separately."
    )
    return PageEntry(
        title=row.title,
        hours=row.hours,
        source=source,
        business_only=bool(BUSINESS_ONLY.search(body)),
        non_stem=bool(NON_STEM.search(body)),
        repeat_condition=grant[0] if grant else None,
    )


def compare(folder: Path, book: PageDirectory) -> None:
    for code, expected in book.entries.items():
        path = folder / (code.replace(" ", "") + ".txt")
        actual = inspect(path, book.edition, code)
        # Only an explicit review changes partial to checked.
        actual.source.review_state = expected.source.review_state
        if actual != expected:
            raise ValueError(f"Review {code} in {book.edition} against the original capture")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", choices=YEARS)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--package",
        type=Path,
        nargs=2,
        metavar=("REVIEWED", "OUTPUT"),
        help="Recheck an explicitly reviewed candidate and package a new credit index",
    )
    mode.add_argument(
        "--candidate", type=Path, help="Write unreviewed entries only, without changing the app"
    )
    args = parser.parse_args()
    try:
        if args.candidate:
            entries = {}
            for path in sorted(args.folder.glob("*.txt")):
                code = normalize_course(path.stem)
                if code in entries or code.replace(" ", "") != path.stem:
                    raise ValueError("Use one file per course, such as AMST3740.txt")
                entries[code] = inspect(path, args.year, code).model_dump(mode="json")
            if not entries:
                raise ValueError("Supply the individual rendered course pages")
            with args.candidate.open("x") as dest:
                json.dump(entries, dest, ensure_ascii=False, indent=2)
                dest.write("\n")
            print(f"{len(entries)} entries for review")
        elif args.package:
            reviewed, output = args.package
            rows = json.loads(reviewed.read_bytes())
            if not isinstance(rows, dict):
                raise ValueError("Use a reviewed mapping of course codes to entries")
            entries = {code: PageEntry.model_validate(row) for code, row in sorted(rows.items())}
            if any(normalize_course(key) != key for key in entries):
                raise ValueError("Use normalized course codes")
            book = PageDirectory(edition=args.year, entries=entries, digest=page_digest(entries))
            compare(args.folder, book)
            with output.open("x") as dest:
                dest.write(book.model_dump_json(indent=2) + "\n")
            print(f"{len(entries)} reviewed course pages packaged")
        else:
            book = load_pages(args.year)
            verify_grants(book)
            compare(args.folder, book)
            print(f"{args.year} · {len(book.entries)} additional course pages verified")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
