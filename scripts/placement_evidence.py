"""Reconcile the current mathematics placement section with two dated college pages."""

import argparse
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from packages.planner.enrollment import Rulebook, rulebook

COURSES = {"MATH 1113", "MATH 1160", "MATH 1179", "MATH 1190", "MATH 1501"}
BLOCK = re.compile(
    r"(?P<codes>MATH \d{4}(?:, (?:and )?MATH \d{4})*) "
    r"High school GPA ≥ (?P<gpa>\d\.\d{1,2}) AND "
    r"ACT math score ≥ (?P<act>\d+) or SAT math score ≥ (?P<sat>\d+) "
    r"\((?P<earlier>\d+) if taken prior to March 2016\) OR By Placement Exam"
)


def check_catalog(pages: list[str], book: Rulebook) -> None:
    """Reconstruct all GPA-plus-score routes, including the older SAT column."""
    if len(pages) < 104 or "PDF p. 104" not in book.sources["math.placement"].locator:
        raise ValueError("Check the page of mathematics placement §6.10")
    title = (
        "6.10 Mathematics Placement Policy Students seeking to enroll in the following courses "
        "without taking prerequisite courses may do so under the following conditions"
    )
    page = " ".join(pages[103].split())
    text, end, _ = page.partition("6.11 ")
    introduction, colon, groups = text.partition(": ")
    if introduction != title or not colon or not end or BLOCK.sub("", groups).strip():
        raise ValueError("Check the mathematics placement conditions in §6.10")
    seen = set()
    for match in BLOCK.finditer(groups):
        for code in re.findall(r"MATH \d{4}", match["codes"]):
            if code in seen or code not in COURSES:
                raise ValueError("Check the mathematics placement course list")
            seen.add(code)
            spec = book.courses[code]
            profile = spec.placement
            if (
                not profile
                or "math.placement" not in spec.supplemental
                or profile.high_school_gpa != Decimal(match["gpa"]) * 100
                or profile.act != int(match["act"])
                or profile.sat != int(match["sat"])
                or profile.earlier_sat != int(match["earlier"])
            ):
                raise ValueError(f"Placement threshold changed for {code}")
    if seen != COURSES or seen != {c for c, e in book.courses.items() if e.placement}:
        raise ValueError("Check all mathematics placement courses")


def normalized(doc):
    return " ".join(doc.get_text(" ", strip=True).split())


def check_college(start: bytes, results: bytes, book: Rulebook) -> None:
    guide = normalized(BeautifulSoup(start, "html.parser"))
    if "valid for 6 months" not in guide or "college-level math" not in guide:
        raise ValueError("Check ALEKS validity with KSU")
    high_school = re.findall(
        r"(MATH \d{4}) [^:]{1,60}: You can start here if you have a SAT MATH score of "
        r"(\d+) or above \(ACT MATH (\d+) or above\) AND a high school GPA of (\d\.\d+) or above",
        guide,
    )
    if len(high_school) != 3 or {row[0] for row in high_school} != COURSES - {
        "MATH 1179",
        "MATH 1501",
    }:
        raise ValueError("Review the initial placement examples")
    for course, sat, act, gpa in high_school:
        entry = book.courses[course].placement
        if not entry or (entry.sat, entry.act, entry.high_school_gpa) != (
            int(sat),
            int(act),
            Decimal(gpa) * 100,
        ):
            raise ValueError(f"Initial placement example differs for {course}")
    scores = {}
    for row in BeautifulSoup(results, "html.parser").select("tr"):
        text = normalized(row)
        if text.startswith("ALEKS Score "):
            continue
        threshold = re.match(r"^(\d+)\+ ", text)
        codes = re.findall(r"\bMATH \d{4}\b", text)
        if not threshold or len(codes) != 2 or scores.keys() & set(codes) or len(set(codes)) != 2:
            raise ValueError("Review the ALEKS score table")
        scores.update({c: int(threshold[1]) for c in codes})
    if set(scores) != COURSES - {"MATH 1501"}:
        raise ValueError("Review the courses in the ALEKS score table")
    for code in COURSES:
        course = book.courses[code]
        if (
            not {"math.start", "math.results"} <= set(course.supplemental)
            or not course.placement
            or course.placement.aleks != scores.get(code)
        ):
            raise ValueError(f"Check the ALEKS level for {code}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    book = rulebook()
    pages = []
    try:
        for key, base in [("math.start", "math-placement"), ("math.results", "math-results")]:
            expected = book.sources[key]
            path = folder / (base + ".html")
            stamp = path.with_suffix(".meta")
            if path.stat().st_size > 5 * 1024**2 or stamp.stat().st_size > 1024**2:
                raise ValueError("Unexpected placement file size")
            raw = path.read_bytes()
            meta = json.loads(stamp.read_bytes())
            if (
                meta["retrieved_at"] != expected.retrieved_at
                or meta["url"] != expected.url
                or meta["content_hash"] != expected.content_hash
                or hashlib.sha256(raw).hexdigest() != expected.content_hash
            ):
                raise ValueError(f"Check the dated snapshot for {key}")
            pages.append(raw)
        check_college(*pages, book)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print("Three published GPA and test combinations and four ALEKS levels match.")


if __name__ == "__main__":
    main()
