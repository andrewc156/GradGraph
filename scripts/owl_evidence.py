"""Recheck the graded course groups in saved public Owl Express course details."""

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from packages.planner.catalog import Source
from packages.planner.enrollment import Registration, rulebook
from packages.planner.records import academic_year
from packages.planner.semester import locator, term_for
from scripts.registration_evidence import Routes, expression, modeled

# Limit the controls to the six published semesters reviewed. Historical rows
# are checks on the change in grade floors, never a historical rule engine.
PROGRAMMING = ("CSE 1322", "CSE 1322L", "CS 3305", "CS 3410", "CS 3503", "SWE 3313")
CURRENT_CASES = (
    *PROGRAMMING,
    "AI 2000",
    "AI 3642",
    "AI 4267",
    "AI 4277",
    "AI 4732",
    "AI 4742",
    "CS 4491",
    "CS 4492",
    "CSE 3801",
    "CSE 1321",
    "CSE 1321L",
    "CS 3502",
    "CS 3626",
    "CS 4308",
    "CS 4504",
    "CS 4850",
    "MATH 2202",
    "MATH 2345",
    "STAT 2332",
)
CODES = ("202508", "202601", "202605", "202608", "202701", "202705")
NAME = re.compile(
    r"Undergraduate Semester level ([A-Z]{2,6} [1-4]\d{3}[A-Z]?) Minimum Grade of ([BC])\b"
)


def cases():
    for code in CODES:
        for course in sorted(CURRENT_CASES if code >= "202608" else PROGRAMMING):
            yield code, course


def conditions(text: str) -> tuple[Routes, bool]:
    bypass = text.startswith("EXXX Y or (")
    if bypass:
        text = text.removeprefix("EXXX Y or ")
    remainder = NAME.sub(" ", text)
    if re.sub(r"\band\b|\bor\b|[\s()]", "", remainder):
        raise ValueError("Unreviewed Owl Express condition")
    formula = NAME.sub(lambda m: m[1] + ("[B]" if m[2] == "B" else ""), text)
    return expression(formula, "course", "C"), bypass


def expected(entry: Registration, term: str) -> Routes:
    """Compare grade groups only. The course detail page does not encode the catalog timing."""
    pair = "CSE 1321" if entry.code in {"CSE 1322", "CSE 1322L"} else "CSE 1322"
    prior_b = academic_year(term) == 2025 and entry.code in PROGRAMMING and entry.code != "SWE 3313"

    def floor(item: str) -> str:
        _, grade, course = item.split("/")
        if prior_b and course in {pair, pair + "L"}:
            grade = "B"
        return f"course/{grade}/{course}"

    groups = frozenset(
        frozenset(floor(x) for x in group if x != "permission") for group in modeled(entry.rule)
    )
    if review := entry.semester_routes:

        def alternatives(routes: list[list[str]]) -> Routes:
            return frozenset(frozenset(f"course/C/{code}" for code in path) for path in routes)

        extra = alternatives(review.additional)
        removed = alternatives(review.omitted)
        if not removed <= groups or groups & extra:
            raise ValueError(f"Review the catalog and semester routes for {entry.code}")
        groups = (groups - removed - {frozenset()}) | extra
    return groups


def credit_values(label: str) -> list[int]:
    """Recognize the entire credit label, preserving discrete and continuous choices."""
    units = r"(?:[0-9]|1[0-8])\.000"
    if not re.fullmatch(rf"{units}(?:(?: TO | OR ){units})* Credit hours", label):
        raise ValueError("Unrecognized credit hours")
    values = []
    for choice in label.removesuffix(" Credit hours").split(" OR "):
        bounds = [int(v.removesuffix(".000")) for v in choice.split(" TO ")]
        if len(bounds) > 2 or bounds[0] > bounds[-1]:
            raise ValueError("Check the credit range")
        values.extend(range(bounds[0], bounds[-1] + 1))
    if len(values) != len(set(values)):
        raise ValueError("Check overlapping credit choices")
    return sorted(values)


def course_detail(raw: bytes, course: str, term: str) -> tuple[str, list[int], str]:
    doc = BeautifulSoup(raw, "html.parser")
    headers = doc.select(".staticheaders")
    titles = doc.select("td.nttitle")
    if (
        len(headers) != 1
        or len(titles) != 1
        or next(headers[0].stripped_strings, "") != term.replace(" ", " Semester ")
        or not titles[0].get_text(strip=True).startswith(course + " - ")
    ):
        raise ValueError(f"Wrong course or semester for {course} in {term}")
    title = titles[0].get_text(strip=True).removeprefix(course + " - ").strip()
    table = titles[0].find_parent("table")
    if not title or not table:
        raise ValueError("Check course title and detail table")
    text = " ".join(table.get_text(" ", strip=True).split())
    # Inline markup can split a choice across text nodes. A field ends at a
    # line break or a cell boundary, never at an emphasis tag.
    for br in table.select("br"):
        br.replace_with("\x1f")
    lines = [
        " ".join(line.split())
        for cell in table.select("td")
        for line in cell.get_text(" ").split("\x1f")
        if "Credit hours" in " ".join(line.split())
    ]
    if (
        len(lines) != 1
        or text.count("Levels:") != 1
        or not re.search(r"\bLevels: Undergraduate Semester\b", text)
    ):
        raise ValueError("Check course level or hours")
    return title, credit_values(lines[0]), text


