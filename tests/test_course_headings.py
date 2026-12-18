"""An unclear credit line can still establish what the course was."""

import pytest

from packages.planner.audit import AuditRequest, audit
from packages.planner.audit_check import check_audit
from packages.planner.catalog import CURRENT, catalog
from packages.planner.directory import course_directory, directed_study, published_hours
from packages.planner.records import Attempt
from scripts.course_directory import extract, publication


def row(code, year, amount, confirmed=True):
    return Attempt(
        id="study",
        course=code,
        term=f"Fall {year}",
        credits=amount,
        grade="A",
        credit_confirmed=confirmed,
        evidence="Synthetic credit evaluation" if confirmed else "",
    )


@pytest.mark.parametrize(("year", "page"), [(2017, 845), (2018, 907), (2019, 1293), (2020, 1345)])
def test_class_hours_do_not_establish_credit_but_still_identify_directed_study(year, page):
    item = row("SM 4400", year, 6, False)
    assert directed_study(item)
    assert published_hours(item) is None
    record = AuditRequest(attempts=[item])
    result = audit(record)
    assert result.posted.applied == 0
    source = result.credit_sources["study"]
    assert source.title == "Directed Study" and source.hours == []
    assert source.url.endswith(f"#page={page}") and source.edition == f"{year}-{year + 1}"
    item.credit_confirmed = True
    item.evidence = "Synthetic credit evaluation"
    accepted = audit(record).posted
    assert accepted.earned == 6 and accepted.applied == 3
    assert accepted.unused[0].hours == 3 and accepted.validated
    assert any("2.13" in q for q in accepted.review)
    assert check_audit(record, accepted.model_dump(mode="json")) == []


@pytest.mark.parametrize(
    ("year", "page"),
    [(2019, 902), (2020, 928), (2021, 755), (2022, 774), (2023, 860), (2024, 1014), (2026, 988)],
)
def test_internship_audit_hours_only_prove_a_noncredit_enrollment(year, page):
    index = course_directory(f"{year}-{year + 1}")
    item = index.entries["ENGR 3398"]
    assert item.title == "Experiential Engineering Internship" and item.page == page
    assert item.hours == [0]
    assert "ENGR 3398" not in index.manifest.unresolved


def test_an_adjacent_note_or_zero_billing_alone_cannot_supply_credit_evidence():
    header = "Kennesaw State University\n2026-2027 Undergraduate Catalog\n"
    title = "ENGR 3398: Experiential Engineering Internship\n"
    hours = "variable 3-12 audit hours, but 0 billing hours Credit\nHours\n"
    other = "CS 3305: Data Structures\n3 Credit Hours\n"
    note = "This is a noncredit/no-cost audit course."
    for text in (title + hours + other + note, title + note + "\n" + other, title + hours + other):
        entries, unknown = extract(header + text, publication(catalog(CURRENT)), 1, 1)
        assert "ENGR 3398" not in entries and "ENGR 3398" in unknown
    entries, unknown = extract(
        header + title + hours + note + "\n" + other, publication(catalog(CURRENT)), 1, 1
    )
    assert entries["ENGR 3398"].hours == [0] and "ENGR 3398" not in unknown


@pytest.mark.parametrize(
    ("code", "year", "expected"),
    [
        ("CS 3223", 2017, "Computer Architecture"),
        ("ENED 4000", 2023, "Service Learning in English Education"),
        ("FILM 2290", 2026, "Special Topics"),
        ("SM 3398", 2019, "Internship"),
    ],
)
def test_ambiguous_hours_keep_original_title_and_link_only(code, year, expected):
    result = audit(AuditRequest(attempts=[row(code, year, 3, False)]))
    entry = result.credit_sources["study"]
    assert entry.hours == [] and entry.title == expected and "#page=" in entry.url
    assert result.posted.applied == 0
