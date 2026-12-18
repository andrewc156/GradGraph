"""Recheck the graded course groups in saved public Owl Express course details."""

import argparse
import hashlib
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from packages.planner.catalog import Source
from packages.planner.directory import topic_listing
from packages.planner.enrollment import MathPlacement, Registration, rulebook
from packages.planner.records import academic_year
from packages.planner.semester import locator, term_for
from scripts.registration_evidence import ALWAYS, Routes, expression, modeled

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
    "AMST 1102",
    "ANTH 1102",
    "ANTH 1105",
    "ARAB 1001",
    "ARAB 1002",
    "ARCH 1000",
    "ART 1107",
    "ASIA 1102",
    "ASL 1001",
    "ASL 1002",
    "BIOL 1107",
    "BIOL 1107L",
    "BIOL 1108",
    "BIOL 1108L",
    "BLCK 1102",
    "CGDD 2014",
    "CGDD 3103",
    "CGDD 4003",
    "CGDD 4203",
    "CHEM 1151",
    "CHEM 1151L",
    "CHEM 1152",
    "CHEM 1152L",
    "CHEM 1211",
    "CHEM 1211K",
    "CHEM 1211L",
    "CHEM 1212",
    "CHEM 1212L",
    "CHIN 1001",
    "CHIN 1002",
    "COMM 1100",
    "CPE 1001L",
    "CPE 2200",
    "CPE 3000",
    "CRJU 1101",
    "CS 2290",
    "CS 3502",
    "CS 3622",
    "CS 3626",
    "CS 4242",
    "CS 4265",
    "CS 4270",
    "CS 4306",
    "CS 4308",
    "CS 4322",
    "CS 4400",
    "CS 4412",
    "CS 4422",
    "CS 4491",
    "CS 4492",
    "CS 4493",
    "CS 4504",
    "CS 4512",
    "CS 4514",
    "CS 4522",
    "CS 4523",
    "CS 4524",
    "CS 4612",
    "CS 4622",
    "CS 4626",
    "CS 4632",
    "CS 4712",
    "CS 4720",
    "CS 4722",
    "CS 4850",
    "CSE 1101",
    "CSE 1101L",
    "CSE 1300",
    "CSE 1321",
    "CSE 1321L",
    "CSE 2300",
    "CSE 3153",
    "CSE 3801",
    "CSE 4983",
    "DANC 1107",
    "DATA 1501",
    "ECET 1001L",
    "ECET 1101",
    "ECET 1101L",
    "ECET 2111",
    "ECET 2111L",
    "ECET 2300",
    "ECET 2300L",
    "ECET 3400",
    "ECON 1000",
    "ECON 2105",
    "ECON 2106",
    "EE 1001L",
    "EE 2301",
    "EE 2501",
    "ENGL 1101",
    "ENGL 1102",
    "ENGL 2110",
    "ENGL 2111",
    "ENGL 2112",
    "ENGL 2120",
    "ENGL 2130",
    "ENGL 2131",
    "ENGL 2132",
    "ENGL 2140",
    "ENGR 1000",
    "FREN 1001",
    "FREN 1002",
    "GEOG 1101",
    "GEOG 1110",
    "GEOG 1112K",
    "GEOG 1113K",
    "GEOG 1125",
    "GRMN 1001",
    "GRMN 1002",
    "GWST 1102",
    "HEBR 1001",
    "HEBR 1002",
    "HIST 1100",
    "HIST 1111",
    "HIST 1112",
    "HIST 2111",
    "HIST 2112",
    "ISD 2700",
    "IT 1113",
    "IT 1114",
    "IT 1114L",
    "IT 3123",
    "IT 4323",
    "IT 4823",
    "IT 4833",
    "IT 4843",
    "IT 4853",
    "IT 4883",
    "ITAL 1001",
    "ITAL 1002",
    "JAPN 1001",
    "JAPN 1002",
    "JPN 1002",
    "KOR 1001",
    "KOR 1002",
    "LALS 1102",
    "LATN 1001",
    "LATN 1002",
    "LDRS 2300",
    "MATH 1001",
    "MATH 1101",
    "MATH 1111",
    "MATH 1113",
    "MATH 1160",
    "MATH 1179",
    "MATH 1189",
    "MATH 1190",
    "MATH 1501",
    "MATH 2202",
    "MATH 2203",
    "MATH 2306",
    "MATH 2332",
    "MATH 2345",
    "MATH 3260",
    "MATH 3261",
    "MATH 3272",
    "MATH 3332",
    "MTRE 2710",
    "MUSI 1107",
    "PAX 1102",
    "PERS 2700",
    "PHIL 2010",
    "PHYS 1111",
    "PHYS 1111L",
    "PHYS 1112",
    "PHYS 1112L",
    "PHYS 2211",
    "PHYS 2211L",
    "PHYS 2212",
    "PHYS 2212L",
    "POLS 1101",
    "POLS 2401",
    "PORT 1001",
    "PORT 1002",
    "PSYC 1101",
    "RELS 1102",
    "RUSS 1001",
    "RUSS 1002",
    "SCI 1101K",
    "SCI 1102",
    "SOCI 1101",
    "SPAN 1001",
    "SPAN 1002",
    "STAT 1401",
    "STAT 2332",
    "STS 1101",
    "SWE 3633",
    "SWE 3643",
    "SWE 3683",
    "SWE 4633",
    "TCOM 2010",
    "TPS 1107",
    "WLC 1001",
    "WLC 1002",
    "WLC 2209",
)
HISTORICAL_CODES = (
    "AADS 1102",
    "CHNS 1002",
    "COM 1100",
    "CS 1301",
    "CS 1302",
    "CS 3304",
    "CS 3305L",
    "CS 3501",
    "CS 3503L",
    "CS 3642",
    "CS 4267",
    "CS 4277",
    "CS 4305",
    "CS 4365",
    "CS 4472",
    "CS 4732",
    "CS 4742",
    "ECON 2100",
    "ENGL 2121",
    "ENGL 2122",
    "ENGL 2300",
    "FL 1002",
    "MATH 1112",
    "PHIL 2200",
    "SCI 1101",
    "SWE 3843",
)
# The old course numbers still have dated listings. Retain exact titles and grade groups
# separately from the historical catalog titles, without granting current eligibility.
SEMESTER_ONLY = {
    "CS 4242": (
        "Artificial Intelligence",
        {
            frozenset({"course/C/CS 3305", "course/C/CS 3305L"}),
            frozenset({"course/C/CS 3304"}),
        },
    ),
    "JPN 1002": ("Introduction to Japanese II", {frozenset({"course/C/JPN 1001"})}),
    "MATH 2332": ("Probability and Data Analysis", {frozenset({"course/C/MATH 1190"})}),
    "PERS 2700": ("World of Work", None),
}
LANGUAGE_PLACEMENT = {
    f"{subject} 1002"
    for subject in (
        "ARAB",
        "ASL",
        "CHIN",
        "FREN",
        "GRMN",
        "HEBR",
        "ITAL",
        "JAPN",
        "KOR",
        "LATN",
        "PORT",
        "RUSS",
        "SPAN",
        "WLC",
    )
}
CODES = ("202508", "202601", "202605", "202608", "202701", "202705")
NAME = re.compile(
    r"Undergraduate Semester level ([A-Z]{2,6} [1-4]\d{3}[A-Z]?) Minimum Grade of ([BCD])\b"
)