def verify(raw: bytes, entry: Registration, term: str) -> tuple[int, bool]:
    _, credit, text = course_detail(raw, entry.code, term)
    if credit != [entry.credits]:
        raise ValueError("Check course level or hours")
    if entry.campus_restriction == "main":
        restriction = (
            "Restrictions: May not be enrolled in one of the following Campuses: Online Learner "
        )
        if not text.partition("Prerequisites:")[0].endswith(restriction):
            raise ValueError("Check the Online Learner restriction")
        text = text.replace(restriction, "", 1)
    if "Restrictions:" in text or "Corequisites:" in text or text.count("Prerequisites:") != 1:
        raise ValueError("Check eligibility restrictions")
    groups, bypass = conditions(text.split("Prerequisites:")[1].strip())
    if groups != expected(entry, term):
        raise ValueError(f"Changed course groups or grade minimum for {entry.code} in {term}")
    return len(groups), bypass


def read_detail(folder: Path, code: str, course: str) -> tuple[bytes, str, str]:
    key, url = locator(code, course)
    name = folder / (key.replace(".", "-") + ".html")
    meta_file = name.with_suffix(".meta")
    if name.stat().st_size > 5 * 1024**2 or meta_file.stat().st_size > 1024**2:
        raise ValueError("Course page or metadata exceeds the offline import limit")
    raw = name.read_bytes()
    meta = json.loads(meta_file.read_bytes())
    stamp = datetime.fromisoformat(meta["retrieved_at"])
    digest = hashlib.sha256(raw).hexdigest()
    if meta["url"] != url or digest != meta["content_hash"] or stamp.tzinfo is None:
        raise ValueError(f"Check URL, dated digest and course for {name.name}")
    return raw, meta["retrieved_at"], digest


def inspect(folder: Path, code: str, entry: Registration) -> tuple[Source, int]:
    key, url = locator(code, entry.code)
    term = term_for(code)
    raw, retrieved, digest = read_detail(folder, code, entry.code)
    count, bypass = verify(raw, entry, term)
    state = "partial" if bypass else "checked"
    finding = f"Checked {count} graded course route{'s' if count != 1 else ''} and {entry.credits} credit hour{'s' if entry.credits != 1 else ''}. Timing follows the catalog."
    if entry.code == "SWE 3313":
        state = "conflict"
        finding = "Owl Express additionally lists CSE 1302, IT 1324 or both IT 1323 and IT 1323L at C. Confirm any alternative before changing the catalog route."
    elif entry.code == "MATH 2345":
        state = "conflict"
        finding = (
            "Owl Express also permits MATH 1112 at C. The 2026–27 catalog lists MATH 1113, "
            "1190 or 1179. Confirm the additional route with Mathematics."
        )
    elif entry.semester_routes:
        state = "conflict"
        finding = entry.semester_routes.question
    elif entry.code in PROGRAMMING:
        grade = "B" if academic_year(term) == 2025 else "C"
        pair = (
            "CSE 1321 and CSE 1321L" if entry.code.startswith("CSE") else "CSE 1322 and CSE 1322L"
        )
        finding += f" The {pair} route requires {grade} in both."
    if entry.campus_restriction == "main":
        finding += " The course excludes the Online Learner campus, including online sections."
    if bypass:
        finding += " EXXX Y is not treated as course credit or permission."
    year = academic_year(term)
    return Source(
        source_id=key,
        url=url,
        edition=f"{year}-{year + 1}",
        locator=f"Owl Express · {entry.code} · {term} prerequisites",
        retrieved_at=retrieved,
        content_hash=digest,
        effective_from=term,
        effective_until=term,
        review_state=state,
        format="HTML",
        finding=finding,
    ), count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--candidate", type=Path, help="Save new metadata for review without changing the app"
    )
    args = parser.parse_args()
    try:
        book = rulebook()
        sources = {}
        routes = 0
        for code, course in cases():
            source, n = inspect(args.folder, code, book.courses[course])
            if not args.candidate and book.sources.get(source.source_id) != source:
                raise ValueError(f"Review the new candidate for {course} in {term_for(code)}")
            sources[source.source_id] = source.model_dump(mode="json")
            routes += n
        if args.candidate:
            with args.candidate.open("x", encoding="utf-8") as dest:
                json.dump(sources, dest, ensure_ascii=False, indent=2)
                dest.write("\n")
        print(f"{len(sources)} semester entries checked, {routes} graded course groups")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
