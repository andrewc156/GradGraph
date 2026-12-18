"""Compare a saved Acalog publication with the approved facts for the same edition."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from unicodedata import normalize

from packages.planner.catalog import CURRENT, EDITIONS, YEARS, policy_sources
from scripts.catalogs import SOURCES, Facts
from scripts.course_evidence import active_publication
from scripts.import_catalog import (
    TIMESTAMP,
    TITLE,
    check_institution,
    check_publication,
    matches_url,
)

PAGES = {
    "degree": "bs_cs_url",
    "core": "general_education_url",
    "policies": "academic_policies_index_url",
}

LABEL = re.compile(r"\b([A-Z]{2,6}) *([1-4]\d{3}[A-Z]?) *:")
REFERENCE = re.compile(r"\b([A-Z]{2,6}) *([1-4]\d{3}[A-Z]?)\b")
BRANCHES = {
    "ai": "Artificial Intelligence",
    "data": "Data Science",
    "cyber": "Cyber and Network Security",
}


def content(text: str, year: str) -> list[str]:
    check_institution(text)
    check_publication(active_publication(text), year)
    normalized = normalize("NFKC", text).replace("\u200b", "")
    lines = [" ".join(s.split()) for s in normalized.splitlines() if s.strip()]
    try:
        start = lines.index("Help (opens a new window)") + 1
    except ValueError as error:
        raise ValueError(
            "Capture the full catalog page including the publication header"
        ) from error
    body = [s for s in lines[start:] if s != "[ARCHIVED CATALOG]"]
    if not body:
        raise ValueError("Empty catalog article")
    return body


def sections(lines: list[str], headings: dict[str, str]) -> dict[str, list[str]]:
    """Read disjoint blocks in publication order, retaining each heading."""
    output = {}
    remaining = lines
    for name, pattern in headings.items():
        boundary = next(
            (i for i, s in enumerate(remaining) if re.match(pattern, s, re.IGNORECASE)), None
        )
        if boundary is None:
            raise ValueError(f"Missing or changed heading for {name}")
        if output:
            output[next(reversed(output))].extend(remaining[:boundary])
        output[name] = [remaining[boundary]]
        remaining = remaining[boundary + 1 :]
    output[next(reversed(output))].extend(remaining)
    return output


def codes(lines: list[str], pattern=LABEL) -> set[str]:
    return {f"{prefix} {number}" for line in lines for prefix, number in pattern.findall(line)}


def compare(label: str, printed: set[str], approved, *, subset: bool = False) -> int:
    selected = set(approved)
    extra = printed - selected if not subset else set()
    missing = selected - printed
    if extra or missing:
        raise ValueError(
            f"Review {label}. Listed only on page {sorted(extra)}. Missing from page {sorted(missing)}."
        )
    return len(selected)


def hours(amount: int) -> str:
    return rf".*\({amount} Credit Hours?\)$"


def sequence_list(lines: list[str], facts: Facts) -> int:
    """Read 2017–18's three full lecture/lab sequences, including its printed abbreviation."""
    marker = "must take a science course sequence (total 8 credit-hours) in Area D:"
    start = next((i for i, line in enumerate(lines) if line.endswith(marker)), None)
    if start is None:
        raise ValueError("Review the Area D sequence requirement")
    choices = re.split(r" or ", " ".join(lines[start + 1 :]), flags=re.IGNORECASE)
    found = set()
    for choice in choices:
        parts = re.fullmatch(
            r"(PHYS|BIOL|CHEM) *(\d{3,4}) and (?:\1 *)?(\d{4})L; "
            r"\1 *(\d{4}) and (?:\1 *)?(\d{4})L",
            choice,
        )
        if not parts:
            raise ValueError("Review the Area D lecture and lab connectors")
        subject, a, lab_a, b, lab_b = parts.groups()
        if (subject, a, lab_a) == ("PHYS", "221", "2211"):
            a = lab_a
        if a != lab_a or b != lab_b:
            raise ValueError("Check that each science lab accompanies its lecture")
        found.add(tuple(f"{subject} {n}" for n in (a, a + "L", b, b + "L")))
    if len(found) != len(choices) or found != set(map(tuple, facts.science_sequences)):
        raise ValueError("Review the BSCS science sequences against the general STEM list")
    return len(found)


