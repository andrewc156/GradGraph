"""Stage a local KSU BSCS source for manual review. Never writes planner data."""

import argparse
import hashlib
import json
import re
from difflib import unified_diff
from io import BytesIO
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qsl, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag
from pydantic import AwareDatetime, TypeAdapter, ValidationError
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from packages.planner.catalog import ROOT, YEARS
from scripts.catalogs import INDEX, Facts, compile_edition

EDITIONS = {item["academic_year"]: item for item in INDEX["catalogs"]}
TITLE = re.compile(r"(?:Program\s*:\s*)?Computer Science[\s,.:()–—-]+B\.?\s*S\.?\)?", re.IGNORECASE)
OTHER_DEGREE = re.compile(r"\b(?:[BM]\.?\s*[AS]\.?\)?|Minor)$", re.IGNORECASE)
YEAR = re.compile(r"\b(20\d\d)\s*[-–—/]\s*((?:20)?\d\d)\b")
TOTAL = re.compile(
    r"(?:Program\s+)?Total(?:\s+Program)?\s*[:(–—-]*\s*(\d+)\s*(?:Credit Hours?|Credits?|Hours?)\s*\)?",
    re.IGNORECASE,
)
COURSE = re.compile(r"\b([A-Z]{2,6})\s*([1-4]\d{3}[A-Z]?)\b(?:\s*/\s*([1-4]\d{3}[A-Z]?)\b)?")
TIMESTAMP = TypeAdapter(AwareDatetime)
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BLOCKS = HEADINGS | {
    "li",
    "p",
    "div",
    "section",
    "aside",
    "main",
    "body",
    "tr",
    "dt",
    "dd",
    "footer",
    "article",
}


def matches_url(actual: str, expected: str) -> bool:
    if any(c.isspace() for c in actual):
        return False
    url, target = urlsplit(actual), urlsplit(expected)
    if (url.scheme, url.netloc, url.path) != (target.scheme, target.netloc, target.path):
        return False
    query = sorted(parse_qsl(url.query, keep_blank_values=True, strict_parsing=True))
    wanted = sorted(parse_qsl(target.query))
    return query == wanted or query == [item for item in wanted if item[0] != "returnto"]


def check_publication(header: str, year: str) -> None:
    text = " ".join(header.split())
    years = {f"{a}-{b if len(b) == 4 else '20' + b}" for a, b in YEAR.findall(text)}
    if years != {year} or not re.search(r"\bUndergraduate\b", text, re.IGNORECASE):
        raise ValueError(f"Expected the {year} undergraduate catalog")
    if re.search(r"\bGraduate\b", text, re.IGNORECASE):
        raise ValueError("Graduate catalog")


def check_institution(text: str) -> None:
    if not re.search(r"\bKennesaw\s+State\s+University\b", text, re.IGNORECASE):
        raise ValueError("Missing Kennesaw State University")


def block(text: str, locator: str, kind: str, headings: list[str], **details) -> dict:
    if re.match(r"^(?:\*|†|‡|Note\b|Footnote\b)", text, re.IGNORECASE):
        kind = "footnote"
    return {
        "locator": locator,
        "kind": kind,
        "headings": headings,
        "text": text,
        "courses": [
            f"{prefix} {number}"
            for prefix, course, lab in COURSE.findall(text)
            for number in (course, lab)
            if number
        ],
        "connectors": [c.upper() for c in re.findall(r"\b(?:and|or|nor)\b", text, re.IGNORECASE)],
        "hours": re.findall(
            r"\b\d+(?:[-–]\d+)?(?=\s+(?:credit\s+hours?|credits?|hours?)\b)", text, re.IGNORECASE
        ),
        **details,
    }


def program_page(raw: bytes, year: str, url: str) -> tuple[Tag, Tag]:
    soup = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    if soup.select_one('meta[http-equiv="refresh" i]'):
        raise ValueError("Save the final page after the redirect")
    for tag in soup.select('link[rel~="canonical"], meta[property="og:url"]'):
        href = tag.get("href") or tag.get("content")
        if not href or not matches_url(urljoin(url, href), EDITIONS[year]["bs_cs_url"]):
            raise ValueError("Wrong canonical program URL")
    for tag in soup.select(
        "script, style, template, noscript, nav, select, [hidden], [aria-hidden=true]"
    ):
        tag.decompose()
    page = soup.body or soup
    check_institution(page.get_text(" ", strip=True))
    headings = page.find_all("h1") or page.find_all("h2")
    title = headings[0] if headings else None
    if (
        not title
        or not TITLE.fullmatch(" ".join(title.text.split()))
        or title.find("a", href=True)
        or (title.name == "h1" and len(headings) > 1)
    ):
        raise ValueError("Expected the Computer Science, B.S. program heading")
    header = []
    for node in page.strings:
        if node.find_parent(HEADINGS) is title:
            break
        if node.find_parent("title") is None:
            header.append(node)
    check_publication(" ".join(header), year)
    return page, title


