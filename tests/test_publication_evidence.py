"""Check full-page selection and detect changes within a program or core block."""

import hashlib
import json

import pytest

from packages.planner.catalog import EDITIONS
from scripts.publication_evidence import (
    SOURCES,
    Facts,
    content,
    general_education,
    program,
    review,
    sequence_list,
)

YEAR = "2026-2027"
OLD = "2016-2017"


def edition(year=YEAR):
    return Facts.model_validate_json((SOURCES / (year + ".json")).read_bytes())


def labels(courses):
    return [f"{code}: Synthetic course" for code in courses]


def program_lines(facts):
    lines = [
        "Computer Science, B.S.",
        "Core IMPACTS Curriculum (42 Credit Hours)",
        "Core Field of Study (18 Credit Hours)",
        *labels(facts.field),
        "Major Requirements (40 Credit Hours)",
        *labels(facts.major),
        "Major Electives (15 Credit Hours)",
        "A minimum of 9 credit hours of CS 3000-4000 level and 0-6 credit hours from this list.",
        *labels(facts.elective_list),
    ]
    for key, name in [
        ("ai", "Artificial Intelligence"),
        ("data", "Data Science"),
        ("cyber", "Cyber and Network Security"),
    ]:
        branch = facts.concentrations[key]
        lines.extend(
            [
                name + " Concentration",
                "Required Courses (12 Credit Hours)",
                *labels(branch.required),
                "Elective Courses (3 Credit Hours)",
                *(
                    f"{code}: Example" + (" (in concentration)" if code in branch.topic_for else "")
                    for code in branch.choice
                ),
            ]
        )
    return lines + [
        "University Electives (5 Credit Hours)",
        "Earn a grade of D or better. Minimum 2.00 cumulative GPA.",
        "Free Electives (5 Credit Hours)",
        "Select 5 credit hours of 1000-4000 level courses.",
        "Program Total (120 Credit Hours)",
    ]


def full_text(lines):
    return "\n".join(
        [
            "Kennesaw State University",
            "Select a Publication",
            "2026-2027 Undergraduate Catalog",
            "2016-2017 Undergraduate Catalog [ARCHIVED CATALOG]",
            "2026-2027 Undergraduate Catalog",
            "Publication Search",
            "Help (opens a new window)",
            *lines,
        ]
    )


def test_active_edition_after_the_menu_governs():
    raw = full_text(["Computer Science, B.S."])
    assert content(raw, YEAR) == ["Computer Science, B.S."]
    with pytest.raises(ValueError):
        content(raw, OLD)
    with pytest.raises(ValueError):
        content(raw.replace("Kennesaw State University", "Another college"), YEAR)
    with pytest.raises(ValueError):
        content(raw.replace("Help (opens a new window)", "Home"), YEAR)


@pytest.mark.parametrize(
    "old,new",
    [
        ("Computer Science, B.S.", "Applied Computer Science, B.S."),
        ("18 Credit Hours", "15 Credit Hours"),
        ("9 credit hours", "6 credit hours"),
        ("0-6 credit hours", "0-9 credit hours"),
        ("2.00 cumulative GPA", "2.00 institutional GPA"),
        ("grade of D", "grade of F"),
        ("120 Credit Hours", "121 Credit Hours"),
        ("CSE 3801:", "CS 3801:"),
        ("CS 4491: Example (in concentration)", "CS 4491: Example"),
        ("CS 4850:", "CS 4851:"),
        ("Major Requirements", "Major Requirements\nCSE 9999: New Course"),
    ],
)
def test_a_changed_program_needs_manual_review(old, new):
    facts = edition()
    raw = full_text(program_lines(facts))
    counts = program(content(raw, YEAR), facts)
    assert counts["field"] == 7 and counts["major"] == 13 and counts["ai.choice"] == 4
    assert old in raw
    with pytest.raises(ValueError):
        program(content(raw.replace(old, new, 1), YEAR), facts)


def test_moving_a_course_between_branches_preserves_the_course_union_but_fails():
    facts = edition()
    lines = program_lines(facts)
    ai = lines.index("AI 3642: Synthetic course")
    data = lines.index("CS 4265: Synthetic course")
    lines[ai], lines[data] = lines[data], lines[ai]
    with pytest.raises(ValueError, match="ai.required"):
        program(lines, facts)