def grouped_sequences(lines: list[str], facts: Facts) -> int:
    """In 2018–20 each subject has one lecture and its own lab in each group."""
    if not any(
        re.search(r"must take a science course sequence \(total 8 credit hours\) in Area D$", s)
        for s in lines
    ):
        raise ValueError("Review the Area D sequence obligation")
    found = {}
    for n in (1, 2):
        prefix = f"Area D2, Group {n}: "
        rows = [s.removeprefix(prefix) for s in lines if s.startswith(prefix)]
        if len(rows) != 1:
            raise ValueError(f"Review Area D2 group {n}")
        subjects = set()
        for pair in rows[0].split(" or "):
            match = re.fullmatch(r"\(([A-Z]+) (\d{4}) and \1 \2L\)", pair)
            if not match or match[1] in subjects:
                raise ValueError(f"Review the lecture and lab options in group {n}")
            subject = match[1]
            subjects.add(subject)
            lecture = f"{subject} {match[2]}"
            found.setdefault(subject, []).extend([lecture, lecture + "L"])
    if any(len(row) != 4 for row in found.values()) or sorted(found.values()) != sorted(
        facts.science_sequences
    ):
        raise ValueError("Review BSCS science pairs across both groups")
    return len(found)


def early_major_requirements(blocks: dict[str, list[str]], facts: Facts) -> dict[str, int]:
    lines = blocks["general education"]
    for area, key in (("A2", "math"), ("D1", "applied")):
        values = [s.removeprefix(f"Area {area}: ") for s in lines if s.startswith(f"Area {area}:")]
        if len(values) != 1 or values != facts.core[key]:
            raise ValueError(f"Review the BSCS-specific math choice in {area}")
    if (
        "Two credit hours from Area D" not in blocks["field"]
        or "Science Elective (4 Credit Hours)" not in blocks["field"]
        or facts.transfer_to != "field"
    ):
        raise ValueError("Review the Area F science elective and carryover")
    return {"math requirements": 2, "science sequences": grouped_sequences(lines, facts)}


def higher_math(lines: list[str], facts: Facts) -> int:
    """Check the two BSCS floors against the choices in their own areas."""
    math = [s for s in lines if "in Area A2" in s or "in Area D1" in s]
    if len(math) != 1:
        raise ValueError("Review the BSCS math requirements")
    minimum = re.fullmatch(
        r"Science Majors must take MATH 1113 or higher in Area A2 and "
        r"MATH (1190|1179) or higher in Area D1 *\.",
        math[0],
    )
    if not minimum:
        raise ValueError("Check whether the BSCS program permits higher math in A2 and D1")
    applied = ["MATH 1190", "MATH 2202"]
    if minimum[1] == "1179":
        applied.append("MATH 1179")
    compare("A2", {"MATH 1113", "MATH 1190"}, facts.core["math"])
    compare("D1", set(applied), facts.core["applied"])
    return 2


def major_carryovers(lines: list[str], facts: Facts) -> int:
    """Check both donor areas inside the forty-hour major, never across sections."""
    if facts.framework == "areas_a_to_e":
        expected = ["One credit hour from Area D1", "One credit hour from Area D2"]
    else:
        science = (
            "Natural Sciences" if facts.year < "2026" else "Technology, Mathematics, and Sciences"
        )
        expected = [
            "One (1) credit hour carried over from Applied Mathematics.",
            f"One (1) credit hour carried over from {science}.",
        ]
    rows = [
        s for s in lines if re.search(r"credit hours? (?:carried over )?from\b", s, re.IGNORECASE)
    ]
    if facts.transfer_to != "major" or sorted(rows) != sorted(expected):
        raise ValueError("Review both major carryovers and their donor areas")
    return len(rows)