def html_blocks(raw: bytes, year: str, url: str) -> list[dict]:
    page, title = program_page(raw, year, url)
    sections = {}
    blocks = []
    for _, run in groupby(page.strings, lambda s: id(s.find_parent(BLOCKS))):
        nodes = [node for node in run if node.strip()]
        if not nodes:
            continue
        parent = nodes[0].find_parent(BLOCKS)
        if not parent:
            continue
        text = " ".join(" ".join(nodes).split())
        if not sections and parent is not title:
            continue
        if parent.name in HEADINGS:
            if parent is not title and OTHER_DEGREE.search(text):
                raise ValueError("Multiple degree headings on a program page")
            sections = {key: val for key, val in sections.items() if key < parent.name}
            sections[parent.name] = text
        links = [urljoin(url, a["href"]) for n in nodes if (a := n.find_parent("a", href=True))]
        kind = parent.name
        if "footnote" in str(parent.attrs).lower():
            kind = "footnote"
        blocks.append(
            block(
                text,
                f"line {parent.sourceline}, block {len(blocks) + 1}",
                kind,
                list(sections.values()),
                depth=len(parent.find_parents(["ul", "ol"])),
                links=list(dict.fromkeys(links)),
                superscripts=[n.strip() for n in nodes if n.find_parent("sup")],
            )
        )
    totals = [int(m[1]) for b in blocks if (m := TOTAL.fullmatch(b["text"]))]
    if totals != [120]:
        raise ValueError("Expected a single 120-hour program total")
    return blocks


def pdf_blocks(raw: bytes, year: str) -> list[dict]:
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Expected PDF bytes")
    pages = PdfReader(BytesIO(raw)).pages
    first, last = EDITIONS[year]["pdf_fallback"]["bs_cs_pdf_pages_1_based_inclusive"]
    if len(pages) < last:
        raise ValueError(f"Expected the full PDF including pages {first}-{last}")
    check_publication(pages[0].extract_text(), year)
    check_institution(" ".join(p.extract_text() for p in pages[:6]))
    blocks = []
    headings = []
    for number in range(first, last + 1):
        for line, value in enumerate(pages[number - 1].extract_text().splitlines(), 1):
            text = " ".join(value.split())
            if not text or text.isdigit():
                continue
            kind = "line"
            if not blocks:
                if not TITLE.fullmatch(text):
                    continue
                headings = [text]
                kind = "heading"
            elif OTHER_DEGREE.search(text):
                raise ValueError("Next degree before the BSCS total")
            elif re.search(r"\(\d+ Credit Hours?\)$", text, re.IGNORECASE):
                headings = [headings[0], text]
                kind = "heading"
            elif text.startswith(("•", "\uf0b7", "- ")):
                kind = "li"
            blocks.append(block(text, f"page {number}, line {line}", kind, headings))
            if total := TOTAL.fullmatch(text):
                if int(total[1]) != 120:
                    raise ValueError("Expected 120 credit hours")
                return blocks
    raise ValueError("Missing Computer Science, B.S. heading or program total in PDF range")


def validate_facts(raw: bytes, year: str) -> Facts:
    facts = Facts.model_validate_json(raw)
    if facts.year != year:
        raise ValueError("Facts belong to a different edition")
    entry = EDITIONS[year]
    for key, field in (("degree", "bs_cs_url"), ("core", "general_education_url")):
        sources = [s for s in facts.sources if s.source_id == f"{key}.{year}"]
        if len(sources) != 1:
            raise ValueError(f"Expected one {key} source")
        source = sources[0]
        allowed = [entry[field]]
        if fallback := entry["pdf_fallback"]:
            allowed.append(fallback["url"])
        if not any(matches_url(source.url, url) for url in allowed) or not source.locator:
            raise ValueError(f"Check the {key} source URL and locator")
        TIMESTAMP.validate_python(source.retrieved_at)
    compile_edition(facts)
    return facts


