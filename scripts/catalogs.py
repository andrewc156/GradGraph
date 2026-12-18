"""Build executable rules from small, independently reviewed KSU edition snapshots."""

import argparse
import json
from itertools import combinations
from typing import Literal

from pydantic import Field

from packages.planner.catalog import (
    CURRENT,
    DATA,
    EDITIONS,
    YEARS,
    Branch,
    CoreGuidance,
    Course,
    CourseDirectory,
    Edition,
    LabRoute,
    ReviewLead,
    Rule,
    Source,
    course_id,
    edition_version,
    policy_sources,
)
from packages.planner.records import CourseCode, Identifier, Model

SOURCES = DATA / "sources" / "editions"


class Pathway(Model):
    required: list[CourseCode]
    choice: list[CourseCode]
    topic_for: list[CourseCode]


class Facts(Model):
    year: str
    title: Literal["Computer Science, B.S."]
    university: Literal["Kennesaw State University"]
    level: Literal["Undergraduate"]
    total: Literal[120]
    framework: Literal["areas_a_to_e", "core_impacts"]
    core: dict[str, list[CourseCode]]
    science_pairs: list[list[CourseCode]]
    science_extra: list[CourseCode] = Field(default_factory=list)
    additional_labs: list[CourseCode] = Field(default_factory=list)
    science_sequences: list[list[CourseCode]] = Field(default_factory=list)
    extra_science: list[list[CourseCode]] = Field(default_factory=list)
    field: list[CourseCode]
    major: list[CourseCode]
    major_choice: list[CourseCode] = Field(default_factory=list)
    additional: list[CourseCode] = Field(default_factory=list)
    math_choice: list[CourseCode] = Field(default_factory=list)
    transfer_to: Literal["field", "major"]
    progression: list[CourseCode]
    elective_list: list[CourseCode]
    min_cs: int
    concentrations: dict[Branch, Pathway]
    exclusions: list[list[CourseCode]]
    titles: dict[CourseCode, str]
    course_details: CourseDirectory | None = Field(default=None, exclude_if=lambda x: x is None)
    credit_overrides: dict[CourseCode, int]
    variable_credits: dict[CourseCode, list[int]] = Field(default_factory=dict)
    review_leads: list[ReviewLead] = Field(default_factory=list)
    cumulative_minimum: bool = False
    permissions: list[CourseCode]
    sources: list[Source]
    notes: list[str]
    recommendations: list[str]
    core_restrictions: dict[str, Identifier] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    core_guidance: dict[str, CoreGuidance] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    cautions: dict[CourseCode, str] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    online_rules: list[Identifier] = Field(default_factory=list, exclude_if=lambda v: not v)
    coverage: dict[str, str]


CORE = {
    "intro": ("Critical thinking 1", 2),
    "choice": ("Critical thinking 2", 3),
    "math": ("Mathematics and quantitative skills", 3),
    "civics": ("American government", 3),
    "us": ("U.S. history", 3),
    "humanities": ("Humanities", 3),
    "arts": ("Fine arts", 3),
    "engl1": ("Composition I", 3),
    "engl2": ("Composition II", 3),
    "applied": ("Applied mathematics", 3),
    "world": ("World history", 3),
    "social": ("Social sciences", 3),
}
OLD = {
    "engl1": "A1",
    "engl2": "A1",
    "math": "A2",
    "intro": "B1",
    "choice": "B2",
    "humanities": "C1",
    "arts": "C2",
    "applied": "D1",
    "civics": "E1",
    "us": "E2",
    "world": "E3",
    "social": "E4",
}
IMPACTS = {
    "intro": "I",
    "choice": "I",
    "math": "M",
    "civics": "P",
    "us": "P",
    "humanities": "A",
    "arts": "A",
    "engl1": "C",
    "engl2": "C",
    "applied": "T",
    "world": "S",
    "social": "S",
}


def science_options(f: Facts) -> list[list[str]]:
    if f.science_sequences:
        return f.science_sequences
    options = []
    for first, second in combinations(f.science_pairs, 2):
        if not any(set(pair) <= set(first + second) for pair in f.exclusions):
            options.append(first + second)
    for pair in f.science_pairs:
        for single in f.science_extra:
            if single not in pair and not any(set(x) <= set(pair + [single]) for x in f.exclusions):
                options.append(pair + [single])
    return options