def impacts_program(lines: list[str], facts: Facts) -> int:
    """Keep recommendations in the BSCS article distinct from Core IMPACTS requirements."""
    paragraph = " ".join(lines)
    if not re.search(
        r"should take MATH 1113 or higher in Mathematics & Quantitative Skills "
        r"and MATH 1179 or higher in Applied Math\.",
        paragraph,
        re.IGNORECASE,
    ) or not re.search(
        r"should take two four-hour laboratory sciences in (?:Natural Sciences|core IMPACTS)\. "
        r"Students may choose",
        paragraph,
        re.IGNORECASE,
    ):
        raise ValueError("Check the BSCS recommendation for mathematics and lab science")
    if facts.core_guidance:
        for key, courses in (
            ("math", ["MATH 1113", "MATH 1190"]),
            ("applied", ["MATH 1179", "MATH 1190", "MATH 2202"]),
        ):
            guide = facts.core_guidance.get(key)
            if not guide or guide.choose != 1 or sorted(guide.groups) != [[c] for c in courses]:
                raise ValueError(f"Check the published {key} recommendation")
    elif facts.year != "2024-2025":
        raise ValueError("Program advice is missing")
    return stem_pairs(lines, facts)


def program(lines: list[str], facts: Facts) -> dict[str, int]:
    """Check courses within their actual slots, including every concentration option."""
    if not TITLE.fullmatch(lines[0]):
        raise ValueError("Expected the Computer Science BSCS program")
    older = facts.year < "2020"
    headings = {
        "general education": "(?:General Education|Core IMPACTS)" + hours(42),
        "field": "(?:Lower Division|Core Field|Area F)" + hours(18),
        "major": "(?:Upper Division|Major (?:Core )?Requirements)" + hours(31 if older else 40),
    }
    if older:
        headings["additional"] = "Additional" + hours(12)
        headings["upper math"] = "Upper Division Math"
    headings["electives"] = (
        r"Major Electives *\(" + ("12" if older else "15") + r" Credit Hours?\)$"
    )
    if not older:
        for key, title in BRANCHES.items():
            headings[key] = title + " Concentration"
            headings[key + ".required"] = "Required Courses" + hours(12)
            headings[key + ".choice"] = "Elective(?: Courses)?" + hours(3)
    headings["free"] = "(?:University|Free) Electives" + hours(5)
    headings["total"] = "Program Total" + hours(120)
    blocks = sections(lines, headings)
    counts = {
        "field": compare("field", codes(blocks["field"]), facts.field),
        "major": compare("major", codes(blocks["major"]), facts.major + facts.major_choice),
        "electives": compare("electives", codes(blocks["electives"]), facts.elective_list),
    }
    if facts.year == "2017-2018":
        counts["science sequences"] = sequence_list(blocks["general education"], facts)
    if facts.year in ("2018-2019", "2019-2020"):
        counts.update(early_major_requirements(blocks, facts))
    if "2020" <= facts.year < "2024":
        general = blocks["general education"]
        counts["math requirements"] = higher_math(general, facts)
        if (
            "must take two four-hour laboratory sciences in Area D2. Students must choose"
            not in " ".join(general)
        ):
            raise ValueError("Review the BSCS lab science requirement")
        counts["science major pairs"] = stem_pairs(general, facts)
    if not older:
        counts["major carryovers"] = major_carryovers(blocks["major"], facts)
    if facts.framework == "core_impacts":
        counts["recommended science pairs"] = impacts_program(blocks["general education"], facts)
    if codes(blocks["free"]):
        raise ValueError("Review a named free elective")
    free = " ".join(blocks["free"])
    if facts.cumulative_minimum and not (
        re.search(r"grade of [“'\"‘]?D[”'\"’]? or better", free)
        and "2.00 cumulative GPA" in free
        and re.search(r"5 credit hours of 1000[-–]4000 level", free)
    ):
        raise ValueError("Review free elective level, cumulative GPA and grade")
    mentions = [line for line in lines if re.search(r"\bB\b", line) and "CSE 132" in line]
    compare("progression", codes(mentions, REFERENCE), facts.progression)
    if older:
        counts["additional"] = compare("additional", codes(blocks["additional"]), facts.additional)
        counts["upper math"] = compare("upper math", codes(blocks["upper math"]), facts.math_choice)
        group = re.search(
            r"CS 4504:[^\n]+\nor\nCS 4720:", "\n".join(blocks["major"]), re.IGNORECASE
        )
        if not group or set(facts.major_choice) != {"CS 4504", "CS 4720"}:
            raise ValueError("Check the upper-division alternative")
    else:
        electives = " ".join(blocks["electives"])
        if facts.year < "2024":
            quota = (
                "at least 9 credit hours within the discipline" in electives
                and "CS 3000-level or 4000-level course" in electives
            )
        else:
            quota = re.search(
                r"minimum of 9 credit hours of CS 3000[-–]4000 .*0[-–]6 credit hours",
                electives,
                re.IGNORECASE,
            )
        if facts.min_cs != 9 or not quota:
            raise ValueError("Review the CS elective quota")
        if facts.concentrations.keys() != BRANCHES.keys():
            raise ValueError("Check the published concentrations")
        for key, path in facts.concentrations.items():
            for part in ("required", "choice"):
                name = key + "." + part
                counts[name] = compare(name, codes(blocks[name]), getattr(path, part))
            notes = [s for s in blocks[key + ".choice"] if "in concentration" in s.lower()]
            compare(key + ".topics", codes(notes), path.topic_for)
    return counts