def candidate(raw: bytes, args: argparse.Namespace) -> dict:
    year = args.year
    entry = EDITIONS[year]
    start, end = year.split("-")
    kind = args.path.suffix.lower().lstrip(".")
    revision = {
        "source_id": f"{'facts' if kind == 'json' else 'degree'}.{year}",
        "edition": year,
        "format": kind,
        "content_hash": hashlib.sha256(raw).hexdigest(),
        "effective_from": f"Fall {start}",
        "effective_until": f"Summer {end}",
        "review_state": "candidate",
    }
    if kind == "json":
        if args.url or args.final_url or args.retrieved_at:
            raise ValueError("Put evidence metadata in Facts.sources")
        facts = validate_facts(raw, year)
        return dict(revision, url=None, retrieved_at=None, locator="/", facts=facts.model_dump())

    if kind == "html":
        expected = entry["bs_cs_url"]
    elif kind == "pdf" and entry["pdf_fallback"]:
        expected = entry["pdf_fallback"]["url"]
    else:
        raise ValueError("Use .json, .html or an edition with a listed .pdf archive")
    if not args.url or not args.final_url or not args.retrieved_at:
        raise ValueError("Supply --url, --final-url and --retrieved-at for a saved page or PDF")
    if not all(matches_url(url, expected) for url in (args.url, args.final_url)):
        raise ValueError("Source or redirect does not match the edition's BSCS inventory URL")
    TIMESTAMP.validate_python(args.retrieved_at)
    blocks = html_blocks(raw, year, args.final_url) if kind == "html" else pdf_blocks(raw, year)
    if not any(b["courses"] for b in blocks):
        raise ValueError("No course references in the BSCS program")
    return dict(
        revision,
        url=args.url,
        final_url=args.final_url,
        retrieved_at=args.retrieved_at,
        locator=blocks[0]["locator"] + " to " + blocks[-1]["locator"],
        blocks=blocks,
    )


def readable(revision: dict) -> list[str]:
    if "facts" in revision:
        return json.dumps(
            revision["facts"], indent=2, sort_keys=True, ensure_ascii=False
        ).splitlines(True)
    return [
        f"{'  ' * b.get('depth', 0)}{b['kind']} {' / '.join(b['headings'])} | {b['text']}"
        + "".join(f" ^{mark}" for mark in b.get("superscripts", []))
        + "".join(f" <{url}>" for url in b.get("links", []))
        + "\n"
        for b in revision["blocks"]
    ]


def stage(cache: Path, raw: bytes, revision: dict) -> Path:
    folder = cache / revision["edition"] / revision["format"]
    folder.mkdir(parents=True, exist_ok=True)
    digest = revision["content_hash"]
    previous = sorted(folder.glob("[0-9]*-*/candidate.json"))
    for path in previous:
        if path.parent.name.endswith("-" + digest):
            return path
    diff = "First candidate for this edition and format.\n"
    if previous:
        before = json.loads(previous[-1].read_bytes())
        revision["previous_hash"] = before["content_hash"]
        diff = "".join(
            unified_diff(readable(before), readable(revision), before["content_hash"], digest)
        )
        if not diff:
            diff = "Source bytes changed. No change to the extracted content.\n"
    target = folder / f"{len(previous) + 1:06}-{digest}"
    with TemporaryDirectory(dir=folder) as temp:
        path = Path(temp)
        (path / ("source." + revision["format"])).write_bytes(raw)
        (path / "candidate.json").write_text(
            json.dumps(revision, indent=2, ensure_ascii=False) + "\n"
        )
        (path / "changes.diff").write_text(diff)
        path.rename(target)
    return target / "candidate.json"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path", type=Path, help="Local .html program, complete .pdf catalog or .json Facts"
    )
    parser.add_argument("--year", choices=YEARS, required=True)
    parser.add_argument("--url", help="Original request URL for HTML or PDF")
    parser.add_argument("--final-url", help="Observed URL after redirects, even if unchanged")
    parser.add_argument("--retrieved-at", help="Recorded retrieval timestamp with time zone")
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache" / "catalog-imports")
    args = parser.parse_args(argv)
    try:
        limit = (64 if args.path.suffix.lower() == ".pdf" else 5) * 1024**2
        if not args.path.is_file() or not 0 < args.path.stat().st_size <= limit:
            raise ValueError(f"Expected a nonempty local file of at most {limit} bytes")
        raw = args.path.read_bytes()
        print(stage(args.cache, raw, candidate(raw, args)))
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        location = ".".join(map(str, error["loc"])) or "input"
        parser.error(f"{location}: {error['msg']}")
    except (ValueError, OSError, PyPdfError, KeyError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
