"""Independently replay the 2026–27 USG table and KSU eCore footnotes."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field

from packages.planner.catalog import DATA, Source, catalog
from packages.planner.directory import load_directory
from packages.planner.records import CourseCode, Model, normalize_course
from scripts.course_directory import publication
from scripts.course_evidence import pages_of, read_pdf
from scripts.import_catalog import TIMESTAMP

YEAR = "2026-2027"
TABLE = "https://ecore.usg.edu/courses/course-equivalency/"
FILE = DATA / "sources/ecore.json"
HEADER = "Kennesaw State University Course Equivalency Table - Effective July 1st, 2026 - June 30th, 2027"
AREAS = {
    "Institutional Priority": "I",
    "Mathematics and Quantitative Skills": "M",
    "Political Science and U.S. History": "P",
    "Arts, Humanities and Ethics": "A",
    "Communicating in Writing": "C",
    "Technology, Mathematics and Sciences": "T",
    "Mathematics and Quantitative Skills or Technology, Mathematics and Sciences": "M or T",
    "Social Sciences": "S",
    "Elective Credit": "elective",
}


class AllocationGuide(Source):
    """The USG guide is separate from KSU program and registration sources."""

    url: Literal[TABLE]
    edition: Literal[YEAR]
    effective_from: Literal["2026-07-01"]
    effective_until: Literal["2027-06-30"]
    review_state: Literal["checked"]


class Entry(Model):
    posting: CourseCode
    credits: int = Field(strict=True, ge=1, le=18)
    area: Literal["I", "M", "P", "A", "C", "T", "M or T", "S", "elective"]


class Review(Model):
    source: AllocationGuide
    rows: dict[CourseCode, Entry]


def table(text: str) -> dict[str, Entry]:
    if (
        text.splitlines().count(HEADER) != 1
        or text.count("Course Equivalency Table - Effective") != 1
    ):
        raise ValueError("Select the KSU table and check its effective dates")
    sections = text.split(HEADER)[1].split("Institution's Prerequisites")
    if len(sections) != 2 or "Equivalent Course" not in sections[0]:
        raise ValueError("Missing institution columns")
    rows = {}
    for line in sections[1].strip().splitlines():
        if line.strip() == "About":
            break
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) != 8 or not all(c.strip() for c in cells):
            raise ValueError("Review the complete course row")
        code, _, hours, posting, _, local, scope, _ = cells
        if (
            code in rows
            or code != normalize_course(code)
            or posting != normalize_course(posting)
            or hours != local
            or not hours.isdecimal()
            or scope not in AREAS
        ):
            raise ValueError(f"Check the posted course, hours and area for {code}")
        rows[code] = Entry(posting=posting, credits=int(hours), area=AREAS[scope])
    return rows


def listing(pages: list[str]) -> dict[str, bool]:
    text = " ".join(" ".join(pages).split())
    _, start, block = text.partition("eCore Courses ANTH 1102")
    if not start or "*Note: This course is granted elective credit at KSU" not in block:
        raise ValueError("Missing the KSU eCore list or elective footnote")
    body = "ANTH 1102" + block.partition("*Note:")[0]
    code = re.compile(r"([A-Z]{2,6} [1-4]\d{3}[A-Z]?)\s*(\*?)")
    rows = code.findall(body)
    result = {key: bool(star) for key, star in rows}
    if code.sub("", body).strip() or len(rows) != len(result):
        raise ValueError("Check every eCore course code and star")
    return result


def verify(review: Review, official: dict[str, bool] | None = None) -> None:
    TIMESTAMP.validate_python(review.source.retrieved_at)
    courses = load_directory(YEAR)
    rows = review.rows
    if len(rows) != 41 or rows.get("PERS 2004") != Entry(
        posting="ELEC 2T00", credits=2, area="elective"
    ):
        raise ValueError("Review all courses and the transfer elective separately")
    printed = {c: r.area == "elective" for c, r in rows.items() if c != "PERS 2004"}
    if official is not None and printed != official:
        raise ValueError("USG and KSU course lists or elective flags differ")
    degree = catalog(YEAR)
    for code, elective in printed.items():
        entry = rows[code]
        expected = "CSCI 1301" if code == "CSCI 1301K" else code
        actual = courses.entries.get(code)
        if entry.posting != expected or not actual or actual.hours != [entry.credits]:
            raise ValueError(f"Check the local posting and hours for {code}")
        if elective and any(
            code in rule.candidates for rule in degree.rules if rule.group == "core"
        ):
            raise ValueError(f"An elective-only posting entered the core for {code}")
        if (
            code not in degree.courses
            and not elective
            and code not in courses.manifest.non_stem
            and not any(code in lead.courses for lead in degree.review_leads)
        ):
            raise ValueError(f"Unresolved eCore placement needs review for {code}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path)
    parser.add_argument("--pdf", type=Path)
    args = parser.parse_args()
    try:
        review = Review.model_validate_json(FILE.read_bytes())
        if args.table:
            raw = args.table.read_bytes()
            meta = json.loads(args.table.with_suffix(".meta").read_text())
            for key in ("content_hash", "url", "retrieved_at"):
                if meta.get(key) != getattr(review.source, key):
                    raise ValueError("Review the original table metadata")
            if (
                hashlib.sha256(raw).hexdigest() != review.source.content_hash
                or table(raw.decode()) != review.rows
            ):
                raise ValueError("USG table changed. Review a new capture.")
        official = None
        if args.pdf:
            src, text = read_pdf(args.pdf, YEAR, publication(catalog(YEAR)))
            official = listing(pages_of(text, src)[117:119])
        verify(review, official)
        print(f"{YEAR} · {len(review.rows)} USG eCore entries · BSCS use checked separately")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