AREAS = {
    "writing": "A1",
    "math": "A2",
    "intro": "B1",
    "choice": "B2",
    "humanities": "C1",
    "arts": "C2",
    "applied": "D1",
    "science": "D2",
    "civics": "E1",
    "us": "E2",
    "world": "E3",
    "social": "E4",
}

IMPACTS = {
    "intro": "Critical Thinking 1",
    "choice": "Critical Thinking 2",
    "math": "Mathematics & Quantitative Skills",
    "civics": "Political Science",
    "us": r"U\.S\. History",
    "humanities": "Humanities",
    "arts": "Fine Arts",
    "writing": "Communicat(?:ion|ing) in Writing",
    "applied": "Applied Math",
    "science": "(?:Technology and Science|Natural Sciences)",
    "world": "World History",
    "social": "Social Sciences",
}


PHYSICS_NOTE = (
    r"Students cannot take both (PHYS \d{4})/L and (PHYS \d{4})/L nor "
    r"(PHYS \d{4})/L and (PHYS \d{4})/L\."
)


def physics_exclusions(courses: tuple[str, ...], facts: Facts) -> None:
    first, second, third, fourth = courses
    conflict = {
        frozenset((left + end, right + end))
        for left, right in ((first, second), (third, fourth))
        for end in ("", "L")
    }
    restrictions = {
        frozenset(pair) for pair in facts.exclusions if any(c.startswith("PHYS ") for c in pair)
    }
    if conflict != restrictions:
        raise ValueError("Review the physics exclusions for both lectures and labs")


def science_table(lines: list[str], facts: Facts) -> int:
    """Read only the science and engineering rows, even if other majors list the same codes."""
    label = "Science Majors and Engineering Majors: Select two course pairs from the following (8 Credit Hours)"
    if lines.count(label) != 1:
        raise ValueError("Review the science and engineering selection count")
    found = []
    for row in lines[lines.index(label) + 1 :]:
        if note := re.fullmatch("Please note: " + PHYSICS_NOTE, row):
            physics_exclusions(note.groups(), facts)
            break
        heading = LABEL.findall(row)
        if len(heading) != 2 or not re.search(r" and [A-Z]+ *\d{4}L *:", row):
            raise ValueError("Check the science and engineering lecture and lab connectors")
        lecture, lab = (f"{prefix} {number}" for prefix, number in heading)
        if lab != lecture + "L":
            raise ValueError("Review the science major lab code")
        found.append([lecture, lab])
    else:
        raise ValueError("Missing the physics exclusions")
    if sorted(found) != sorted(facts.science_pairs):
        raise ValueError("Review the approved lecture and lab combinations")
    return len(found)