# Lookups for course codes mentioned in additional registration routes and an
# education elective. None has a verified rule in the planner's enrollment book.
REFERENCE_HOURS = {
    "FL 1001": ("Introduction to FL I", 3),
    "JPN 1001": ("Introduction to Japanese I", 3),
    "MATH 2008": ("Found'tns Number & Oper's", 3),
    "PHYS 1211K": ("Physics I and Lab", 4),
    "PHYS 2211K": ("Principles of Physics Lab I", 4),
    "PHYS 2212K": ("Principles of Physics & Lab II", 4),
}
REFERENCE_BLANKS = {
    "CPE 1000",
    "CS 2301",
    "CS 2302",
    "CS 3150",
    "CS 3401",
    "CSE 1301",
    "CSE 1302",
    "CSE 1311",
    "EE 1000",
    "IT 1323",
    "IT 1323L",
    "IT 1324",
    "MTRE 1000",
}


def reference_cases():
    for code in ("202608", "202701", "202705"):
        for course in sorted(REFERENCE_HOURS.keys() | REFERENCE_BLANKS):
            yield code, course


def cases():
    for code in CODES:
        for course in sorted(CURRENT_CASES if code >= "202608" else PROGRAMMING):
            yield code, course


def missing_cases():
    for code in CODES:
        if code >= "202608":
            for course in HISTORICAL_CODES:
                yield code, course


