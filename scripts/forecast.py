"""Rebuild coverage from reviewed facts, or extract a local KSU page for review."""

import argparse
import csv
import hashlib
import io
import json
import re
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup

from packages.planner.catalog import DATA
from packages.planner.forecast import LEGEND, ForecastSource, compile_forecast
from packages.planner.records import term_number

INDEX = DATA / "offerings" / "forecast.json"
HEADER_CORRECTIONS = {"SP92": "SP29", "SP2O(A)": "SP28", "SP-29": "SP29"}


def term_name(code: str) -> str:
    code = HEADER_CORRECTIONS.get(code, code)
    if not re.fullmatch(r"(FA|SP|SU)\d\d", code):
        raise ValueError(f"Review term header {code}")
    return f"{LEGEND[code[:2]]} 20{code[2:]}"


def cell_code(text: str) -> str:
    if text.startswith("Please see"):
        return "note"
    if text.startswith("One or more of these courses"):
        return "group"
    if not text:
        return "blank"
    if not re.fullmatch(r"[A-Za-z0-9*/()-]{1,24}", text):
        raise ValueError("Review unexpected forecast text")
    if text == "--":
        return "-"
    return re.sub(r"(?<=[A-Z)])\*$", "/*", text.upper())


def extract(html: Path, meta: Path, candidate: Path) -> None:
    raw = html.read_bytes()
    capture = json.loads(meta.read_text())
    digest = hashlib.sha256(raw).hexdigest()
    if capture["content_hash"] != digest:
        raise ValueError("HTML does not match its recorded SHA-256")
    date = datetime.fromisoformat(capture["retrieved_at"]).date().isoformat()
    page = BeautifulSoup(raw.decode(), "html.parser")
    legend, *tables = page.find_all("table")
    codes = [td.get_text(strip=True) for td in legend.select('td[data-label="Abbreviation"]')]
    if codes != list(LEGEND):
        raise ValueError("Review the forecast legend")
    notice = page.find(string=re.compile("Page Under Construction"))
    partial = (
        []
        if notice is None
        else re.findall(r"\b(?:FA|SP|SU)\d{2}\b", notice.find_next("span").get_text())
    )
    if notice and not partial:
        raise ValueError("Review incomplete forecast terms")
    rows = {}
    corrections = {}
    for table in tables:
        header, *body = [
            tr.find_all(["th", "td"]) for tr in table.find_all("tr") if tr.find(["th", "td"])
        ]
        labels = [cell.get_text(strip=True) for cell in header]
        if labels[0] != "Course":
            raise ValueError("Review unexpected forecast table")
        terms = [term_name(code) for code in labels[1:]]
        if len(set(terms)) != len(terms):
            raise ValueError("Duplicate forecast term")
        for cells in body:
            course = " ".join(cells[0].get_text().split())
            if not re.fullmatch(r"[A-Z]{2,6} \d{4}[A-Z]?", course):
                raise ValueError(f"Review course {course}")
            if int(course.split()[1][:4]) >= 5000 and not course.startswith("ARCH 5"):
                continue
            if course in rows:
                raise ValueError(f"Duplicate course {course}")
            codes = [
                cell_code(cell.get_text(strip=True))
                for cell in cells[1:]
                for _ in range(int(cell.get("colspan") or 1))
            ]
            rows[course] = dict(zip(terms, codes, strict=True))
            for code in labels[1:]:
                if code in HEADER_CORRECTIONS:
                    corrections.setdefault(course.split()[0], {})[code] = term_name(code)

    if not rows:
        raise ValueError("No undergraduate forecast rows")
    columns = sorted({term for row in rows.values() for term in row}, key=term_number)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["course", *columns], lineterminator="\n")
    writer.writeheader()
    for course in sorted(rows):
        writer.writerow({"course": course, **rows[course]})
    facts = output.getvalue().encode()
    source = {
        "url": capture["url"],
        "retrieved_at": capture["retrieved_at"],
        "content_hash": digest,
        "facts_hash": hashlib.sha256(facts).hexdigest(),
        "snapshot_date": date,
        "legend": LEGEND,
        "absent_in_complete_forecast": "not_expected",
        "construction": [term_name(code) for code in partial],
        "header_corrections": corrections,
    }
    ForecastSource.model_validate(source)
    candidate.mkdir(parents=True, exist_ok=False)
    (candidate / f"{date}.csv").write_bytes(facts)
    (candidate / "forecast.json").write_text(json.dumps(source, indent=2) + "\n")


def build() -> str:
    index, _ = compile_forecast(DATA)
    return json.dumps(index.model_dump(mode="json"), indent=2) + "\n"


def replay(folder: Path) -> None:
    """Use a fresh output path and compare both reviewed artifacts byte for byte."""
    with TemporaryDirectory() as temporary:
        candidate = Path(temporary) / "forecast"
        extract(folder / "forecast.html", folder / "forecast.meta", candidate)
        metadata = candidate / "forecast.json"
        if metadata.read_bytes() != (DATA / "sources/forecast.json").read_bytes():
            raise ValueError("Forecast extraction differs from reviewed metadata")
        csv_name = json.loads(metadata.read_bytes())["snapshot_date"] + ".csv"
        if (candidate / csv_name).read_bytes() != (DATA / "offerings" / csv_name).read_bytes():
            raise ValueError("Forecast cells differ from the reviewed table")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--html", type=Path)
    parser.add_argument("--meta", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    if args.replay:
        if args.html or args.meta or args.candidate or args.check:
            parser.error("Use --replay by itself")
        try:
            replay(args.replay)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        print("Forecast metadata and course table match the original HTML.")
        return
    if args.html or args.meta or args.candidate:
        if args.check or not (args.html and args.meta and args.candidate):
            parser.error("Use --html, --meta and --candidate together without --check")
        extract(args.html, args.meta, args.candidate)
        return
    result = build()
    if args.check:
        if not INDEX.exists() or INDEX.read_text() != result:
            parser.error("Rebuild stale forecast coverage with python -m scripts.forecast")
    else:
        INDEX.write_text(result)


if __name__ == "__main__":
    main()