def stem_pairs(lines: list[str], facts: Facts) -> int:
    """Check the major-specific sentence and its physics footnote within the same block."""
    normalized = " ".join(lines)
    # Both 1111/L and 1111/1111L identify the lecture and its own lab.
    normalized = re.sub(r"(\d{4})/\1L", r"\1/L", normalized)
    normalized = re.sub(r"\s+,", ",", normalized)
    match = re.search(
        r"\btwo four-hour laboratory sciences(?: in Area D2| in Natural Sciences| in core IMPACTS)?[.,] "
        r"Students (?:must|may) choose from ([^.]+)\. \*\s*" + PHYSICS_NOTE,
        normalized,
    )
    if not match or ", or " not in match[1]:
        raise ValueError("Review the major-specific laboratory choices and exclusions")
    courses = match[1].replace(", or ", ", ").split(", ")
    if any(not re.fullmatch(r"[A-Z]{2,6} \d{4}/L\*?", c) for c in courses):
        raise ValueError("Each laboratory selection must include a lecture and matching lab")
    options = [s.partition("/")[0] for s in courses]
    expected = facts.extra_science if facts.year == "2019-2020" else facts.science_pairs
    if facts.core_guidance:
        guidance = facts.core_guidance.get("science")
        if not guidance or guidance.choose != 2:
            raise ValueError("Check how many lab pairs are recommended")
        expected = guidance.groups
    if sorted([c, c + "L"] for c in options) != sorted(expected):
        raise ValueError("Review the list of approved lab pairs")
    physics_exclusions(match.groups()[1:], facts)
    return len(options)


def science_math_notes(lines: list[str], facts: Facts) -> int:
    """Keep the university's own two notes independently of the BSCS math floors."""
    notes = [s for s in lines if s.startswith("Science Majors: Students ") and "take MATH" in s]
    if facts.year == "2024-2025":
        if notes != [
            "Science Majors: Students should take MATH 1113 or higher.",
            "Science Majors: Students should take MATH 1179 or higher.",
        ]:
            raise ValueError("Review the Core IMPACTS science-major math footnotes")
        return len(notes)
    second = "1179" if facts.year >= "2023" else "1190"
    first = "1113 or higher" if facts.year == "2021-2022" else "1113"
    if notes != [
        f"Science Majors: Students must take MATH {first}",
        f"Science Majors: Students must take MATH {second} or higher",
    ]:
        raise ValueError("Review the A2 and D1 science-major footnotes independently")
    return len(notes)