# Each string denotes a single externally verified condition. No score on a
# transcript can satisfy one without separate clearance in the planner.
CHEMISTRY = {"CHEM 1211", "CHEM 1211L", "CHEM 1212"}
CHEMISTRY_PLACEMENT = "( High School GPA 2.8 and ( ACT Math 23 or MATH SECTION SCORE 570 or Math ALEKS Score for MathPrq 61) )"
CLEARANCES = {
    **{course: (CHEMISTRY_PLACEMENT, "by placement") for course in CHEMISTRY},
    "CHEM 1211K": ("( MATH SECTION SCORE 570 or ACT Math 23)", "by placement"),
    "CPE 3000": ("Engineering Standing Y", "Engineering Standing"),
    "MTRE 2710": (
        "( High School GPA 2.8 and ( ACT Math 23 or MATH SECTION SCORE 570) or Math ALEKS Score for MathPrq 61)",
        "by placement",
    ),
}
NO_GRADED_COURSES = {
    "ARCH 1000": (
        "Owl Express restricts ARCH 1000 to Architecture. The catalog names Architecture "
        "majors and minors only. Confirm eligibility before planning this course."
    ),
    "CS 2290": (
        "The catalog gives 3 hours for CS 2290. Owl Express lists 1–3. "
        "Confirm the topic, permission and credit value before relying on it."
    ),
    "CS 4400": (
        "Owl Express lists 1–3 hours for CS 4400. Directed study approval and the two GPA checks still apply."
    ),
    "CS 4493": "Owl Express lists one hour for CS 4493. Confirm the GPA and department permission.",
    "CSE 4983": (
        "Owl Express requires senior classification. Confirm the internship eligibility criteria with CCSE."
    ),
}
CHEMISTRY_EXCLUSION = (
    "Restrictions: May not be enrolled in one of the following Majors: "
    "Biochemistry Biochemistry Interest Chemistry Chemistry-General Chemistry-Interest Chemistry-Undeclared"
)
ARCHITECTURE = (
    "Restrictions: Must be enrolled in one of the following Fields of Study "
    "(Major, Minor, or Concentration): Architecture"
)
SENIOR = "Restrictions: Must be enrolled in one of the following Classifications: Senior"
ORIENTATION = (
    "Restrictions: Must be assigned one of the following Student Attributes: eCore Orientation"
)
ECORE_CONTROLS = {"CHEM 1211K", "MATH 1501"}


SCORES = re.compile(
    r"\( \( High School GPA (?P<gpa>\d\.\d{1,2})\) and \( ACT Math (?P<act>\d+) or MATH SECTION SCORE (?P<sat>\d+)\) \) "
    r"or (?P<paren>\( )?Math ALEKS Score for MathPrq (?P<aleks>\d+)(?(paren)\))"
)


def math_clearance(text: str, profile: MathPlacement) -> str:
    """Keep both published placement alternatives behind a single confirmed decision."""
    matches = list(SCORES.finditer(text))
    if len(matches) != 1:
        raise ValueError("Review the grouping of the placement options")
    match = matches[0]
    if (
        profile.high_school_gpa != Decimal(match["gpa"]) * 100
        or profile.act != int(match["act"])
        or profile.sat != int(match["sat"])
        or profile.aleks != int(match["aleks"])
    ):
        raise ValueError("Review the placement thresholds")
    return match[0]


def conditions(
    text: str, course: str = "", placement: MathPlacement | None = None
) -> tuple[Routes, bool]:
    bypass = text.startswith("EXXX Y or (")
    if bypass:
        text = text.removeprefix("EXXX Y or ")
    remainder = NAME.sub(" ", text)
    if course == "MATH 1501":
        if not placement or placement.aleks is not None:
            raise ValueError("Check the separate KSU and eCore placement records")
        # The campus table has no ALEKS row here. Compare 76 only with the semester text.
        placement = placement.model_copy(update={"aleks": 76})
    if course in CLEARANCES or placement:
        gate, label = (
            (math_clearance(text, placement), "by placement") if placement else CLEARANCES[course]
        )
        if text.count(gate) != 1:
            raise ValueError(f"Review the external clearance for {course}")
        text = text.replace(gate, label)
        remainder = remainder.replace(gate, " ")
    if re.sub(r"\band\b|\bor\b|[\s()]", "", remainder):
        raise ValueError("Unreviewed Owl Express condition")
    formula = NAME.sub(lambda m: m[1] + (f"[{m[2]}]" if m[2] != "C" else ""), text)
    return expression(formula, "course", "C"), bypass


