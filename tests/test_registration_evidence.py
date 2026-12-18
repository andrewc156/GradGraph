"""Compare the local course book to independent logic reconstructed from the PDF."""

import hashlib
import json

import pytest

from packages.planner.enrollment import Predicate, rulebook
from scripts.course_evidence import read_pdf
from scripts.registration_evidence import compare, modeled, printed


@pytest.mark.parametrize(
    "code,line",
    [
        (
            "CS 3305",
            'Prerequisite: (MATH 2345 or CSE 2300) and ((CSE 1322 and CSE 1322L), or MTRE 2710 with a "B" or higher, or CPE 3000 with a "B" or higher)',
        ),
        ("CS 4504", "Prerequisite: CS 3305 and CS 3503 Concurrent: CS 3502"),
        ("CS 3622", 'Prerequisite: A grade of "B" or better in both CSE 1322 and CSE 1322L.'),
        ("MATH 2202", "Prerequisite: MATH 1190 or (MATH 1179 and MATH 1189)"),
        ("CSE 3801", "Prerequisite: (CSE 1322 and CSE 1322L) or IT 3123 (may take concurrently)"),
        ("PHYS 1111L", "Corequisite: PHYS 1111"),
        ("ECON 2105", "Prerequisite: MATH 1001 or higher"),
        ("IS 2200", "Prerequisite: ENGL 1101 and (MATH 1001 or higher)"),
        (
            "IS 3100",
            'Prerequisite: (Earned grade of "B" or higher in ACCT 2101, ACCT 2102, ECON 2105, ECON 2106 and IS 2200) or (Admission to a Coles BBA program or a Coles Partner Student)',
        ),
        (
            "IS 3397",
            "Prerequisite: IS 3100 and approval of the Career and Internship Advisor (KSU Career Planning and Development).",
        ),
        ("HIST 2111", ""),
        ("SWE 3623", "Prerequisite: (SWE 3313 and (CSE 2300 or MATH 2345)) or CPE 3000"),
        ("SWE 4723", "Prerequisite: SWE 3313 or instructor permission."),
        ("IT 3703", "Prerequisite: IT 3123 Concurrent: CSE 3153 or CS 3410"),
        (
            "IT 3203",
            (
                "Prerequisite: (IT 1114 and IT 1114L with 'C' or better) OR (IT 1113 with 'C' or better) "
                "OR (CSE 1321 and CSE 1321L with 'C' or better)"
            ),
        ),
        (
            "IT 3883",
            (
                "Prerequisite: ((IT 1114 and IT 1114L, minimum grade of 'C') or "
                "(CSE 1321 and CSE 1321L, minimum grade of 'C')) "
                "and (CSE 3153 or CS 3410, minimum grade of 'C')"
            ),
        ),
        ("IT 4523", "Prerequisite: IT 3503 or concurrent"),
        ("CGDD 2026", "Concurrent: CSE 1322 and CGDD 2012"),
        ("HIST 3304", "Prerequisite: Must have earned at least 30 credit hours."),
        ("HIST 4503", "Prerequisite: Must have earned 45 credit hours."),
        ("IT 4493", "Prerequisite: 60 Credit Hour Completion (junior standing)"),
    ],
)
def test_reviewed_enrollment_expression_has_the_same_sufficient_routes(code, line):
    assert printed(code, line) == modeled(rulebook().courses[code].rule)


@pytest.mark.parametrize(
    "wrong",
    [
        "Prerequisite: (MATH 1190 or MATH 1179) and MATH 1189",
        "Concurrent: MATH 1190 or (MATH 1179 and MATH 1189)",
        "Prerequisite: MATH 1190 or MATH 1179 or MATH 1189",
        'Prerequisite: MATH 1190 with a "B" or higher or (MATH 1179 and MATH 1189)',
    ],
)
def test_a_flat_code_list_cannot_hide_grouping_timing_or_grade_errors(wrong):
    assert printed("MATH 2202", wrong) != modeled(rulebook().courses["MATH 2202"].rule)


