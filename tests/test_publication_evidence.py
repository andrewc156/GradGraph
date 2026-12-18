"""Check full-page selection and detect changes within a program or core block."""

import hashlib
import json

import pytest

from packages.planner.catalog import EDITIONS, policy_sources
from scripts.publication_evidence import (
    SOURCES,
    Facts,
    article_url,
    content,
    early_major_requirements,
    general_education,
    grading,
    graduation,
    higher_math,
    major_carryovers,
    matches_url,
    program,
    review,
    science_math_notes,
    science_table,
    sequence_list,
    stem_pairs,
)

YEAR = "2026-2027"
OLD = "2016-2017"


def edition(year=YEAR):
    return Facts.model_validate_json((SOURCES / (year + ".json")).read_bytes())


@pytest.mark.parametrize("year", EDITIONS)
def test_edition_has_distinct_degree_core_policy_index_and_both_grade_articles(year):
    sources = list(edition(year).sources)
    if year == YEAR:
        sources.extend(policy_sources())
    digests = set()
    for kind in ("degree", "core", "policies", "graduation", "grading"):
        expected = article_url(kind, year)
        captures = {
            (r.content_hash, r.retrieved_at)
            for r in sources
            if r.edition == year
            and r.format == "rendered text"
            and matches_url(r.url, expected)
            and r.review_state in {"checked", "conflict"}
        }
        assert len(captures) == 1, (year, kind)
        digest, date = captures.pop()
        assert date and len(digest) == 64
        digests.add(digest)
    assert len(digests) == 5


def labels(courses):
    return [f"{code}: Synthetic course" for code in courses]