def test_accessing_a_candidate_does_not_approve_a_new_digest(tmp_path):
    facts = edition()
    raw = full_text(program_lines(facts)).encode()
    file = tmp_path / "program.txt"
    file.write_bytes(raw)
    meta = {
        "url": EDITIONS[YEAR]["bs_cs_url"],
        "format": "rendered text",
        "retrieved_at": "2026-12-18T00:00:00Z",
        "content_hash": hashlib.sha256(raw).hexdigest(),
    }

    def stage(**fields):
        file.with_suffix(".meta").write_text(json.dumps(meta | fields))

    stage()
    assert review(file, "degree", facts, candidate=True)["electives"] == 5
    with pytest.raises(ValueError, match="ledger"):
        review(file, "degree", facts)
    stage(url=EDITIONS[OLD]["bs_cs_url"])
    with pytest.raises(ValueError, match="URL"):
        review(file, "degree", facts, candidate=True)
    stage(content_hash="0" * 64)
    with pytest.raises(ValueError, match="digest"):
        review(file, "degree", facts, candidate=True)
    stage(retrieved_at="2026-12-18")
    with pytest.raises(ValueError):
        review(file, "degree", facts, candidate=True)


def core_example(facts):
    lines = ["General Education Core IMPACTS Curriculum"]
    for name, key, hours in [
        ("Critical Thinking 1", "intro", 2),
        ("Critical Thinking 2", "choice", 3),
        ("Mathematics & Quantitative Skills", "math", 3),
        ("Political Science", "civics", 3),
        ("U.S. History", "us", 3),
        ("Humanities", "humanities", 3),
        ("Fine Arts", "arts", 3),
        ("Communicating in Writing", "writing", 6),
        ("Applied Math", "applied", 3),
        ("Technology and Science", "science", 7),
        ("World History", "world", 3),
        ("Social Sciences", "social", 3),
    ]:
        lines.append(f"{name} ({hours} Credit Hours)")
        if key == "writing":
            lines.extend(labels(["ENGL 1101", "ENGL 1102"]))
        elif key == "science":
            lines.extend(" and ".join(labels(group)) for group in facts.science_pairs)
            lines.append("And select additional coursework (3 Credit Hours)")
            lines.extend(
                labels(
                    facts.science_extra
                    + facts.additional_labs
                    + ["SCI 1101K", "GEOG 1112K", "GEOG 1113K"]
                )
            )
        else:
            lines.extend(labels(facts.core[key]))
    return lines


@pytest.mark.parametrize(
    "old,new",
    [
        (" and CSE 1321L:", " or CSE 1321L:"),
        (" and CHEM 1211L:", " and CHEM 1212L:"),
        ("CSE 1321:", "CS 1301:"),
        ("ARAB 1001:", "ARAB 1101:"),
        ("Social Sciences (3 Credit Hours)", "Sociology"),
        ("And select additional", "Instead select additional"),
    ],
)
def test_reconcile_the_specific_core_block_and_lab_connectors(old, new):
    facts = edition()
    original = core_example(facts)
    assert general_education(original, facts)["labs"] == 14
    text = "\n".join(original)
    assert old in text
    with pytest.raises(ValueError):
        general_education(text.replace(old, new, 1).splitlines(), facts)


def test_2017_program_science_sequences_are_narrower_than_the_general_stem_list():
    facts = edition("2017-2018")
    heading = "Majors must take a science course sequence (total 8 credit-hours) in Area D:"
    intro = "PHYS1111 and PHYS1111L; PHYS1112 and PHYS1112L"
    physics = "PHYS221 and PHYS2211L; PHYS2212 and PHYS2212L"
    chemistry = "CHEM1211 and CHEM1211L; CHEM1212 and CHEM1212L"
    biology = "BIOL1107 and 1107L; BIOL1108 and 1108L"
    rows = [heading, physics, "Or", biology, "Or", chemistry]
    assert sequence_list(rows, facts) == 3
    assert ["PHYS 1111", "PHYS 1111L"] in facts.science_pairs
    for changed in [
        [heading, intro, *rows[2:]],
        [*rows, "Or", intro],
        [*rows, "Or", biology],
        [heading.replace("must", "may"), *rows[1:]],
        [heading, physics.replace("2211L", "1111L"), *rows[2:]],
        [heading, physics.replace(" and ", " or "), *rows[2:]],
    ]:
        with pytest.raises(ValueError):
            sequence_list(changed, facts)
    facts.science_sequences.append(["PHYS 1111", "PHYS 1111L", "PHYS 1112", "PHYS 1112L"])
    with pytest.raises(ValueError, match="BSCS science"):
        sequence_list(rows, facts)
