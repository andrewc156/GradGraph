"""Check a dated institutional credit table independently of the program audit."""

from collections import Counter

import pytest

from fixtures.transcripts import passing_record
from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import Source
from packages.planner.enrollment import enrollment_check
from packages.planner.records import Approval, Attempt
from scripts.ecore_evidence import FILE, HEADER, YEAR, Entry, Review, listing, table, verify


def test_university_system_table_is_scoped_and_does_not_replace_the_degree_source():
    data = Review.model_validate_json(FILE.read_bytes())
    verify(data)
    assert data.source.effective_from == "2026-07-01"
    assert data.source.effective_until == "2027-06-30"
    assert {c for c, r in data.rows.items() if r.area == "elective"} == {
        "CSCI 1301K",
        "GEOL 1121K",
        "PERS 2004",
        "SPAN 2001",
        "SPAN 2002",
    }
    assert data.rows["CSCI 1301K"] == Entry(posting="CSCI 1301", credits=4, area="elective")
    assert data.rows["PERS 2004"] == Entry(posting="ELEC 2T00", credits=2, area="elective")
    with pytest.raises(ValueError):
        Source.model_validate(data.source.model_dump())
    with pytest.raises(ValueError):
        verify(data, {c: False for c in data.rows if c != "PERS 2004"})
    data.rows["MATH 1501"].credits = 3
    with pytest.raises(ValueError, match="MATH 1501"):
        verify(data)


HEADER_ROW = HEADER + "\nEquivalent Course\nInstitution's Prerequisites\n"
ROW = "CHEM 1211K\tCourse\t4\tCHEM 1211K\tCourse\t4\tTechnology, Mathematics and Sciences\tPrior\n"


def test_lecture_and_lab_are_one_entry_and_stars_can_wrap():
    assert table(HEADER_ROW + ROW) == {
        "CHEM 1211K": Entry(posting="CHEM 1211K", credits=4, area="T")
    }
    pages = [
        "eCore Courses\nANTH 1102 CHEM\n1211K CSCI",
        "1301K *\n*Note: This course is granted elective credit at KSU",
    ]
    assert listing(pages) == {"ANTH 1102": False, "CHEM 1211K": False, "CSCI 1301K": True}
    with pytest.raises(ValueError):
        listing(pages[:1])


@pytest.mark.parametrize(
    "text",
    [
        HEADER_ROW.replace("Kennesaw", "Elsewhere") + ROW,
        HEADER_ROW.replace("2027", "2028") + ROW,
        HEADER_ROW + ROW + ROW,
        HEADER_ROW + ROW.replace("Course\t4", "Course\t3", 1),
        HEADER_ROW + ROW.replace("and Sciences", "and Arts"),
        HEADER_ROW + ROW.replace("Prior", ""),
    ],
)
def test_detect_changed_agreements_and_partial_rows(text):
    with pytest.raises(ValueError):
        table(text)


def posted(code, hours, term="Fall 2026"):
    return Attempt(id=code.replace(" ", ""), course=code, credits=hours, term=term, grade="B")


@pytest.mark.parametrize("course", ["CSCI 1301K", "GEOL 1121K", "SPAN 2001", "SPAN 2002"])
def test_elective_only_placement_does_not_grant_core_or_programming(course):
    item = posted(course, 4 if course.endswith("K") else 3)
    record = AuditRequest(attempts=[item])
    view = audit(record).posted
    assert view.validated and view.applied == item.credits
    assert {p.rule.group for p in view.progress if p.evidence} == {"free"}
    if course.startswith("CSCI"):
        check = enrollment_check("CSE 1322", "Spring 2027", [item, posted("MATH 1113", 3)], [])
        assert not check.qualified and "CSCI 1301K" not in check.used


@pytest.mark.parametrize(
    ("code", "hours", "rule"),
    [
        ("MATH 1501", 4, "core.applied"),
        ("MATH 1401", 3, "core.math"),
        ("MATH 1101", 3, "core.math"),
        ("ECON 1101", 3, "core.social"),
        ("ARTS 1100", 3, "core.arts"),
        ("ENGL 2131", 3, "core.humanities"),
        ("CHEM 1211K", 4, "core.science"),
        ("PHYS 2212K", 4, "core.science"),
    ],
)
def test_broad_area_is_an_advising_question(code, hours, rule):
    result = audit(AuditRequest(attempts=[posted(code, hours)]))
    step = next(p for p in result.posted.progress if p.rule.id == rule)
    assert step.state == "review" and not step.evidence
    assert any("eCore" in issue for issue in step.issues)
    assert any(source.source_id == "ecore.courses.2026-2027" for source in result.sources)


def test_combined_awards_need_documented_pair_and_cannot_clear_registration():
    record = passing_record(YEAR)
    record.attempts = [a for a in record.attempts if not a.course.startswith("BIOL 110")]
    for code, term in [("CHEM 1211", "Fall 2026"), ("CHEM 1212", "Spring 2027")]:
        record.attempts.append(posted(code + "K", 4, term))
        record.approvals.append(
            Approval(
                kind="degree",
                courses=[code + "K"],
                substitutes_for=[code, code + "L"],
                rule="core.science",
                catalog_year=YEAR,
                status="pending",
                evidence="Synthetic",
            )
        )
    unconfirmed = audit(record).posted
    assert unconfirmed.earned == 120 and unconfirmed.applied == 112
    for decision in record.approvals:
        decision.status = "documented"
    solved = audit(record).posted
    assert solved.complete and solved.validated and solved.applied == 120
    amounts = Counter()
    for rule in solved.progress:
        for row in rule.evidence:
            if row.substitution:
                amounts[row.attempt_id] += row.hours
    assert amounts == {"CHEM1211K": 4, "CHEM1212K": 4}
    proof = enrollment_check("CHEM 1212", "Fall 2030", record.attempts, record.approvals)
    assert not proof.qualified and any("CHEM 1211" in message for message in proof.unmet)
    record.approvals[0].status = "pending"
    assert check_audit(record, solved.model_dump(mode="json"))


def test_similar_calculus_postings_require_confirmation():
    view = audit(AuditRequest(attempts=[posted("MATH 1501", 4), posted("MATH 1190", 4)])).posted
    assert view.earned == 8
    assert any(
        "duplicate credit" in q and "MATH 1501" in q and "MATH 1190" in q for q in view.review
    )


def test_separate_quiz_guidance_is_visible_and_scoped():
    literature = enrollment_check("ENGL 2111", "Spring 2027", [posted("ENGL 1102", 3)], [])
    assert literature.qualified
    assert any("introduction quiz" in note for note in literature.notes)
    assert any(s.url.endswith("/ecore/getting-started/index.php") for s in literature.supplemental)
    campus = enrollment_check("ENGL 1101", "Spring 2027", [], [])
    assert not any("quiz" in note for note in campus.notes)