def program_lines(facts):
    lines = [
        "Computer Science, B.S.",
        "Core IMPACTS Curriculum (42 Credit Hours)",
        (
            "Majors should take MATH 1113 or higher in Mathematics & Quantitative Skills "
            "and MATH 1179 or higher in Applied Math."
        ),
        (
            "They should take two four-hour laboratory sciences in core IMPACTS. "
            "Students may choose from BIOL 1107/L, BIOL 1108/L, PHYS 1111/L, PHYS 1112/L, "
            "PHYS 2211/L, PHYS 2212/L, CHEM 1211/L, or CHEM 1212/L."
        ),
        "* Students cannot take both PHYS 1111/L and PHYS 2211/L nor PHYS 1112/L and PHYS 2212/L.",
        "Core Field of Study (18 Credit Hours)",
        *labels(facts.field),
        "Major Requirements (40 Credit Hours)",
        *labels(facts.major),
        "One (1) credit hour carried over from Applied Mathematics.",
        "One (1) credit hour carried over from Technology, Mathematics, and Sciences.",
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
        ("should take MATH", "must take MATH"),
        ("may choose from", "must choose from"),
        ("1113 or higher", "1113"),
        ("PHYS 1111/L", "PHYS 2211/L"),
        ("One (1) credit hour", "Two (2) credit hours"),
        ("Technology, Mathematics, and Sciences.", "Applied Mathematics."),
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


@pytest.mark.parametrize("year", ["2018-2019", "2019-2020"])
def test_general_stem_choices_do_not_override_program_math_or_lecture_lab_pairing(year):
    facts = edition(year)
    lines = [
        "Area A2: MATH 1113",
        "Area D1: MATH 1190",
        "Majors must take a science course sequence (total 8 credit hours) in Area D",
        "Area D2, Group 1: (BIOL 1107 and BIOL 1107L) or (CHEM 1211 and CHEM 1211L) or (PHYS 2211 and PHYS 2211L)",
        "Area D2, Group 2: (CHEM 1212 and CHEM 1212L) or (PHYS 2212 and PHYS 2212L) or (BIOL 1108 and BIOL 1108L)",
    ]
    field = ["Two credit hours from Area D", "Science Elective (4 Credit Hours)"]

    def verify(rows, other=field):
        return early_major_requirements({"general education": rows, "field": other}, facts)

    assert verify(lines) == {"math requirements": 2, "science sequences": 3}
    for original, changed in [
        ("1113", "1112"),
        ("1190", "1190 or higher"),
        ("must take", "should take"),
        ("Group 1", "Group 2"),
        (" or ", " and "),
        ("2211", "1111"),
        ("2212L", "2211L"),
        ("8 credit", "7 credit"),
        ("BIOL 1107 and", "CHEM 1107 and"),
        ("CHEM 1212", "BIOL 1108"),
    ]:
        with pytest.raises(ValueError):
            verify([s.replace(original, changed) for s in lines])
    for missing in (field[:1], field[1:]):
        with pytest.raises(ValueError, match="Area F"):
            verify(lines, missing)
    facts.science_sequences[0][2:], facts.science_sequences[1][2:] = (
        facts.science_sequences[1][2:],
        facts.science_sequences[0][2:],
    )
    with pytest.raises(ValueError, match="both groups"):
        verify(lines)


@pytest.mark.parametrize("year", ["2019-2020", "2020-2021", "2024-2025"])
def test_stem_list_and_exclusions_apply_to_lecture_lab_combinations(year):
    facts = edition(year)
    listing = (
        "Choose two four-hour laboratory sciences. Students must choose from BIOL 1107/L, "
        "BIOL 1108/L, CHEM 1211/L, CHEM 1212/L, PHYS 1111/L*, PHYS 1112/L, PHYS 2211/L*, or PHYS 2212/L. "
        "* Students cannot take both PHYS 1111/L and PHYS 2211/L nor PHYS 1112/L and PHYS 2212/L."
    )
    assert stem_pairs([listing], facts) == 8
    assert stem_pairs([listing.replace("1111/L", "1111/1111L")], facts) == 8
    for source, replacement in [
        ("1111/L", "1111/1112L"),
        ("CHEM 1212/L", "CHEM 1211/L"),
        ("CHEM 1212/L", "CHEM 1212"),
        (", or PHYS", ", and PHYS"),
        ("two four-hour", "one four-hour"),
        ("cannot", "can"),
        ("1112/L and PHYS 2212/L", "1112/L and PHYS 2211/L"),
    ]:
        with pytest.raises(ValueError):
            stem_pairs([listing.replace(source, replacement)], facts)
    facts.exclusions.remove(["PHYS 1111L", "PHYS 2211L"])
    with pytest.raises(ValueError, match="physics exclusions"):
        stem_pairs([listing], facts)


@pytest.mark.parametrize(
    "year,minimum",
    [("2020-2021", "1190"), ("2021-2022", "1190"), ("2022-2023", "1190"), ("2023-2024", "1179")],
)
def test_program_math_floor_in_each_area_needs_its_own_language(year, minimum):
    facts = edition(year)
    line = f"Science Majors must take MATH 1113 or higher in Area A2 and MATH {minimum} or higher in Area D1 ."
    assert higher_math([line], facts) == 2
    for different in (
        line.replace(" or higher in Area A2", " in Area A2"),
        line.replace(" or higher in Area D1", " in Area D1"),
        line.replace(minimum, "1179" if minimum == "1190" else "1190"),
        line.replace("must", "should"),
        line.replace("and", "or"),
    ):
        with pytest.raises(ValueError):
            higher_math([different], facts)
    facts.core["math"].append("MATH 2202")
    with pytest.raises(ValueError, match="A2"):
        higher_math([line], facts)


@pytest.mark.parametrize("year", ["2020-2021", "2021-2022", "2022-2023", "2023-2024"])
def test_each_areas_degree_has_exactly_one_major_hour_from_each_donor(year):
    facts = edition(year)
    d1 = "One credit hour from Area D1"
    d2 = "One credit hour from Area D2"
    assert major_carryovers([d2, d1], facts) == 2
    for rows in ([d1], [d2, d2], [d1, d2, d2], ["Two credit hours from Area D1", d2]):
        with pytest.raises(ValueError, match="carryovers"):
            major_carryovers(rows, facts)
    facts.transfer_to = "field"
    with pytest.raises(ValueError, match="carryovers"):
        major_carryovers([d1, d2], facts)


@pytest.mark.parametrize("year", ["2022-2023", "2023-2024", "2024-2025"])
def test_major_table_cannot_borrow_a_lab_from_health_or_another_subject(year):
    choices = (
        "BIOL 1107",
        "BIOL 1108",
        "CHEM 1211",
        "CHEM 1212",
        "PHYS 1111",
        "PHYS 1112",
        "PHYS 2211",
        "PHYS 2212",
    )
    facts = edition(year)
    heading = "Science Majors and Engineering Majors: Select two course pairs from the following (8 Credit Hours)"
    rows = [f"{c}: Lecture and {c}L: Lab" for c in choices]
    footnote = "Please note: Students cannot take both PHYS 1111/L and PHYS 2211/L nor PHYS 1112/L and PHYS 2212/L."
    other = ["Health Majors:", "CHEM 1151: Lecture and CHEM 1151L: Lab", *rows]
    assert science_table([heading, *rows, footnote, *other], facts) == 8
    for changed in (
        [heading, *rows[1:], footnote, *other],
        [heading, *rows[1:], other[1], footnote, *other],
        [heading.replace("two", "one"), *rows, footnote, *other],
        [heading, rows[0].replace("1107L", "1108L"), *rows[1:], footnote, *other],
        [heading, rows[0].replace(" and ", " or "), *rows[1:], footnote, *other],
        [heading, *rows, footnote.replace("1111", "1112"), *other],
        [heading, *rows],
    ):
        with pytest.raises(ValueError):
            science_table(changed, facts)


@pytest.mark.parametrize(
    "start,first,second",
    [
        (2019, "1113", "1190"),
        (2020, "1113", "1190"),
        (2021, "1113 or higher", "1190"),
        (2022, "1113", "1190"),
        (2023, "1113", "1179"),
    ],
)
def test_core_science_math_note_is_checked_against_its_own_publication(start, first, second):
    facts = edition(f"{start}-{start + 1}")
    rows = [
        f"Science Majors: Students must take MATH {first}",
        f"Science Majors: Students must take MATH {second} or higher",
    ]
    assert science_math_notes(rows, facts) == 2
    for changed in (
        [rows[0].replace("must", "should"), rows[1]],
        [rows[0], rows[1].removesuffix(" or higher")],
        rows[::-1],
    ):
        with pytest.raises(ValueError, match="footnotes"):
            science_math_notes(changed, facts)


def test_online_impacts_math_recommendations_do_not_override_the_archived_must():
    facts = edition("2024-2025")
    notes = [f"Science Majors: Students should take MATH {n} or higher." for n in ("1113", "1179")]
    assert science_math_notes(notes, facts) == 2
    for change in [
        notes[::-1],
        notes[:1],
        [notes[0].replace("should", "must"), notes[1]],
        [notes[0], notes[1].replace("1179", "1190")],
    ]:
        with pytest.raises(ValueError, match="footnotes"):
            science_math_notes(change, facts)


@pytest.mark.parametrize(
    "year",
    [
        OLD,
        "2017-2018",
        "2018-2019",
        "2019-2020",
        "2020-2021",
        "2021-2022",
        "2022-2023",
        "2023-2024",
        "2024-2025",
        "2025-2026",
        YEAR,
    ],
)
def test_grading_article_checks_each_letter_and_points(year):
    facts = edition(year)
    if year in {OLD, "2017-2018", "2018-2019"}:
        labels = [
            "Excellent",
            "Good",
            "Satisfactory",
            "Passing, but less than satisfactory",
            "Failing",
        ]
    elif year in {"2019-2020", "2020-2021", "2021-2022", "2022-2023"}:
        labels = ["Excellent", "Good", "Satisfactory", "Passing", "Failure"]
    else:
        labels = ["(Excellent)", "(Good)", "(Satisfactory)", "(Passing)", "(Failure)"]
    body = ["Grading policies"] + [
        f"{c} {s} {p}.00" for c, s, p in zip("ABCDF", labels, "43210", strict=True)
    ]
    if year in {"2019-2020", "2020-2021", "2021-2022", "2022-2023"}:
        body[1:] = [line[0] + "-" + line[1:] for line in body[1:]]
    assert grading(body, facts) == {"grade scale": 5}
    for index in range(1, len(body)):
        altered = body.copy()
        altered[index] = altered[index].replace(".00", ".01")
        with pytest.raises(ValueError, match="grade scale"):
            grading(altered, facts)
    with pytest.raises(ValueError):
        grading([*body, *body], facts)


@pytest.mark.parametrize(
    "year,printed,field",
    [
        (OLD, "102", "Lower Division Major Requirements"),
        ("2017-2018", "1102", "Lower Division Major Requirements"),
        ("2018-2019", "1102", "Lower Division Major Requirements"),
        ("2019-2020", "1102", "Lower Division Major Requirements"),
        ("2020-2021", "1102", "Lower Division Major Requirements"),
        ("2021-2022", "1102", "Lower Division Major Requirements"),
        ("2022-2023", "1102", "Lower Division Major Requirements"),
        ("2023-2024", "1102", "Lower Division Major Requirements (Area F)"),
        ("2024-2025", "1102", "the Core Field Requirements"),
        ("2025-2026", "1102", "the Core Field Requirements"),
        (YEAR, "1102", "the Core Field Requirements"),
    ],
)
def test_campus_writing_and_major_minimums_are_checked_independently(year, printed, field):
    facts = edition(year)
    article = [
        "Graduation requirements",
        f"ENGL 1101 AND ENGL {printed} require a grade of “C” or higher",
        "Complete the chosen program of study with the grade of “C” or better in all courses listed under the major, including those listed as "
        + field
        + ".",
        "ENGL 1101 and 1102 – Campus Writing Requirement",
        "A grade of “C” or better is required for ENGL 1101 and ENGL 1102.",
    ]
    assert graduation(article, facts) == {"composition": 2, "major and field": 2}
    for i in (1, 2, 4):
        altered = article.copy()
        altered[i] = altered[i].replace("“C”", "“D”")
        with pytest.raises(ValueError):
            graduation(altered, facts)
    with pytest.raises(ValueError, match="field"):
        graduation([s.replace(field, "some courses") for s in article], facts)
    with pytest.raises(ValueError, match="composition"):
        graduation([*article[:-1], article[-1].replace("1102", "102")], facts)


def test_candidate_requires_the_linked_policy_article_not_just_the_right_year(tmp_path):
    path = tmp_path / "grades.txt"
    text = full_text(
        [
            "Grading Policies",
            "A (Excellent) 4.00 B (Good) 3.00 C (Satisfactory) 2.00 D (Passing) 1.00 F (Failure) 0.00",
        ]
    )
    path.write_text(text)

    def check(url, candidate=True):
        path.with_suffix(".meta").write_text(
            json.dumps(
                {
                    "url": url,
                    "content_hash": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "format": "rendered text",
                    "retrieved_at": "2026-12-18T10:00:00Z",
                }
            )
        )
        return review(path, "grading", edition(), candidate=candidate)

    assert check(article_url("grading", YEAR)) == {"grade scale": 5}
    for other in (
        article_url("graduation", YEAR),
        article_url("grading", "2025-2026"),
        article_url("policies", YEAR),
    ):
        with pytest.raises(ValueError, match="URL"):
            check(other)
    with pytest.raises(ValueError, match="ledger"):
        check(article_url("grading", YEAR), False)


def test_area_b2_replay_requires_the_approved_change_and_an_exact_online_match():
    from scripts.publication_evidence import AREAS

    facts = edition("2018-2019")
    lines = ["General Education"]
    for key, area in AREAS.items():
        lines.append(f"Area {area}: Synthetic")
        if key == "writing":
            lines.extend(labels(["ENGL 1101", "ENGL 1102"]))
        elif key == "science":
            lines.extend(labels({c for pair in facts.science_pairs for c in pair}))
        else:
            lines.extend(labels([c for c in facts.core[key] if c != "CHNS 1002"]))
    assert general_education(lines, facts)["choice"] == len(facts.core["choice"]) - 1
    for other in ("HEBR 1002", "CHNS 1002"):
        with pytest.raises(ValueError, match="choice"):
            general_education([s.replace("CHIN 1002", other) for s in lines], facts)
    facts.sources = [s for s in facts.sources if not s.source_id.startswith("usg.actions.")]
    with pytest.raises(ValueError, match="approved Chinese"):
        general_education(lines, facts)
