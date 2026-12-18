"""Extract and recheck course credit values against a KSU archive, offline."""

import argparse
import csv
import hashlib
import io
import json
import re
from bisect import bisect_right
from collections import defaultdict
from itertools import accumulate
from pathlib import Path
from subprocess import SubprocessError

from pydantic import ValidationError

from packages.planner.catalog import CURRENT, DATA, YEARS, Edition, Source, catalog, course_id
from packages.planner.course_pages import PageDirectory, load_pages
from packages.planner.directory import (
    DIRECTORY,
    CourseHeading,
    CreditDirectory,
    CreditEntry,
    CreditManifest,
    directed_studies,
    load_directory,
)
from packages.planner.records import LEARNING_SUPPORT, REPEATS
from scripts.catalogs import SOURCES, Facts, reviewed_courses
from scripts.course_evidence import pages_of, read_pdf

# Start a new segment at every heading, including a title repeated in a prerequisite.
# Never let the next course's credit line complete the previous one.
HEADING = re.compile(r"^(Phys|[A-Z]{2,6}) *([1-4]\d{3}[A-Z]?|09\d\d) *: *", re.MULTILINE)
CREDITS = re.compile(
    r"^(?:[0-9 \-().,a-z]{1,110}\b(?:Class|Laboratory) Hours?\s+)?"
    r"(?:variable\s+)?\(?(\d{1,2}(?:\s*(?:-|to|, | or | and |/)\s*\d{1,2})*)\)?[.,]?"
    r"(?:\s+variable)?(?:\s+(?:credit )?hours)?\s+Credit\s+Hours?\.?\s*$",
    re.IGNORECASE | re.MULTILINE,
)
BAD_TITLE = re.compile(
    r"(?:credit|laboratory|class) hours?|prerequisite:|description:|[A-Z]{2,6} *\d{4}[A-Z]? *:",
    re.IGNORECASE,
)


def separate_credit_line(fragment: str) -> str:
    """Recover a joined title and an explicit optional-credit note in the KSU archive."""
    fragment = re.sub(
        r"(?<=[A-Za-z])(?=\d{1,2}(?:-\d{1,2})?\s+(?:Class|Credit)\s+Hours?\b)",
        "\n",
        fragment,
    )
    return re.sub(
        r"\b1 \(may be elected as 0 hours after taken\s+twice\) Credit Hours\b",
        "0 or 1 Credit Hours",
        fragment,
    )


UNKNOWN_HOURS = re.compile(
    r"^(.{1,146}?)\n+(?:[\d -]+ (?:Class|Credit) Hours?\b|Prerequisite:)", re.DOTALL
)
AUDIT_HOURS = re.compile(
    r"^(.{1,146}?)\n+(?:0 Class Hours 0 Laboratory Hours )?"
    r"variable 3-12 audit hours, but 0 billing\s+hours Credit\s+Hours\b",
    re.DOTALL,
)


def extract(
    text: str, source: Source, first: int, last: int
) -> tuple[dict[str, CreditEntry], dict[str, CourseHeading | None]]:
    pages = pages_of(text, source)
    if not 1 <= first <= last <= len(pages):
        raise ValueError("Check the page range for the course descriptions")
    section = pages[first - 1 : last]
    ends = list(accumulate(len(page) + 1 for page in section))
    body = "\n".join(section)
    headers = list(HEADING.finditer(body))
    options = defaultdict(list)
    headings = defaultdict(list)
    for i, m in enumerate(headers):
        code = m[1].upper() + " " + m[2]
        if m[2].startswith("0") and code not in LEARNING_SUPPORT:
            continue
        choices = options[code]
        stop = headers[i + 1].start() if i + 1 < len(headers) else len(body)
        fragment = body[m.end() : min(stop, m.end() + 365)]
        page = first + bisect_right(ends, m.start())
        if unclear := UNKNOWN_HOURS.match(fragment):
            title = " ".join(unclear[1].split())
            if title and not BAD_TITLE.search(title):
                headings[code].append(CourseHeading(title=title, page=page))
        # Billing units alone cannot establish the academic value of an audit.
        if audit := AUDIT_HOURS.match(fragment):
            title = " ".join(audit[1].split())
            description = body[m.end() : min(stop, m.end() + 2000)]
            if (
                title
                and not BAD_TITLE.search(title)
                and re.search(r"\bnoncredit/no-cost\s+audit course\b", description)
            ):
                choices.append(CreditEntry(title=title, hours=[0], page=page))
            continue
        match = CREDITS.search(fragment)
        if not match or match.start() == 0:
            fragment = separate_credit_line(fragment)
            match = CREDITS.search(fragment)
        if not match:
            continue
        title = " ".join(fragment[: match.start()].split())
        if BAD_TITLE.search(title):
            continue
        values = match[1].lower()
        if re.fullmatch(r"\d+ *(?:-|to) *\d+", values):
            lo, hi = map(int, re.split(r" *(?:-|to) *", values))
            hours = list(range(lo, hi + 1))
        else:
            hours = [int(n) for n in re.findall(r"\d+", values)]
        try:
            row = CreditEntry(title=title, hours=hours, page=page)
        except ValidationError:
            continue
        choices.append(row)
    result = {
        code: rows[0] for code, rows in options.items() if rows and all(r == rows[0] for r in rows)
    }
    if not result:
        raise ValueError("No clear course entries in the reviewed range")
    return result, {
        code: headings[code][0] if len(headings[code]) == 1 and not options[code] else None
        for code in sorted(options.keys() - result.keys())
    }


