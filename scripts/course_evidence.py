"""Cross-check one edition's course descriptions against a local KSU PDF or rendered pages."""

import argparse
import hashlib
import json
import re
from bisect import bisect_right
from itertools import accumulate
from pathlib import Path
from subprocess import SubprocessError, run
from unicodedata import normalize
from urllib.parse import urlsplit

from packages.planner.catalog import (
    EDITIONS,
    YEARS,
    CourseDirectory,
    CourseEntry,
    Source,
    course_id,
)
from scripts.catalogs import SOURCES, Facts
from scripts.import_catalog import TIMESTAMP, check_institution, check_publication

HEADER = re.compile(
    r"^([A-Z]{2,6})\s*([1-4]\d{3}[A-Z]?|09\d\d) *: *([^\n]{1,146}?(?:\n[^\n]{1,125}?){0,2}?)"
    r"\s+(?:[0-9-]+ Class Hours?\s+[0-9-]+ Laboratory Hours?\s+)?"
    r"(?:variable\s+)?(\d+(?: *- *\d+| +or +\d+)?)\s+Credit Hours?\b",
    re.MULTILINE | re.IGNORECASE,
)


def publication_header(page: str, source: Source) -> str:
    """Full course pages repeat the selected publication just above the search form."""
    if urlsplit(source.url).path != "/preview_course_nopop.php":
        return " ".join(page.split())[:160]
    return active_publication(page)


def active_publication(page: str) -> str:
    """Use the selected edition after the menu, never a year in the other options."""
    lines = [" ".join(s.split()) for s in page.splitlines() if s.strip()]
    try:
        start = lines.index("Select a Publication")
        stop = lines.index("Publication Search", start + 1)
    except ValueError as error:
        raise ValueError(
            "Capture the full course page including the publication menu and search"
        ) from error
    options, active = lines[start + 1 : stop - 1], lines[stop - 1]
    if active not in options or not re.fullmatch(
        r"\d{4}-\d{4} Undergraduate Catalog(?: \[ARCHIVED CATALOG\])?", active
    ):
        raise ValueError("Missing or ambiguous active undergraduate catalog")
    return active


def pages_of(text: str, source: Source) -> list[str]:
    text = normalize("NFKC", text).replace("‐", "-").replace("–", "-")
    pages = []
    for page in text.split("\f"):
        lines = [line.strip() for line in page.strip().splitlines()]
        if source.format == "PDF" and lines:
            # A wrapped course number can occupy an entire line inside an entry.
            # SOAR puts the page number above the text, older archives use footers.
            edge = 0 if source.url.startswith("https://soar.") else -1
            if lines[edge].isdigit():
                lines.pop(edge)
        pages.append("\n".join(lines))
    check_institution(" ".join(pages[:6]))
    check_publication(publication_header(pages[0], source), source.edition)
    return pages


def descriptions(text: str, codes: set[str], source: Source) -> dict[str, CourseEntry]:
    pages = pages_of(text, source)
    ends = list(accumulate(len(page) + 1 for page in pages))
    found = {}
    for m in HEADER.finditer("\n".join(pages)):
        subject, number, title, hours = m.groups()
        code = subject + " " + number
        if code not in codes:
            continue
        if code in found or re.search(r"[A-Z]{2,6}\s*[0-4]\d{3}[A-Z]?\s*:", title):
            raise ValueError(f"Ambiguous course heading for {code}")
        if re.search(r"\b\d+\s*(?:or|to|[-,/])\s*$", title, re.IGNORECASE):
            raise ValueError(f"Ambiguous credit options for {code}")
        alternatives = " or " in hours.lower()
        limits = [int(value) for value in hours.lower().split(" or " if alternatives else "-")]
        if alternatives and not 0 <= limits[0] < limits[-1] <= 18:
            raise ValueError(f"Unsupported credit options for {code}")
        if not alternatives and not 1 <= limits[0] <= limits[-1] <= 18:
            raise ValueError(f"Unsupported credit range for {code}")
        found[code] = CourseEntry(
            title=" ".join(title.split()),
            hours=limits if alternatives else list(range(limits[0], limits[-1] + 1)),
            page=bisect_right(ends, m.start()) + 1 if source.format == "PDF" else None,
            source_id=source.source_id,
        )
    return found


def evidence(path: Path, raw: bytes, year: str, code: str | None) -> Source:
    meta = json.loads(path.with_suffix(".meta").read_text())
    TIMESTAMP.validate_python(meta["retrieved_at"])
    if hashlib.sha256(raw).hexdigest() != meta["content_hash"]:
        raise ValueError(f"Digest mismatch for {path.name}")
    url = meta["url"]
    parts = urlsplit(url)
    index = EDITIONS[year]
    if code:
        course_id(url, year, code)
    elif index["pdf_fallback"]:
        if url != index["pdf_fallback"]["url"].partition("#")[0]:
            raise ValueError("Unexpected archive PDF")
    elif not (parts.netloc == "soar.kennesaw.edu" and parts.path.endswith("/download")):
        raise ValueError("Expected a KSU repository download")
    return Source(
        source_id=f"course.{code.replace(' ', '')}.{year}" if code else f"courses.{year}",
        url=url,
        edition=year,
        locator=f"{code} / course description"
        if code
        else "Course descriptions / see individual PDF pages",
        retrieved_at=meta["retrieved_at"],
        content_hash=meta["content_hash"],
        effective_from="Fall " + year[:4],
        effective_until="Summer " + year[5:],
        review_state="partial",
        format="rendered text" if code else "PDF",
        finding="Course title and published credit values. Enrollment rules are evaluated separately.",
    )


