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