def general_education(lines: list[str], facts: Facts) -> dict[str, int]:
    if "general education" not in lines[0].lower():
        raise ValueError("Expected the general education article")
    if facts.framework == "areas_a_to_e":
        headings = {k: rf"(?:Area )?{v}\s*:" for k, v in AREAS.items()}
    else:
        headings = {k: rf"(?:[IMPACTS]: )?{v}\s*\(\d" for k, v in IMPACTS.items()}
    blocks = sections(lines, headings)
    expected = {k: v for k, v in facts.core.items() if k not in {"engl1", "engl2"}}
    expected["writing"] = facts.core["engl1"] + facts.core["engl2"]
    counts = {}
    for key, choices in expected.items():
        printed = codes(blocks[key])
        if key == "choice":
            printed.update(codes([s for s in blocks[key] if "FL 1002" in s], REFERENCE))
        if facts.year == "2018-2019" and key == "choice":
            # Fall used the previous prefix for the same Area B2 course.
            if not {"CHNS 1002", "CHIN 1002"} <= set(choices) or not any(
                s.source_id == "usg.actions.2018-2019" and s.review_state == "checked"
                for s in facts.sources
            ):
                raise ValueError("Review the approved Chinese prefix change in Area B2")
            counts[key] = compare(key, printed, set(choices) - {"CHNS 1002"})
        elif facts.year == "2024-2025" and key in {"math", "applied"}:
            # Both online pages recommend a floor that the same year's PDF requires.
            # Check every broader choice against its specific review question.
            extra = {
                code
                for lead in facts.review_leads
                if lead.rule == "core." + key
                for code in lead.courses
            }
            counts[key] = compare(key, printed, set(choices) | extra)
        else:
            restricted = facts.year < "2024" and key in {"math", "applied"}
            counts[key] = compare(key, printed, choices, subset=restricted)
    labs = blocks["science"]
    if "2019" <= facts.year < "2025":
        counts["science math notes"] = science_math_notes(lines, facts)
    if "2019" <= facts.year < "2022":
        counts["science major pairs"] = stem_pairs(labs, facts)
    if "2022" <= facts.year < "2025":
        counts["science major pairs"] = science_table(labs, facts)
    if facts.year < "2025":
        counts["science"] = compare(
            "approved science",
            codes(labs),
            {c for group in facts.science_pairs for c in group},
            subset=True,
        )
    else:
        divide = next(
            (i for i, s in enumerate(labs) if s.startswith("And select additional")), None
        )
        if divide is None:
            raise ValueError("Review the science lab and additional coursework split")
        groups = set()
        for line in labs[:divide]:
            parts = codes([line])
            if parts:
                if len(parts) > 1 and " and " not in line:
                    raise ValueError("Review the lab pairing connector")
                groups.add(tuple(sorted(parts)))
        if groups != {tuple(sorted(group)) for group in facts.science_pairs}:
            raise ValueError("Check the lab combinations")
        counts["labs"] = len(groups)
        # The compiler already allows any two distinct lab courses. Combined
        # four-hour courses therefore appear in both published lists.
        combined = [p[0] for p in facts.science_pairs if len(p) == 1]
        counts["additional"] = compare(
            "additional science",
            codes(labs[divide:]),
            facts.science_extra + facts.additional_labs + combined,
        )
    return counts


def policies(lines: list[str]) -> dict[str, int]:
    if (
        "academic policies" not in lines[0].lower()
        or "graduation" not in " ".join(lines[1:]).lower()
    ):
        raise ValueError("Expected the academic policy index")
    return {"index": 1}


# (grading, graduation) from the links in each edition's academic policy index.
POLICY_ARTICLES = {
    "2016-2017": (2335, 2337),
    "2017-2018": (2678, 2680),
    "2018-2019": (3018, 3020),
    "2019-2020": (3167, 3169),
    "2020-2021": (3700, 3702),
    "2021-2022": (3971, 3973),
    "2022-2023": (4496, 4498),
    "2023-2024": (5844, 5846),
    "2024-2025": (6880, 6882),
    "2025-2026": (8254, 8256),
    "2026-2027": (9271, 9273),
}


def article_url(kind: str, year: str) -> str:
    if kind in PAGES:
        return EDITIONS[year][PAGES[kind]]
    if kind not in {"grading", "graduation"} or year not in POLICY_ARTICLES:
        raise ValueError("Review the grading and graduation links in the policy index")
    grading_id, graduation_id = POLICY_ARTICLES[year]
    navoid = grading_id if kind == "grading" else graduation_id
    return f"https://catalog.kennesaw.edu/content.php?catoid={EDITIONS[year]['catoid']}&navoid={navoid}"


def grading(lines: list[str], facts: Facts) -> dict[str, int]:
    """Recheck the passing grade and every column of the ordinary grade scale."""
    if "grading" not in lines[0].lower():
        raise ValueError("Expected the grading article")
    cells = " ".join(lines)
    if facts.year == "2016-2017":
        labels = [
            "Excellent",
            "Good",
            "Satisfactory",
            "Passing, but less than satisfactory",
            "Failing",
        ]
    elif "2020" <= facts.year < "2023":
        labels = ["Excellent", "Good", "Satisfactory", "Passing", "Failure"]
    else:
        labels = ["(Excellent)", "(Good)", "(Satisfactory)", "(Passing)", "(Failure)"]
    separator = "- " if "2020" <= facts.year < "2023" else " "
    rows = [
        f"{grade}{separator}{label} {4 - i}.00"
        for i, (grade, label) in enumerate(zip("ABCDF", labels, strict=True))
    ]
    if cells.count(" ".join(rows)) != 1:
        raise ValueError("Review the grade scale and the passing value of D")
    return {"grade scale": len(rows)}


