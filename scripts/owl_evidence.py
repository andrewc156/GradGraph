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
from scripts.registration_evidence import Routes, expression, modeled, one

# Limit the controls to the six published semesters reviewed. Historical rows
# are checks on the change in grade floors, never a historical rule engine.
PROGRAMMING = ("CSE 1322", "CSE 1322L", "CS 3305", "CS 3410", "CS 3503", "SWE 3313")
CURRENT_CASES = (
    *PROGRAMMING,
    "CSE 1321",
    "CSE 1321L",
    "CS 3502",
    "CS 4308",
    "CS 4504",
    "CS 4850",
    "MATH 2202",
    "STAT 2332",
)
SEASONS = {"08": "Fall", "01": "Spring", "05": "Summer"}
CODES = ("202508", "202601", "202605", "202608", "202701", "202705")
NAME = re.compile(
    r"Undergraduate Semester level ([A-Z]{2,6} [1-4]\d{3}[A-Z]?) Minimum Grade of ([BC])\b"
)
SWE_EXTRA = (
    one("course/C/CSE 1302")
    | one("course/C/IT 1324")
    | one("course/C/IT 1323", "course/C/IT 1323L")
)


def term_for(code: str) -> str:
    return f"{SEASONS[code[-2:]]} {code[:4]}"


def locator(code: str, course: str) -> tuple[str, str]:
    subject, number = course.split()
    key = f"owl.{code}.{subject}{number}"
    url = (
        "https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail"
        f"?cat_term_in={code}&crse_numb_in={number}&subj_code_in={subject}"
    )
    return key, url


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

    groups = frozenset(frozenset(floor(x) for x in group) for group in modeled(entry.rule))
    return groups | SWE_EXTRA if entry.code == "SWE 3313" else groups


def verify(raw: bytes, entry: Registration, term: str) -> tuple[int, bool]:
    doc = BeautifulSoup(raw, "html.parser")
    headers = doc.select(".staticheaders")
    titles = doc.select("td.nttitle")
    if (
        len(headers) != 1
        or len(titles) != 1
        or next(headers[0].stripped_strings, "") != term.replace(" ", " Semester ")
        or not titles[0].get_text(strip=True).startswith(entry.code + " - ")
    ):
        raise ValueError(f"Wrong course or semester for {entry.code} in {term}")
    table = titles[0].find_parent("table")
    text = " ".join(table.get_text(" ", strip=True).split()) if table else ""
    credit = re.findall(r"\b(\d+)\.000 Credit hours\b", text)
    if credit != [str(entry.credits)] or "Levels: Undergraduate Semester" not in text:
        raise ValueError("Check course level or hours")
    if "Restrictions:" in text or "Corequisites:" in text or text.count("Prerequisites:") != 1:
        raise ValueError("Check eligibility restrictions")
    groups, bypass = conditions(text.split("Prerequisites:")[1].strip())
    if groups != expected(entry, term):
        raise ValueError(f"Changed course groups or grade minimum for {entry.code} in {term}")
    return len(groups), bypass


def inspect(folder: Path, code: str, entry: Registration) -> tuple[Source, int]:
    key, url = locator(code, entry.code)
    term = term_for(code)
    name = folder / (key.replace(".", "-") + ".html")
    raw = name.read_bytes()
    meta = json.loads(name.with_suffix(".meta").read_bytes())
    stamp = datetime.fromisoformat(meta["retrieved_at"])
    digest = hashlib.sha256(raw).hexdigest()
    if meta["url"] != url or digest != meta["content_hash"] or stamp.tzinfo is None:
        raise ValueError(f"Check URL, dated digest and course for {name.name}")
    count, bypass = verify(raw, entry, term)
    state = "partial" if bypass else "checked"
    finding = f"Checked {count} graded course route{'s' if count != 1 else ''} and {entry.credits} credit hour{'s' if entry.credits != 1 else ''}. Timing follows the catalog."
    if entry.code == "SWE 3313":
        state = "conflict"
        finding = "Owl Express additionally lists CSE 1302, IT 1324 or both IT 1323 and IT 1323L at C. Confirm any alternative before changing the catalog route."
    elif entry.code in PROGRAMMING:
        grade = "B" if academic_year(term) == 2025 else "C"
        pair = (
            "CSE 1321 and CSE 1321L" if entry.code.startswith("CSE") else "CSE 1322 and CSE 1322L"
        )
        finding += f" The {pair} route requires {grade} in both."
    if bypass:
        finding += " EXXX Y is not treated as course credit or permission."
    year = academic_year(term)
    return Source(
        source_id=key,
        url=url,
        edition=f"{year}-{year + 1}",
        locator=f"Owl Express · {entry.code} · {term} prerequisites",
        retrieved_at=meta["retrieved_at"],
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
