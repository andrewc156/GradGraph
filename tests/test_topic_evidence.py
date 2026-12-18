import pytest

from packages.planner.directory import CreditDirectory, CreditEntry, load_directory
from scripts.topic_evidence import CONTENT, TOPIC, recover, repeat_rule, topic_rule

GRANT = "Course may be repeated with a change in content."


@pytest.mark.parametrize(
    "body",
    [
        "The course cannot be repeated for credit.",
        "This course may be repeated once for credit with permission of the department chair with different content.",
        "This course may be repeated for credit.",
        "May be repeated for credit when topics vary and the instructor approves.",
        "Unapproved. Course may be repeated with a change in content",
        GRANT + " The course may not be repeated for credit.",
        GRANT + " At most two topics count.",
        GRANT + " A maximum of 6 hours may apply.",
        GRANT + " Only twice.",
        GRANT + " Department approval is required.",
        GRANT + " Limit of six hours.",
        GRANT + " Can be repeated for credit if not duplicate topic.",
    ],
)
def test_restricted_conflicting_or_incomplete_grant_needs_review(body):
    assert topic_rule(body) is None


def test_duplicated_note_is_one_grant():
    assert topic_rule(f"Notes: {GRANT} Notes: {GRANT}")[0] == CONTENT


def book():
    source = load_directory("2026-2027").manifest.source
    entries = {
        "AB 1234": CreditEntry(title="A", hours=[3], page=1),
        "CD 2345": CreditEntry(title="B", hours=[1, 2, 3], page=1),
    }
    manifest = load_directory("2026-2027").manifest.model_copy(
        update={
            "first": 1,
            "last": 2,
            "source": source,
            "count": 2,
            "unresolved": {},
            "directed_study": [],
            "business_only": {},
            "non_stem": {},
            "topic_hours": {},
        }
    )
    return CreditDirectory(manifest=manifest, entries=entries)


HEADER = "Kennesaw State University\n2026-2027 Undergraduate Catalog\n"


def test_grants_stop_at_unlisted_heading_and_link_to_the_actual_repeat_note():
    text = (
        HEADER + "AB 1234: A\n3 Credit Hours\nOther content.\n"
        "ZZ 3399: Unlisted course\n3 Credit Hours\nNotes: " + GRANT + "\n"
        "CD 2345: B\n1-3 Credit Hours\nCourse description.\f2\n"
        "Can be repeated for credit\nif not duplicate topic.\n"
    )
    rules = recover(text, book())
    assert set(rules) == {"CD 2345"}
    assert rules["CD 2345"].hours == [1, 2, 3]
    assert rules["CD 2345"].condition == TOPIC
    assert rules["CD 2345"].locator.endswith("PDF p. 2")


def test_wrong_page_or_ambiguous_heading_cannot_support_the_grant():
    row = "AB 1234: A\n3 Credit Hours\nNotes: " + GRANT + "\n"
    assert not recover(HEADER + row + row, book())
    assert not recover(HEADER + "\f" + row, book())


EXPERIENCE = (
    "Notes: This course is repeatable for credit. If the student chooses to complete this "
    "course for three credit hours, their experience must include 150 field hours."
)


def test_field_credit_requires_the_full_rule_and_an_exact_credit_choice():
    code = "IS 3397"
    grant = repeat_rule(code, [0, 3], EXPERIENCE)
    assert "150 field hours" in grant[0] and EXPERIENCE[grant[1] :].startswith("repeatable")
    assert repeat_rule(code, [0, 3], EXPERIENCE.replace("their ", "their\n")) == grant
    for hours in [[0], [3], [0, 1, 2, 3], [0, 4]]:
        assert not repeat_rule(code, hours, EXPERIENCE)
    assert not repeat_rule("ISA 3397", [0, 3], EXPERIENCE)
    for body in [
        EXPERIENCE.replace("150", "100"),
        EXPERIENCE.replace("three", "two"),
        EXPERIENCE + " No more than two awards.",
        "A maximum of six credits may apply. " + EXPERIENCE,
        "Do not repeat. " + EXPERIENCE,
        GRANT,
    ]:
        assert not repeat_rule(code, [0, 3], body)
