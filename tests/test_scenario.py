import pytest
from pydantic import ValidationError

from packages.planner.scenario import PlanRequest, credit_limit


def test_skipping_summer_advances_calendar_and_overload_is_scoped():
    req = PlanRequest.model_validate(
        {
            "record": {
                "approvals": [
                    {
                        "kind": "overload",
                        "credits": 21,
                        "start": "Spring 2027",
                        "until": "Spring 2027",
                        "status": "documented",
                        "evidence": "Test",
                    }
                ]
            },
            "settings": {"terms": 4, "cap": 21, "summer": False},
        }
    )
    assert req.settings.calendar == ["Spring 2027", "Summer 2027", "Fall 2027", "Spring 2028"]
    assert [credit_limit(req, t) for t in req.settings.calendar] == [21, 0, 18, 18]


@pytest.mark.parametrize(
    "settings",
    [
        {"terms": 0},
        {"start": "Spring 2025", "terms": 2, "deadline": "Spring 2026"},
        {"objective": "trips"},
        {"section_locks": {"CS 3600": "1234"}},
        {"time_limit": 1e100},
        {"start": "Fall 2099", "terms": 2},
    ],
)
def test_invalid_settings(settings):
    with pytest.raises(ValidationError):
        PlanRequest.model_validate({"record": {}, "settings": settings})


@pytest.mark.parametrize("status", ["warning", "probation"])
def test_standing_restrictions_override_overloads_and_respect_lower_caps(status):
    req = PlanRequest.model_validate(
        {
            "record": {
                "approvals": [
                    {
                        "kind": "overload",
                        "credits": 21,
                        "start": "Spring 2027",
                        "until": "Spring 2027",
                        "status": "documented",
                        "evidence": "Synthetic",
                    }
                ]
            },
            "settings": {
                "terms": 4,
                "cap": 24,
                "caps": {"Fall 2027": 10},
                "standing": {"Spring 2027": status, "Summer 2027": status, "Fall 2027": status},
            },
        }
    )
    assert [credit_limit(req, t) for t in req.settings.calendar] == [13, 9, 10, 18]


def test_low_posted_institutional_gpa_constrains_initial_term_without_declaring_dismissal():
    req = PlanRequest(
        record={
            "attempts": [
                {"id": "1", "course": "CS 3305", "term": "Fall 2026", "credits": 3, "grade": "D"}
            ]
        },
        settings={"terms": 2},
    )
    assert credit_limit(req, "Spring 2027") == 13
    req.settings.standing = {"Spring 2027": "good"}
    assert credit_limit(req, "Spring 2027") == 18
    req.settings.standing = {}
    req.record.attempts[0].grade = "C"
    assert credit_limit(req, "Spring 2027") == 18


def test_dismissal_blocks_later_terms_until_an_explicit_return_scenario():
    req = PlanRequest(
        record={},
        settings={"terms": 4, "standing": {"Spring 2027": "dismissed", "Fall 2027": "probation"}},
    )
    assert [credit_limit(req, t) for t in req.settings.calendar] == [0, 0, 13, 18]
    with pytest.raises(ValidationError):
        PlanRequest(record={}, settings={"standing": {"Spring 2026": "warning"}})