def expected(entry: Registration, term: str) -> Routes:
    """Compare grade groups only. The course detail page does not encode the catalog timing."""
    pair = "CSE 1321" if entry.code in {"CSE 1322", "CSE 1322L"} else "CSE 1322"
    prior_b = academic_year(term) == 2025 and entry.code in PROGRAMMING and entry.code != "SWE 3313"

    clearance = entry.code in CLEARANCES or entry.placement is not None

    def floor(item: str) -> str:
        if item == "permission" and clearance:
            return item
        _, grade, course = item.split("/")
        if prior_b and course in {pair, pair + "L"}:
            grade = "B"
        return f"course/{grade}/{course}"

    groups = frozenset(
        frozenset(
            floor(x)
            for x in group
            if (x != "permission" or clearance)
            and not (x == "standing.90" and entry.code == "CSE 4983")
        )
        for group in modeled(entry.rule)
    )
    if entry.code in LANGUAGE_PLACEMENT:
        first = entry.code.removesuffix("2") + "1"
        if modeled(entry.rule) != {frozenset({"permission"}), frozenset({f"prior/C/{first}"})}:
            raise ValueError(f"Check the placement and prior language courses for {entry.code}")
        # The catalog offers documented placement outside the semester's graded course groups.
        groups -= {frozenset()}
    if review := entry.semester_routes:

        def alternatives(routes: list[list[str]], grade: str = "C") -> Routes:
            return frozenset(
                frozenset(f"course/{grade}/{code}" for code in path) for path in routes
            )

        extra = alternatives(review.additional, review.additional_grade)
        if entry.code == "CHEM 1212":
            # The combined course changes just the chemistry part of each route.
            chemistry = "course/C/CHEM 1211"
            if (
                review.additional != [["CHEM 1211K"]]
                or review.omitted
                or any(chemistry not in g or len(g) != 2 for g in groups)
            ):
                raise ValueError("Review the chemistry and separate mathematics conditions")
            extra = frozenset((g - {chemistry}) | {"course/C/CHEM 1211K"} for g in groups)
        removed = alternatives(review.omitted)
        if not removed <= groups or groups & extra:
            raise ValueError(f"Review the catalog and semester routes for {entry.code}")
        groups = (groups - removed - {frozenset()}) | extra
    if entry.code == "CHEM 1211K":
        # This test route is present only on the semester page.
        groups |= {frozenset({"permission"})}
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