def read_pdf(path: Path, year: str, expected: Source | None = None) -> tuple[Source, str]:
    if path.suffix.lower() != ".pdf" or path.stat().st_size > 64 * 1024**2:
        raise ValueError("Supply an archive PDF up to 64 MiB or a directory of rendered pages")
    raw = path.read_bytes()
    source = evidence(path, raw, year, None)
    if expected and (
        source.url != expected.url
        or source.content_hash != expected.content_hash
        or source.retrieved_at != expected.retrieved_at
        or source.edition != expected.edition
    ):
        raise ValueError("Expected the reviewed PDF and its original metadata")
    layout = "-raw" if source.url.startswith("https://soar.") else "-layout"
    text = run(
        ["pdftotext", layout, "-enc", "UTF-8", "-", "-"],
        input=raw,
        capture_output=True,
        timeout=180,
        check=True,
    ).stdout.decode()
    return source, text


def recover(
    path: Path, facts: Facts, prefix: str = "", *, supplement: Path | None = None
) -> CourseDirectory:
    if supplement is not None and (path.is_dir() or not supplement.is_dir()):
        raise ValueError("Use a PDF and a separate directory of missing course pages")
    year = facts.year
    result = CourseDirectory(sources={}, entries={})
    if path.is_dir():
        if not re.fullmatch(r"[a-zA-Z0-9_-]*", prefix):
            raise ValueError("Use a simple filename prefix")
        for code in sorted(facts.titles):
            page = path / (prefix + code.replace(" ", "") + ".txt")
            if not page.exists():
                continue
            if page.stat().st_size > 5 * 1024**2:
                raise ValueError("Course page exceeds 5 MiB")
            raw = page.read_bytes()
            source = evidence(page, raw, year, code)
            found = descriptions(raw.decode(), {code}, source)
            if code not in found:
                raise ValueError(f"Missing {code} in its own course entry")
            result.sources[source.source_id] = source
            result.entries.update(found)
    else:
        source, text = read_pdf(path, year)
        result.sources[source.source_id] = source
        result.entries = descriptions(text, set(facts.titles), source)
        if supplement is not None:
            extra = recover(supplement, facts, prefix)
            if overlap := result.entries.keys() & extra.entries.keys():
                raise ValueError(f"Do not replace a PDF course entry for {sorted(overlap)}")
            result.entries.update(extra.entries)
            result.sources.update(extra.sources)
    if not result.entries:
        raise ValueError("No matching course entries")
    return result


def verify(directory: CourseDirectory, facts: Facts) -> list[str]:
    """A matching snapshot preserves an existing human decision. Never approve a new capture."""
    prior = facts.course_details
    if prior is None:
        raise ValueError("No reviewed course directory for this edition")
    if directory.sources.keys() != prior.sources.keys() or any(
        source.model_dump(exclude={"review_state"})
        != prior.sources[key].model_dump(exclude={"review_state"})
        for key, source in directory.sources.items()
    ):
        raise ValueError("Source metadata changed. Review a new candidate.")
    changed = [
        code
        for code in sorted(directory.entries.keys() | prior.entries.keys())
        if directory.entries.get(code) != prior.entries.get(code)
    ]
    if changed:
        raise ValueError(f"Course entries changed. Review {', '.join(changed)}")
    return sorted(facts.titles.keys() - directory.entries.keys())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--year", choices=YEARS, required=True)
    parser.add_argument("--supplement", type=Path, help="Rendered entries missing from the PDF")
    parser.add_argument("--prefix", default="", help="Optional filename prefix for course text")
    parser.add_argument(
        "--candidate", type=Path, help="Write unreviewed facts to a new file instead of checking"
    )
    args = parser.parse_args()
    try:
        facts = Facts.model_validate_json((SOURCES / f"{args.year}.json").read_bytes())
        directory = recover(args.path, facts, args.prefix, supplement=args.supplement)
        missing = sorted(facts.titles.keys() - directory.entries.keys())
        if args.candidate:
            with args.candidate.open("x") as file:
                file.write(directory.model_dump_json(indent=2, exclude_none=True) + "\n")
        else:
            missing = verify(directory, facts)
        print(
            f"{facts.year} · {len(directory.entries)} course descriptions · {len(missing)} unresolved"
        )
        if missing:
            print(", ".join(missing))
    except (KeyError, OSError, ValueError, SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