BUSINESS_ONLY = re.compile(
    r"(?:\b(?:Co-op|Internship)\s+credit\s+can\s+be\s+used\s+only|\bThis\s+course\s+may\s+only\s+be\s+used)"
    r"\s+in\s+the\s+[“\"]?(?P<scope>Business\s+Electives)[”\"]?(?:\s+area)?\s+of\s+(?:a|the)\s+BBA\b",
    re.IGNORECASE,
)


NON_STEM = re.compile(r"\bnot\s+allowed\s+for\s+(?P<scope>STEM\s+majors)\b", re.IGNORECASE)


def restrictions(
    text: str, source: Source, first: int, last: int, phrase: re.Pattern[str]
) -> dict[str, int]:
    """The restriction can be on the page following the credit line."""
    pages = pages_of(text, source)[first - 1 : last]
    ends = list(accumulate(len(page) + 1 for page in pages))
    body = "\n".join(pages)
    headers = list(HEADING.finditer(body))
    limits = {}
    for i, heading in enumerate(headers):
        stop = headers[i + 1].start() if i + 1 < len(headers) else len(body)
        if hit := phrase.search(body, heading.end(), stop):
            code = heading[1].upper() + " " + heading[2]
            if code in limits:
                raise ValueError(f"Check the duplicate credit restriction for {code}")
            limits[code] = first + bisect_right(ends, hit.start("scope"))
    return limits


def business_restrictions(text: str, source: Source, first: int, last: int) -> dict[str, int]:
    return restrictions(text, source, first, last, BUSINESS_ONLY)


def encode(entries: dict[str, CreditEntry]) -> bytes:
    target = io.StringIO()
    writer = csv.writer(target, lineterminator="\n")
    writer.writerow(["course", "title", "hours", "page"])
    for code, e in sorted(entries.items()):
        writer.writerow([code, e.title, "|".join(map(str, e.hours)), e.page])
    return target.getvalue().encode()


def archive(year: str) -> Source | None:
    details = Facts.model_validate_json((SOURCES / f"{year}.json").read_bytes()).course_details
    return details.sources.get("courses." + year) if details else None


def publication(degree: Edition) -> Source:
    match = archive(degree.year)
    if not match or match.format != "PDF" or match.review_state != "checked":
        raise ValueError(f"No reviewed PDF for {degree.year}")
    return match


def verify_grants(book: PageDirectory) -> None:
    """Keep the small form lookup synchronized with the reviewed original."""
    degree = catalog(book.edition)
    if overlap := book.entries.keys() & degree.courses.keys():
        raise ValueError(f"Use named degree entries for {sorted(overlap)}")
    used = {
        course_id(entry.detail_url, degree.year, code)
        for code, entry in degree.courses.items()
        if entry.detail_url
    }
    if any(course_id(e.source.url, book.edition, c) in used for c, e in book.entries.items()):
        raise ValueError(f"Duplicate named course link in {degree.year}")
    rules = {code: grant for code, row in book.entries.items() if (grant := row.repeat(code))}
    if rules != REPEATS.get(book.edition, {}):
        raise ValueError(f"Review topic credit rules for {book.edition}")