def empty_result(raw: bytes, term: str) -> bool:
    marker = "No course to display"
    if marker.encode() not in raw:
        return False
    page = BeautifulSoup(raw, "html.parser")
    headers = page.select(".staticheaders")
    return bool(
        len(headers) == 1
        and next(headers[0].stripped_strings, "") == term.replace(" ", " Semester ")
        and page.title
        and page.title.get_text(strip=True) == "Detailed Course Information"
        and (body := page.select_one(".pagebodydiv"))
        and marker in body.stripped_strings
        and not page.select(".nttitle")
        and "Credit hours" not in page.get_text()
    )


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
    title, credit, text = course_detail(raw, entry.code, term)
    hours = sorted({entry.credits, *entry.variable})
    if listing := topic_listing(entry.code, term):
        if not entry.topic_specific or not set(hours) < set(listing.hours):
            raise ValueError("Check the special topic hours against the catalog")
        hours = listing.hours
    if credit != hours:
        raise ValueError("Check course level or hours")
    if entry.campus_restriction == "main":
        restriction = (
            "Restrictions: May not be enrolled in one of the following Campuses: Online Learner "
        )
        if not text.partition("Prerequisites:")[0].endswith(restriction):
            raise ValueError("Check the Online Learner restriction")
        text = text.replace(restriction, "", 1)
    if entry.code in {"PHYS 1111", "PHYS 1112"}:
        if not text.partition("Prerequisites:")[0].rstrip().endswith(CHEMISTRY_EXCLUSION):
            raise ValueError("Check the chemistry major restrictions on introductory physics")
        text = text.replace(CHEMISTRY_EXCLUSION, "", 1)
    if entry.code == "ARCH 1000":
        if (
            not text.partition("Prerequisites:")[0].rstrip().endswith(ARCHITECTURE)
            or entry.rule.operator != "permission"
        ):
            raise ValueError("Check the Architecture major or minor restriction")
        text = text.replace(ARCHITECTURE, "", 1)
    if entry.code == "CSE 4983":
        if not text.partition("Prerequisites:")[0].rstrip().endswith(SENIOR) or not any(
            p.operator == "standing" and p.hours == 90 for p in entry.rule.leaves()
        ):
            raise ValueError("Check the senior classification for CSE 4983")
        text = text.replace(SENIOR, "", 1)
    if entry.code in ECORE_CONTROLS:
        if (
            not text.partition("Prerequisites:")[0].rstrip().endswith(ORIENTATION)
            or "ecore.orientation" not in entry.supplemental
            or not entry.semester_routes
        ):
            raise ValueError("Check eCore orientation and alternate routes")
        text = text.replace(ORIENTATION, "", 1)
    if entry.semester_corequisite:
        marker = "Corequisites: " + entry.semester_corequisite
        if not text.partition("Prerequisites:")[0].rstrip().endswith(marker):
            raise ValueError("Check the semester corequisite")
        text = text.replace(marker, "", 1)
    if "Restrictions:" in text or "Corequisites:" in text or text.count("Prerequisites:") > 1:
        raise ValueError("Check eligibility restrictions")
    formula = text.partition("Prerequisites:")[2].strip()
    if entry.code in SEMESTER_ONLY:
        published_title, published_routes = SEMESTER_ONLY[entry.code]
        routes, bypass = conditions(formula) if formula else (None, False)
        if (
            entry.coverage != "unconfirmed"
            or title != published_title
            or bypass != bool(published_routes)
            or routes != published_routes
        ):
            raise ValueError(f"Review the semester-only evidence for {entry.code}")
        return len(routes or ()), bypass
    if entry.code in NO_GRADED_COURSES:
        if formula or not entry.permission or expected(entry, term) != ALWAYS:
            raise ValueError(f"Check the ungraded registration conditions for {entry.code}")
        return 0, False
    if not formula:
        if (
            modeled(entry.rule) == ALWAYS
            and not entry.permission
            and not entry.gpa
            and not entry.semester_routes
            and not entry.topic_specific
        ):
            return 0, False
        raise ValueError("Check eligibility restrictions")
    if entry.code == "ENGL 1102":
        # Keep the three-digit quarter course out of the semester credit identity.
        published = (
            "EXXX Y or ( (Undergraduate Semester level ENGL 1101 Minimum Grade of C "
            "or Undergraduate Quarter level ENGL 101 Minimum Grade of C) )"
        )
        if formula != published or expected(entry, term) != {frozenset({"course/C/ENGL 1101"})}:
            raise ValueError("Review the semester and quarter requirements for ENGL 1102")
        return 1, True
    if entry.code == "CSE 2300":
        # The unparenthesized AND after two ORs makes the scope of math ambiguous.
        # Check the publication exactly, without interpreting it as an extra route.
        printed = NAME.sub(lambda m: f"{m[1]}[{m[2]}]", formula)
        if (
            printed
            != (
                "(CSE 1321[B] and CSE 1321L[B]) or CSE 1311[C] or CSE 1301[C] "
                "and (MATH 1113[C] or (MATH 1190[C] or MATH 1179[C]) )"
            )
            or not entry.semester_routes
            or entry.semester_routes.additional != [["CSE 1301"], ["CSE 1311"]]
            or entry.semester_routes.omitted
        ):
            raise ValueError("Review the grouping of the math requirement in CSE 2300")
        return 0, False
    groups, bypass = conditions(formula, entry.code, entry.placement)
    if entry.code == "CHEM 1212" and not entry.semester_routes:
        raise ValueError("Check the CHEM 1211K semester route")
    if groups != expected(entry, term):
        raise ValueError(f"Changed course groups or grade minimum for {entry.code} in {term}")
    if entry.code in CHEMISTRY or entry.code == "CHEM 1211K":
        return sum("permission" not in group for group in groups), bypass
    if entry.placement:
        if frozenset({"permission"}) not in groups:
            raise ValueError("Check the alternative to course credit")
        return len(groups) - 1, bypass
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