def reviewed_courses(f: Facts) -> dict[str, Course]:
    directory = f.course_details
    entries = directory.entries if directory else {}
    if directory:
        if entries.keys() - f.titles.keys():
            raise ValueError("Unknown course in course directory")
        for key, source in directory.sources.items():
            if (
                key != source.source_id
                or source.edition != f.year
                or source.review_state != "checked"
            ):
                raise ValueError("Course evidence must be reviewed for the same edition")
            if source.format == "PDF" and not any(
                ref.source_id in {f"degree.{f.year}", f"archive.{f.year}"}
                and ref.edition == f.year
                and ref.format == "PDF"
                and ref.review_state == "checked"
                and ref.url.partition("#")[0] == source.url
                and ref.content_hash == source.content_hash
                for ref in f.sources
            ):
                raise ValueError("Match the course directory PDF to a reviewed degree or archive")
    courses = {}
    linked = set()
    for code, listed in f.titles.items():
        credits = f.credit_overrides.get(code, 3)
        variable = f.variable_credits.get(code, [])
        entry = entries.get(code)
        link = None
        if entry:
            if entry.hours != sorted({credits, *variable}):
                raise ValueError(f"Credit values disagree with the course entry for {code}")
            source = directory.sources.get(entry.source_id)
            if not source or (source.format == "PDF") != (entry.page is not None):
                raise ValueError(f"Missing source or PDF page for {code}")
            if entry.page:
                link = source.located(f"{code} / PDF p. {entry.page}").url
            else:
                if source.source_id != f"course.{code.replace(' ', '')}.{f.year}":
                    raise ValueError(f"Wrong course source for {code}")
                coid = course_id(source.url, f.year, code)
                if coid in linked:
                    raise ValueError(f"Reused course entry for {code}")
                linked.add(coid)
                link = source.url
        courses[code] = Course(
            code=code,
            title=entry.title if entry else listed,
            credits=credits,
            variable=variable,
            permission=code in f.permissions,
            detail_url=link,
            listed_title=listed if entry and entry.title.casefold() != listed.casefold() else None,
        )
    return courses


def grade_evidence(f: Facts, rules: list[Rule]) -> tuple[list[Source], dict[str, str]]:
    sources = [s.located() for s in f.sources]
    keys = {
        "B": f"degree.{f.year}",
        "C": f"historical.grades.{f.year}",
        "D": f"historical.passing.{f.year}",
    }
    if f.year == CURRENT:
        keys.update(C=f"graduation.{f.year}", D=f"grading.{f.year}")
        existing = {s.source_id for s in sources}
        sources.extend(
            s
            for s in policy_sources()
            if s.source_id in keys.values() and s.source_id not in existing
        )
    checked = {s.source_id for s in sources if s.review_state == "checked"}
    coverage = dict(f.coverage)
    for rule in rules:
        key = keys[rule.grade]
        if key in checked:
            rule.grade_source_id = key
        else:
            coverage["grades"] = "partial"
    return sources, coverage


