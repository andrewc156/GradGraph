import pytest
from pydantic import ValidationError

from packages.planner.records import Approval, Attempt, Record, academic_year, term_at, term_number


def test_record():
    a = Attempt(id="a", course="cse1321l", term="spring2027", credits=1, grade="A")
    assert (a.course, a.earned, a.resident, a.term) == ("CSE 1321L", True, True, "Spring 2027")
    assert not a.model_copy(update={"origin": "transfer"}).earned
    with pytest.raises(ValidationError):
        Record(attempts=[a, a])
    with pytest.raises(ValidationError):
        Attempt(id="bad", course="CS 3305", term="Summer 2026", credits=3)


def test_terms_and_scope():
    late = term_number("Fall 2026")
    assert [term_at(i) for i in range(late, late + 3)] == [
        "Fall 2026",
        "Spring 2027",
        "Summer 2027",
    ]
    assert all(academic_year(term_at(i)) == 2026 for i in range(late, late + 3))
    option = Approval(
        kind="degree",
        courses=["CS 3642"],
        substitutes_for=["AI 3642"],
        status="documented",
        evidence="Approval on file",
        until="Summer 2027",
    )
    assert option.active("Spring 2027") and not option.active("Fall 2027")