def graduation(lines: list[str], facts: Facts) -> dict[str, int]:
    """Check composition and both divisions of the major, separately from current graduation."""
    if "graduation" not in lines[0].lower():
        raise ValueError("Expected the graduation article")
    if not any("Campus Writing Requirement" in line and "1102" in line for line in lines):
        raise ValueError("Missing campus writing requirement")
    body = " ".join(lines).replace("“", '"').replace("”", '"')
    if body.count('A grade of "C" or better is required for ENGL 1101 and ENGL 1102.') != 1:
        raise ValueError("Check both composition minimum grades")
    # The writing section supplies the full ENGL 1102 number in 2016–17.
    second = "102" if facts.year == "2016-2017" else "1102"
    if f'ENGL 1101 AND ENGL {second} require a grade of "C" or higher' not in body:
        raise ValueError("Compare general education with the campus writing requirement")
    field = (
        "the Core Field Requirements"
        if facts.year >= "2024"
        else "Lower Division Major Requirements"
    )
    if facts.year == "2023-2024":
        field += " (Area F)"
    if (
        body.count(
            'Complete the chosen program of study with the grade of "C" or better in all courses listed under the major, including those listed as '
            + field
            + "."
        )
        != 1
    ):
        raise ValueError("Check the major and field grade minimums")
    return {"composition": 2, "major and field": 2}


def review(page: Path, kind: str, facts: Facts, *, candidate: bool = False) -> dict[str, int]:
    if page.suffix != ".txt" or page.stat().st_size > 1024**2:
        raise ValueError("Provide a full rendered article up to 1 MiB")
    meta_file = page.with_suffix(".meta")
    if meta_file.stat().st_size > 16 * 1024:
        raise ValueError("Unexpected metadata size")
    raw = page.read_bytes()
    meta = json.loads(meta_file.read_text())
    url = article_url(kind, facts.year)
    if (
        not matches_url(meta["url"], url)
        or meta["format"] != "rendered text"
        or hashlib.sha256(raw).hexdigest() != meta["content_hash"]
    ):
        raise ValueError(f"Check the URL, file format and digest for the {kind} page")
    if not isinstance(meta["retrieved_at"], str):
        raise TypeError("Missing retrieval timestamp")
    TIMESTAMP.validate_python(meta["retrieved_at"])
    lines = content(raw.decode(), facts.year)
    counts = {
        "degree": program,
        "core": general_education,
        "graduation": graduation,
        "grading": grading,
    }.get(kind)
    checked = counts(lines, facts) if counts else policies(lines)
    if not candidate and not any(
        ref.review_state != "unavailable"
        and ref.edition == facts.year
        and ref.url == meta["url"]
        and ref.content_hash == meta["content_hash"]
        and ref.retrieved_at == meta["retrieved_at"]
        and ref.format == meta["format"]
        for ref in [*facts.sources, *(policy_sources() if facts.year == CURRENT else ())]
    ):
        raise ValueError("The page is not in this edition's reviewed ledger")
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", choices=YEARS)
    parser.add_argument("kind", choices=[*PAGES, "grading", "graduation"])
    parser.add_argument("page", type=Path)
    parser.add_argument(
        "--candidate",
        action="store_true",
        help="Check unpublished files without accepting the revision",
    )
    args = parser.parse_args()
    try:
        facts = Facts.model_validate_json((SOURCES / (args.year + ".json")).read_bytes())
        checked = review(args.page, args.kind, facts, candidate=args.candidate)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    state = "candidate" if args.candidate else "reviewed"
    blocks = "block" if len(checked) == 1 else "blocks"
    print(f"{args.year} {args.kind} · {state} · {len(checked)} {blocks} checked")


if __name__ == "__main__":
    main()
