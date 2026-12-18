"""Separate repeat credit requires a term-specific rule and genuinely different topics."""

import pytest
from pydantic import ValidationError

from packages.planner.audit import AuditRequest, audit
from packages.planner.directory import course_directory
from packages.planner.gpa import GpaRequest, compute_gpa
from packages.planner.records import REPEATS, Attempt


def row(code, topic, *, term="Fall 2026", hours=3, grade="A", evidence="Distinct syllabus"):
    return Attempt(
        id=term.replace(" ", ""),
        course=code,
        topic=topic,
        credits=hours,
        grade=grade,
        term=term,
        evidence=evidence,
        repeatable=True,
    )


@pytest.mark.parametrize(
    "variant", ["CAFE\u0301 MUSIC", "Café  music", "Café\u00a0music", "Café\tmusic"]
)
def test_typography_does_not_split_one_topic_into_two(variant):
    rows = [
        row("AMST 4490", "Café music", grade="C"),
        row("AMST 4490", variant, term="Spring 2027"),
    ]
    snap = compute_gpa(GpaRequest(attempts=rows)).posted
    assert snap.earned_hours == snap.institutional.hours == 3
    assert snap.cumulative.hours == 6
    assert snap.cumulative.display == "3.00"
    assert snap.institutional.display == "4.00"


@pytest.mark.parametrize("course", ["TPS 4490", "CYBR 4490"])
def test_variable_topics_earn_only_the_posted_hours(course):
    rows = [
        row(course, "A", hours=1),
        row(course, "B", term="Spring 2027", hours=2, grade="C"),
        row(course, "C", term="Summer 2027", hours=2, grade="B"),
    ]
    result = audit(AuditRequest(as_of="Summer 2027", attempts=rows))
    assert result.posted.validated and result.posted.applied == result.posted.earned == 5
    assert result.posted.resident == 5
    assert all(c.state == "met" for c in result.checks if c.id == "repeat_permission")
    snap = compute_gpa(GpaRequest(attempts=rows)).posted
    assert snap.institutional.display == snap.cumulative.display == "2.80"
    for kw in [{"hours": 4}, {"evidence": ""}]:
        with pytest.raises(ValidationError):
            row(course, "A", **kw)


@pytest.mark.parametrize(
    "course,term",
    [
        ("AADS 4040", "Fall 2017"),
        ("ASIA 3780", "Spring 2020"),
        ("DANC 3001", "Summer 2020"),
        ("LDT 4490", "Fall 2022"),
        ("BLCK 4040", "Fall 2026"),
        ("PHIL 4450", "Spring 2027"),
        ("RELS 4490", "Summer 2027"),
        ("TPS 3243", "Spring 2027"),
    ],
)
def test_published_topic_rules_are_local_to_the_attempt(course, term):
    attempt = row(course, "Research", term=term, hours=2 if course == "DANC 3001" else 3)
    assert attempt.repeat_credit


@pytest.mark.parametrize(
    "course,term",
    [
        ("AADS 4040", "Fall 2026"),
        ("DANC 3001", "Fall 2026"),
        ("LDT 4490", "Summer 2022"),
        ("BLCK 4040", "Fall 2017"),
        ("CS 4491", "Fall 2026"),
        ("CS 4492", "Fall 2026"),
        ("CSE 4983", "Fall 2026"),
        ("LATN 4500", "Fall 2026"),
        ("HIST 4498", "Fall 2026"),
        ("CYBR 4490", "Fall 2027"),
    ],
)
def test_missing_negative_or_more_restrictive_rules_cannot_grant_unlimited_repeats(course, term):
    with pytest.raises(ValidationError, match="repeatable credit"):
        row(course, "Topic", term=term)


def test_every_pdf_topic_grant_has_verified_amounts_and_a_locator():
    years = 0
    for year, courses in REPEATS.items():
        if not (directory := course_directory(year)):
            continue
        years += 1
        for code, policy in courses.items():
            entry = directory.entries[code]
            assert policy.hours == [n for n in entry.hours if n > 0]
            if 0 in entry.hours:
                assert code == "IS 3397" and entry.hours == [0, 3]
            assert policy.source_id == f"courses.{year}"
            assert policy.locator.startswith(code + " / ")
            assert int(policy.locator.split()[-1]) in {entry.page, entry.page + 1}
    assert years >= 9


@pytest.mark.parametrize("start", [2023, 2024, 2025, 2026])
def test_is_field_experiences_are_credited_once_each_and_zero_hours_only_show_attendance(start):
    code = "IS 3397"
    fall = f"Fall {start}"
    spring = f"Spring {start + 1}"
    summer = f"Summer {start + 1}"
    rule = REPEATS[f"{start}-{start + 1}"][code]
    assert "150 field hours" in rule.condition and rule.hours == [3]
    first = row(code, "Project 1", term=fall, grade="C", evidence="First approved 150 field hours")
    second = row(code, "Project 2", term=summer, evidence="Second approved 150 field hours")
    zero = Attempt(id="ungraded", course=code, term=spring, credits=0, grade="A")
    assert zero.shows_enrollment and not zero.earned
    for attempts in [[first, zero, second], [second, first, zero]]:
        view = audit(AuditRequest(attempts=attempts, as_of=summer))
        assert view.posted.validated and view.posted.earned == view.posted.resident == 6
        assert view.posted.applied == 5
        snap = compute_gpa(GpaRequest(attempts=attempts)).posted
        assert snap.institutional.display == "3.00" and snap.institutional.hours == 6
    second.topic = " PROJECT   1 "
    snap = compute_gpa(GpaRequest(attempts=[first, second])).posted
    assert snap.earned_hours == 3 and snap.institutional.display == "4.00"
    for amount in [0, 1, 2, 4]:
        with pytest.raises(ValidationError):
            row(code, "New project", term=fall, hours=amount)
    with pytest.raises(ValidationError):
        row(code, "New project", term=fall, evidence="")
    with pytest.raises(ValidationError):
        row(code, "New project", term="Fall 2022")
    with pytest.raises(ValidationError):
        GpaRequest(attempts=[first, second.model_copy(update={"repeatable": False})])