def verify(book: CreditDirectory, degree: Edition):
    source = publication(degree)
    actual = book.manifest.source
    if book.manifest.topic_hours.keys() & degree.courses.keys():
        raise ValueError("Review named degree credit separately from open topic awards")
    if (actual.content_hash, actual.retrieved_at, actual.url) != (
        source.content_hash,
        source.retrieved_at,
        source.url,
    ):
        raise ValueError("Check the original edition and digest")
    missing = degree.courses.keys() - book.entries.keys()
    if missing:
        facts = Facts.model_validate_json((SOURCES / f"{degree.year}.json").read_bytes())
        reviewed = reviewed_courses(facts)
        for code in missing:
            course = degree.courses[code]
            if course != reviewed.get(code) or not course.detail_url:
                raise ValueError(f"Missing reviewed course page for {code}")
            # A named course absent from the PDF needs its own same-edition Acalog page.
            course_id(course.detail_url, degree.year, code)
    for code in degree.courses.keys() & book.entries.keys():
        course, entry = degree.courses[code], book.entries[code]
        if (
            entry.title != course.title
            or entry.hours != sorted({course.credits, *course.variable})
            or course.detail_url != actual.url + f"#page={entry.page}"
        ):
            raise ValueError(f"Recheck the printed course entry for {code} in {degree.year}")


def generate(path: Path, degree: Edition, first: int, last: int) -> CreditDirectory:
    source, text = read_pdf(path, degree.year, publication(degree))
    entries, unresolved = extract(text, source, first, last)
    source = source.model_copy(
        update={
            "source_id": "hours." + degree.year,
            "locator": f"Undergraduate course descriptions / PDF pp. {first}–{last}",
            "finding": "Printed titles, hours, BBA-only uses and express STEM exclusions. Other restrictions and course equivalence require review.",
        }
    )
    manifest = CreditManifest(
        source=source,
        first=first,
        last=last,
        content_hash=hashlib.sha256(encode(entries)).hexdigest(),
        count=len(entries),
        unresolved=unresolved,
        directed_study=directed_studies(entries, unresolved),
        business_only=business_restrictions(text, source, first, last),
        non_stem=restrictions(text, source, first, last, NON_STEM),
    )
    book = CreditDirectory(manifest=manifest, entries=entries)
    verify(book, degree)
    return book


def verify_pdf(pdf: Path, degree: Edition, book: CreditDirectory) -> None:
    # Topic listings have their own dated HTML replay in owl_evidence.
    m = book.manifest
    primary = book.model_copy(update={"manifest": m.model_copy(update={"topic_hours": {}})})
    if generate(pdf, degree, m.first, m.last) != primary:
        raise ValueError("Mismatch with the original PDF. Review a new candidate.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-zero", action="store_true", help="Rebuild the zero-hour lookup")
    parser.add_argument("--year", choices=YEARS)
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--pages", type=int, nargs=2, metavar=("FIRST", "LAST"))
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    if (
        args.pdf
        and not args.year
        or args.candidate
        and not (args.pages and args.pdf)
        or args.pages
        and not args.candidate
    ):
        parser.error(
            "For a new supplement use --year --pdf --pages --candidate. For a PDF check use --year --pdf."
        )
    if args.write_zero and args.year:
        parser.error("The zero-hour lookup requires all available indexes")
    zero = {}
    try:
        for year in [args.year] if args.year else YEARS:
            degree = catalog(year)
            if args.candidate:
                book = generate(args.pdf, degree, *args.pages)
                base = args.candidate
                base.mkdir(exist_ok=True, parents=True)
                meta, csv_path = base / f"{year}.json", base / f"{year}.csv"
                if meta.exists() or csv_path.exists():
                    parser.error("Use a new candidate location")
                with csv_path.open("xb") as data:
                    data.write(encode(book.entries))
                with meta.open("x") as out:
                    out.write(book.manifest.model_dump_json(indent=2) + "\n")
            elif not args.pdf and not archive(year):
                if year not in REPEATS and not (DIRECTORY / f"{year}.pages.json").is_file():
                    print(f"{year} · no additional course pages")
                    continue
                book = load_pages(year, DIRECTORY)
                verify_grants(book)
            else:
                book = load_directory(year, DIRECTORY)
                verify(book, degree)
                if args.pdf:
                    verify_pdf(args.pdf, degree, book)
            zero[year] = {
                code: "only" if entry.hours == [0] else "optional"
                for code, entry in book.entries.items()
                if 0 in entry.hours
            }
            if isinstance(book, PageDirectory):
                print(f"{year} · {len(book.entries)} additional course pages")
            else:
                print(
                    f"{year} · {book.manifest.count} entries · {len(book.manifest.unresolved)} headings to review"
                )
        if not args.year:
            index = DATA / "zero_hours.json"
            expected = (
                json.dumps({"active": CURRENT, "editions": zero}, indent=2, sort_keys=True) + "\n"
            )
            if args.write_zero:
                index.write_text(expected)
            elif not index.exists() or index.read_text() != expected:
                parser.error("Rebuild zero-hour choices with make rebuild")
    except (OSError, ValueError, csv.Error, SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