def reference_source(folder: Path, code: str, course: str) -> Source:
    """Check a reference independently of the rule in which its code appears."""
    if (code, course) not in reference_cases():
        raise ValueError("Unknown semester reference")
    key, url = locator(code, course)
    term = term_for(code)
    raw, stamp, digest = read_detail(folder, code, course)
    if course in REFERENCE_BLANKS:
        if not empty_result(raw, term):
            raise ValueError(f"Review a new listing for {course} in {term}")
        finding = f"Owl Express returned no detail for {course} in {term}. This does not determine how prior credit can be used."
    else:
        title, hours, body = course_detail(raw, course, term)
        label, expected = REFERENCE_HOURS[course]
        if title != label or hours != [expected]:
            raise ValueError(f"Review the title and hours for {course} in {term}")
        finding = f"Owl Express lists {course} for {expected} hours in {term}. "
        if course == "MATH 2008":
            fields = (
                "Must be enrolled in one of the following Fields of Study (Major, Minor, or Concentration): "
                "Early Birth-Kndergdn Interest Early Childhood Birth to Kinde Early Childhood Educ-Interest "
                "Early Childhood Education Elementary Education Elementary Education-Interest"
            )
            if not body.partition("Prerequisites:")[0].rstrip().endswith(fields):
                raise ValueError("Review the education program restriction for MATH 2008")
            finding += "The listed fields of study exclude the BSCS alone. "
        finding += "Confirm registration conditions and any proposed equivalence with KSU."
    return Source(
        source_id=key,
        url=url,
        edition="2026-2027",
        locator=f"Owl Express · {course} · {term} course detail",
        retrieved_at=stamp,
        content_hash=digest,
        effective_from=term,
        effective_until=term,
        review_state="unavailable" if course in REFERENCE_BLANKS else "partial",
        format="HTML",
        finding=finding,
    )