def compile_edition(f: Facts) -> Edition:
    entry = EDITIONS[f.year]
    if set(f.core) != CORE.keys() or entry["expected_general_education_framework"] != f.framework:
        raise ValueError("Wrong core distribution")
    if set(f.titles) & set(f.credit_overrides) != set(f.credit_overrides):
        raise ValueError(f"Missing course title {set(f.credit_overrides) - set(f.titles)}")
    courses = reviewed_courses(f)
    degree = f"degree.{f.year}"
    core = f"core.{f.year}"
    if not all(
        any(s.source_id == key and s.review_state != "unavailable" for s in f.sources)
        for key in (degree, core)
    ):
        raise ValueError("Missing edition-specific core or program evidence")
    modern = f.framework == "core_impacts"
    if f.core_guidance.keys() - {*f.core, "science"}:
        raise ValueError("Program guidance references an unknown core requirement")
    if f.core_restrictions.keys() - {*f.core, "science"}:
        raise ValueError("Program restriction references an unknown core requirement")
    sources = {s.source_id for s in f.sources if s.review_state in {"checked", "conflict"}}
    if not set(f.core_restrictions.values()) <= sources & {degree, f"live.{f.year}"}:
        raise ValueError("Use a reviewed BSCS entry to restrict a core course")
    groups = IMPACTS if modern else OLD
    rules = []
    for key, allowed in f.core.items():
        label, hours = CORE[key]
        area = groups[key] if modern else "Area " + groups[key]
        if not modern and key in {"intro", "choice"}:
            label = "Institutional option"
        rules.append(
            Rule(
                id="core." + key,
                group="core",
                title=f"{area} · {label}",
                operator="course" if len(allowed) == 1 else "any_of",
                hours=hours,
                grade="C" if key.startswith("engl") else "D",
                courses=allowed,
                guidance=f.core_guidance.get(key),
                program_source_id=f.core_restrictions.get(key),
                source_id=core,
                locator=f"{area} / {label}",
            )
        )
    rules.append(
        Rule(
            id="core.science",
            group="core",
            title="T · Technology and science" if modern else "Area D2 · Lab sciences",
            operator="sequence",
            hours=7,
            grade="D",
            bundles=science_options(f),
            guidance=f.core_guidance.get("science"),
            program_source_id=f.core_restrictions.get("science"),
            lab_route=LabRoute(four_hour=f.science_pairs, one_hour=f.additional_labs)
            if f.additional_labs
            else None,
            source_id=core,
            locator="Technology and science" if modern else "Area D2",
        )
    )

    def required(group, codes):
        return [
            Rule(
                id=f"{group}." + c.replace(" ", ""),
                group=group,
                title=c + " · " + courses[c].title,
                operator="course",
                hours=courses[c].credits,
                grade="B" if c in f.progression else "C",
                courses=[c],
                source_id=degree,
                locator=f"{group.title()} / {c}",
            )
            for c in codes
        ]

    for group, codes in (("field", f.field), ("major", f.major), ("additional", f.additional)):
        rules.extend(required(group, codes))
    for group, choices, title in (
        ("major", f.major_choice, "Major course choice"),
        ("additional", f.math_choice, "Upper-division mathematics"),
    ):
        if choices:
            rules.append(
                Rule(
                    id=group + ".choice",
                    group=group,
                    title=title,
                    operator="any_of",
                    hours=3,
                    courses=choices,
                    grade="C",
                    source_id=degree,
                    locator=title,
                )
            )
    if f.extra_science:
        rules.append(
            Rule(
                id="field.science",
                group="field",
                title="Additional science elective",
                operator="sequence",
                hours=4,
                bundles=f.extra_science,
                grade="C",
                source_id=degree,
                locator="Area F / Science elective",
            )
        )
    # The fourth hour comes from a four-credit math course or a lab component.
    # In an ordered science sequence only the second lab has a surplus hour.
    math = [c for c in f.core["applied"] if courses[c].credits == 4]
    labs = [pair[-1] for pair in (f.science_sequences or f.science_pairs)]
    for slot, label, donors in (
        ("applied", "Mathematics", math),
        ("science", "Laboratory science", labs),
    ):
        rules.append(
            Rule(
                id="carry." + slot,
                group=f.transfer_to,
                title=label + " surplus",
                hours=1,
                grade="C",
                operator="carryover",
                donor="core." + slot,
                courses=donors,
                source_id=degree,
                locator=f.transfer_to.title() + " / carryover",
            )
        )
    rules.append(
        Rule(
            id="free",
            group="free",
            title="Free electives",
            hours=5,
            operator="credits_from",
            grade="D",
            source_id=degree,
            locator="Free electives",
        )
    )
    pathways = {
        "general": [
            Rule(
                id="electives.general",
                group="electives",
                title="Major electives",
                operator="credits_from",
                grade="C",
                hours=15 if f.min_cs else 12,
                courses=f.elective_list,
                min_cs=f.min_cs,
                max_other=6 if f.min_cs else None,
                count=None if f.min_cs else 4,
                source_id=degree,
                locator="Major electives",
            )
        ]
    }
    for path, spec in f.concentrations.items():
        pathways[path] = required("electives", spec.required) + [
            Rule(
                id="electives." + path,
                group="electives",
                title="Concentration elective",
                operator="any_of",
                grade="C",
                hours=3,
                courses=spec.choice,
                topic_for=spec.topic_for,
                source_id=degree,
                locator=path + " / elective courses",
            )
        ]
    all_rules = rules + [r for branch in pathways.values() for r in branch]
    selected = {rule.id: rule for rule in all_rules if rule.id in f.online_rules}
    if len(selected) != len(f.online_rules):
        raise ValueError("Unknown or repeated online rule")
    for rule in selected.values():
        use_core = rule.group == "core"
        ref = f"live.core.{f.year}" if use_core else f"live.{f.year}"
        url = entry["general_education_url" if use_core else "bs_cs_url"]
        if ref not in sources or not any(
            s.source_id == ref
            and s.url == url
            and s.edition == f.year
            and s.format == "rendered text"
            for s in f.sources
        ):
            raise ValueError(f"Missing reviewed online source for {rule.id}")
        rule.source_id = ref
    sources, coverage = grade_evidence(f, all_rules)
    edition = Edition(
        version="",
        year=f.year,
        program=f.title,
        institution=f.university,
        level=f.level,
        framework=f.framework,
        rules=rules,
        pathways=pathways,
        courses=courses,
        exclusions=f.exclusions,
        sources=sources,
        notes=f.notes,
        coverage=coverage
        | {
            "course_details": "checked"
            if all(c.detail_url for c in courses.values())
            else "partial"
        },
        progression=f.progression,
        recommendations=[*f.recommendations, *f.cautions.values()],
        cautions=f.cautions,
        review_leads=f.review_leads,
        cumulative_minimum=f.cumulative_minimum,
    )
    for key, hours in entry["expected_bucket_hours"].items():
        group = {
            "general_education": "core",
            "major_electives": "electives",
            "major_electives_or_concentration": "electives",
        }.get(key, key)
        for branch in pathways:
            actual = sum(rule.hours for rule in edition.requirements(branch) if rule.group == group)
            if actual != hours:
                raise ValueError(f"{edition.year} {branch} {group} {actual} vs {hours}")
    return edition


def build(year: str, check: bool):
    source = SOURCES / f"{year}.json"
    raw = source.read_bytes()
    facts = Facts.model_validate_json(raw)
    if facts.year != year:
        raise ValueError("Source path and edition disagree")
    result = compile_edition(facts)
    result.version = edition_version(json.loads(raw), result)
    payload = result.model_dump_json(indent=2) + "\n"
    path = DATA / "catalogs" / year / "degree.json"
    if check:
        if not path.exists() or path.read_text() != payload:
            raise ValueError(f"{year} is stale. Rebuild after reviewing the changes.")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload)
    print(f"{year} {result.version} · {len(result.pathways)} pathways · 120 credits")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", choices=YEARS)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for year in [args.year] if args.year else YEARS:
        build(year, args.check)