@pytest.mark.parametrize(
    "unexpected",
    [
        "Prerequisite: MATH 1190 unless waived",
        "MATH 1190",
        "Prerequisite: MATH 1190 or",
        "Prerequisite: (MATH 1190",
        "Prerequisite: MATH 1190 and MATH 1189)",
        "Concurrent: (CS 3305 or CS 3502) CS 3503",
        "Prerequisite: MATH 1190 or equivalent after 2027",
        "Prerequisite: " + "(" * 100 + "MATH 1190" + ")" * 100,
        "Prerequisite: " + " and ".join(f"(CS {i} or IT {i})" for i in range(3000, 3011)),
    ],
)
def test_unrecognized_phrasing_requires_review(unexpected):
    with pytest.raises(ValueError):
        printed("MATH 2202", unexpected)


def test_sufficient_routes_distribute_and_over_or_and_ignore_order():
    a, b, c = [
        Predicate(operator="prior", course=code) for code in ["CS 3001", "CS 3002", "CS 3003"]
    ]
    tree = Predicate(
        operator="any_of",
        children=[
            Predicate(operator="all_of", children=[c, a]),
            Predicate(operator="all_of", children=[b, a]),
        ],
    )
    assert modeled(tree) == printed("CS 4000", "Prerequisite: CS 3001 and (CS 3002 or CS 3003)")


EXCERPT = (
    "Kennesaw State University\n2026-2027 Undergraduate Catalog\n\f"
    "31\nIT 4833: Wireless Security\n3 Credit Hours\n"
    "Prerequisite: IT 4323 or ECET 3400 or CS\n4622\nDescription\n"
    "Synthetic text mentions CS 4850. It is not a prerequisite.\n"
    "CS 4400: Directed Studies\n1-3 Credit Hours\n"
    "Prerequisite: Approval of the instructor, major area committee, and department chair.\n"
    "Description\nAnother synthetic example.\n"
)


@pytest.mark.parametrize(
    "fault,expected",
    [
        (None, None),
        ("timing", "routes differ"),
        ("title", "title or hours"),
        ("credits", "title or hours"),
        ("range", "title or hours"),
        ("boundary", "missing description"),
        ("missing", "Missing course"),
        ("page", "PDF page"),
        ("grade", "routes differ"),
        ("unknown", "manual review"),
    ],
)
def test_pdf_page_wrapping_and_replay(fault, expected):
    original = rulebook()
    book = original.model_copy(deep=True)
    book.courses = {key: book.courses[key] for key in ("CS 4400", "IT 4833")}
    source = book.sources["catalog26"]
    book.courses["CS 4400"].locator = "CS 4400 / PDF p. 2"
    text = EXCERPT
    if fault == "timing":
        text = text.replace("Prerequisite: IT", "Concurrent: IT")
    if fault == "title":
        text = text.replace("Wireless Security", "Something else")
    if fault == "credits":
        text = text.replace("3 Credit Hours", "4 Credit Hours", 1)
    if fault == "range":
        text = text.replace("1-3 Credit Hours", "2-3 Credit Hours")
    if fault == "boundary":
        text = text.replace("Description", "", 1)
    if fault == "missing":
        text = text.replace("CS 4400:", "CS 4401:")
    if fault == "page":
        text = text.replace("\f", "\f\f")
    if fault == "grade":
        book.courses["IT 4833"].rule.children[0].minimum_grade = "B"
    if fault == "unknown":
        text = text.replace("CS\n4622", "CS\n4622 except in spring")
    if expected:
        with pytest.raises(ValueError, match=expected):
            compare(text, source, book)
    else:
        assert compare(text, source, book) == (2, 4)


@pytest.mark.parametrize("kind", ["stamp", "uri", "hash", "edited"])
def test_original_pdf_must_match_reviewed_evidence(tmp_path, kind):
    path = tmp_path / "snapshot.pdf"
    path.write_bytes(b"Test the evidence before PDF extraction.")
    text = hashlib.sha256(path.read_bytes()).hexdigest()
    expected = rulebook().sources["catalog26"].model_copy(update={"content_hash": text})
    meta = expected.model_dump()
    if kind == "stamp":
        meta["retrieved_at"] = "2030-01-01T00:00:00+00:00"
    if kind == "uri":
        meta["url"] = "https://soar.kennesaw.edu/bitstreams/other/download"
    if kind == "hash":
        expected.content_hash = "0" * 64
    if kind == "edited":
        path.write_bytes(b"Edited")
    path.with_suffix(".meta").write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="Expected the reviewed|Digest mismatch"):
        read_pdf(path, expected.edition, expected)