def inspect(folder: Path, code: str, entry: Registration) -> tuple[Source, int]:
    key, url = locator(code, entry.code)
    term = term_for(code)
    raw, retrieved, digest = read_detail(folder, code, entry.code)
    if entry.code in HISTORICAL_CODES:
        if entry.coverage == "current" or not empty_result(raw, term):
            raise ValueError(f"Review the registration listing for {entry.code} in {term}")
        year = academic_year(term)
        return Source(
            source_id=key,
            url=url,
            edition=f"{year}-{year + 1}",
            locator=f"Owl Express · {entry.code} · {term} course detail request",
            retrieved_at=retrieved,
            content_hash=digest,
            effective_from=term,
            effective_until=term,
            review_state="unavailable",
            format="HTML",
            finding=f"Owl Express returned no entry for {entry.code} in {term}. Confirm the active code with KSU. This does not establish an offering or an equivalence.",
        ), 0
    count, bypass = verify(raw, entry, term)
    state = "partial" if bypass else "checked"
    finding = f"Checked {count} graded course route{'s' if count != 1 else ''} and {entry.credits} credit hour{'s' if entry.credits != 1 else ''}. Timing follows the catalog."
    if entry.code in NO_GRADED_COURSES:
        state = "conflict" if entry.code == "CS 2290" else "partial"
        finding = NO_GRADED_COURSES[entry.code]
    elif entry.code == "JPN 1002":
        state = "conflict"
        finding = (
            f"Owl Express lists JPN 1002 in {term} for three hours with C or better in JPN 1001. "
            "The current catalog uses JAPN. Ask KSU about the active code, registration and any "
            "degree equivalence separately."
        )
    elif entry.code == "PERS 2700":
        state = "conflict"
        finding = (
            f"Owl Express lists PERS 2700 in {term} for three hours without a graded course "
            "prerequisite. No matching course entry was found in the current catalog. "
            "Confirm the active course and registration requirements."
        )
    elif not count and not entry.semester_routes:
        finding = (
            f"Checked {entry.credits} credit hour{'s' if entry.credits != 1 else ''}. "
            "Neither the course entry nor the semester listing names a graded course prerequisite."
        )
    elif entry.code in LANGUAGE_PLACEMENT:
        state = "conflict" if entry.semester_routes else "partial"
        if entry.semester_routes:
            finding = entry.semester_routes.question
        finding += (
            " Owl Express lists the graded course route. The catalog also allows placement "
            "or an equivalent. Confirm that decision separately."
        )
    elif entry.code == "ENGL 1102":
        finding += (
            " Owl Express also lists the quarter course ENGL 101 with C or better. "
            "Have KSU evaluate quarter credit before entering the confirmed semester equivalent."
        )
    elif entry.code == "CS 4242":
        state = "conflict"
        finding = (
            f"Owl Express lists CS 4242 in {term} for three hours, with C or better in CS 3304 "
            "or in both CS 3305 and CS 3305L. The current catalog has no matching entry. "
            "Confirm the active course number and requirements with CCSE."
        )
    elif entry.code == "MATH 2332":
        state = "conflict"
        finding = (
            f"Owl Express lists MATH 2332 in {term} for three hours with C or better in MATH 1190. "
            "The current catalog lists STAT 2332. Confirm the active course, registration rules "
            "and any degree substitution separately."
        )
    elif entry.code in ECORE_CONTROLS:
        state = "conflict"
        finding = entry.semester_routes.question + " Owl Express requires eCore Orientation. "
        if entry.code == "MATH 1501":
            finding += (
                "The GPA and ACT or SAT thresholds match the placement policy. Owl Express "
                "also lists ALEKS 76. KSU’s general ALEKS table omits MATH 1501. Confirm with eCore."
            )
        else:
            finding += (
                "The semester page also lists SAT Math 570 or ACT Math 23. "
                "Ask KSU to confirm placement before replacing a course prerequisite."
            )
    elif entry.code in CHEMISTRY:
        state = "conflict" if entry.semester_routes else "partial"
        if entry.semester_routes:
            finding = entry.semester_routes.question
        finding += (
            " The semester page groups ALEKS with the GPA condition. The catalog uses placement "
            "into MATH 1113 or higher. Ask KSU to confirm placement for chemistry."
        )
    elif entry.code in CLEARANCES:
        state = "partial"
        if entry.code == "CPE 3000":
            finding += " Engineering Standing is an additional requirement."
        else:
            finding += " Only confirmed placement can replace the math course."
    elif entry.code == "SWE 3313":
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
    if entry.code in {"PHYS 1111", "PHYS 1112"}:
        finding += (
            " Chemistry and biochemistry major exclusions in the listing do not include the BSCS."
        )
    if entry.placement and entry.code != "MATH 1501":
        finding += (
            " The high school GPA with ACT or SAT and the separate ALEKS route match the "
            "published thresholds. Placement needs confirmation and awards no credit."
        )
    if entry.semester_corequisite:
        state = "conflict"
        finding = finding.removesuffix(" Timing follows the catalog.")
        finding += (
            f" Owl Express also requires {entry.semester_corequisite} in the same term. "
            "The lecture catalog entry omits the lab."
        )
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
        for code, course in (*cases(), *missing_cases()):
            source, n = inspect(args.folder, code, book.courses[course])
            if not args.candidate and book.sources.get(source.source_id) != source:
                raise ValueError(f"Review the new candidate for {course} in {term_for(code)}")
            sources[source.source_id] = source.model_dump(mode="json")
            routes += n
        absent = sum(item["review_state"] == "unavailable" for item in sources.values())
        listed = len(sources) - absent
        for code, course in reference_cases():
            source = reference_source(args.folder, code, course)
            if course in book.courses or source.source_id in sources:
                raise ValueError(f"Move {course} to the enrollment checks")
            if not args.candidate and book.sources.get(source.source_id) != source:
                raise ValueError(f"Review the semester reference for {course} in {term_for(code)}")
            sources[source.source_id] = source.model_dump(mode="json")
        if args.candidate:
            with args.candidate.open("x", encoding="utf-8") as dest:
                json.dump(sources, dest, ensure_ascii=False, indent=2)
                dest.write("\n")
        print(
            f"{listed} semester entries checked, {routes} graded course groups, {absent} blank listings"
        )
        print(
            f"{len(sources) - listed - absent} additional lookups checked without inferring eligibility."
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
