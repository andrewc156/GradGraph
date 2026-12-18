"""Check uncapped repeat credit grants in reviewed, local KSU PDFs."""

import argparse
import json
import re
from bisect import bisect_right
from collections import defaultdict
from itertools import accumulate
from pathlib import Path

from packages.planner.catalog import YEARS, catalog
from packages.planner.course_pages import FIELD_EXPERIENCE
from packages.planner.directory import CreditDirectory, load_directory
from packages.planner.records import REPEATS, RepeatEvidence
from scripts.course_directory import HEADING, publication
from scripts.course_evidence import pages_of, read_pdf

CONTENT = "Document different content for each topic"
ENTIRE = "Document entirely different content from the previous offering"
TOPIC = "Document a different topic for each offering"

NOTES = [
    (r"(?:(?:The|This) )?Course may be repeated with a change (?:of|in) content", CONTENT),
    (r"Course may be repeated if the course content is different", CONTENT),
    (
        (
            r"(?:This )?Course may be repeated (?:more than once )?for credit provided "
            r"(?:that )?the (?:course )?content differs entirely from the previous offering"
        ),
        ENTIRE,
    ),
    (
        (
            r"This course may be repeated for credit more than once provided the course "
            r"content differs from the previous offering"
        ),
        CONTENT,
    ),
    (r"Can be repeated for credit if not duplicate topic", TOPIC),
    (r"May be repeated for credit when topics vary", TOPIC),
    (
        (
            r"This course is repeatable as long as the course topic is different from "
            r"the previously enrolled offering"
        ),
        TOPIC,
    ),
]
GRANTS = [
    (
        re.compile(
            r"(?:^|[.:;])\s*\*?" + pattern.replace(" ", r"\s+") + r"(?=[.;])", re.IGNORECASE
        ),
        condition,
    )
    for pattern, condition in NOTES
]


def topic_rule(body: str) -> tuple[str, int] | None:
    """Return the supported condition and its position in a single description."""
    hits = [(condition, m) for pattern, condition in GRANTS for m in pattern.finditer(body)]
    if not hits or len({note for note, _ in hits}) != 1:
        return None
    if len(re.findall(r"\brepeat\w*", body, re.IGNORECASE)) != len(hits):
        return None
    if re.search(r"\b(?:only once|up to|at most|maximum of|no more than)\b", body, re.IGNORECASE):
        return None
    condition, first = hits[0]
    if re.search(
        r"\b(?:only twice|twice only|limit(?:ed)?|approval|permission|total of|restricted)\b",
        body[first.end() :],
        re.IGNORECASE,
    ):
        return None
    return condition, body.lower().index("repeat", first.start())


def repeat_rule(code: str, hours: list[int], body: str) -> tuple[str, int] | None:
    if code != "IS 3397":
        return topic_rule(body) if all(hours) else None
    before, marker, note = body.partition("Notes:")
    if (
        hours != [0, 3]
        or not marker
        or re.search(
            r"\b(?:repeat\w*|only once|up to|at most|maximum|limit(?:ed)?|no more than)\b",
            before,
            re.IGNORECASE,
        )
    ):
        return None
    if " ".join(note.split()) != (
        "This course is repeatable for credit. If the student chooses to complete this course "
        "for three credit hours, their experience must include 150 field hours."
    ):
        return None
    return FIELD_EXPERIENCE, body.index("repeatable", len(before))


def recover(text: str, directory: CreditDirectory) -> dict[str, RepeatEvidence]:
    manifest = directory.manifest
    pages = pages_of(text, manifest.source)[manifest.first - 1 : manifest.last]
    body = "\n".join(pages)
    ends = list(accumulate(len(page) + 1 for page in pages))
    headings = list(HEADING.finditer(body))
    found = defaultdict(list)
    for i, heading in enumerate(headings):
        code = heading[1].upper() + " " + heading[2]
        if code not in directory.entries:
            continue
        begin = heading.end()
        end = headings[i + 1].start() if i + 1 < len(headings) else len(body)
        page = manifest.first + bisect_right(ends, heading.start())
        entry = directory.entries[code]
        if page != entry.page:
            continue
        found[code].append((begin, body[begin:end]))
    results = {}
    for code, fragments in sorted(found.items()):
        if len(fragments) != 1:
            continue
        offset, fragment = fragments[0]
        hours = directory.entries[code].hours
        rule = repeat_rule(code, hours, fragment)
        if not rule:
            continue
        condition, position = rule
        printed = manifest.first + bisect_right(ends, offset + position)
        results[code] = RepeatEvidence(
            hours=[h for h in hours if h > 0],
            source_id="courses." + manifest.source.edition,
            locator=f"{code} / Repeat credit / PDF p. {printed}",
            condition=condition,
        )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", choices=YEARS, required=True)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    expected = publication(catalog(args.year))
    _, text = read_pdf(args.pdf, args.year, expected)
    found = recover(text, load_directory(args.year))
    if args.candidate:
        with args.candidate.open("x", encoding="utf-8") as file:
            json.dump({key: item.model_dump() for key, item in found.items()}, file, indent=2)
            file.write("\n")
    elif found != REPEATS.get(args.year):
        parser.error("Repeat rules differ. Inspect a new --candidate before making changes.")
    print(f"{args.year} · {len(found)} repeat credit entries")


if __name__ == "__main__":
    main()
