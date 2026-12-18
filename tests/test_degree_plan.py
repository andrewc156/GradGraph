"""Public scenario tests use individual posted credits and independently replay the result."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from apps.api.main import app
from fixtures.transcripts import passing_record
from packages.planner.__main__ import run
from packages.planner.plan_check import check_plan
from packages.planner.records import Approval, Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.solve import solve_plan


def demo(**settings):
    payload = json.loads(Path("fixtures/degree.json").read_text())
    payload["settings"].update(settings)
    return PlanRequest.model_validate(payload)


def near(*missing, **settings):
    record = passing_record("2026-2027")
    record.attempts = [a for a in record.attempts if a.course not in missing]
    return PlanRequest(record=record, settings={"start": "Fall 2030", "terms": 3, **settings})


def proof(req):
    result = solve_plan(req, repairs=False)
    assert result.validated, (result.status, result.diagnostic, result.conflicts)
    assert result.audit.validated and result.audit.applied == 120
    assert not check_plan(req, result.model_dump(mode="json"))
    return result


def terms(result):
    return {item.attempt.course: item.attempt.term for item in result.assignments}


def test_full_profile_around_work_and_timed_sections():
    req = demo()
    assert sum(x.credits for x in req.record.attempts) == 93
    result = proof(req)
    assert result.status == "optimal"
    assert result.label == "Earliest under these assumptions"
    assert result.finish == "Fall 2027"
    assert result.complete_weeks == ["Spring 2027"]
    assert result.loads == dict(zip(req.settings.calendar, [3, 12, 12, 0], strict=True))
    assert result.assignments[0].crn == "SYN-01"
    assert result.assignments[0].offering.state == "scheduled"
    assert all(x.crn is None for x in result.assignments[1:])
    assert terms(result)["CS 3502"] == "Summer 2027"
    assert terms(result)["CS 4850"] == "Fall 2027"
    assert all(stage.proven for stage in result.objectives)
    assert all(item.reason for item in result.assignments)
    assert all(row.status == "completed" for row in req.record.attempts)


def test_real_deadline_infeasible_and_repairs_are_proven():
    req = demo(hard_start=True, deadline="Fall 2027")
    before = req.model_dump()
    failure = solve_plan(req)
    assert failure.status == "infeasible"
    assert not failure.validated and not failure.assignments
    assert "Hard start-time limit" in failure.conflicts
    assert {repair.finish for repair in failure.repairs} == {"Spring 2028", "Fall 2027"}
    for repair in failure.repairs:
        assert proof(demo(**(before["settings"] | repair.settings))).finish == repair.finish
    assert req.model_dump() == before


def test_changing_only_work_changes_section_and_finish():
    hard = demo(hard_start=True)
    result = proof(hard)
    assert terms(result)["CS 3305"] == "Summer 2027"
    assert terms(result)["CS 3502"] == "Fall 2027"
    assert terms(result)["CS 4850"] == "Spring 2028"
    assert not result.complete_weeks
    no_job = proof(demo(hard_start=True, fixed=[]))
    assert no_job.assignments[0].crn == "SYN-02" and no_job.finish == "Fall 2027"


def test_disallowed_sections_and_explicit_waitlist_are_distinct():
    req = demo(strict_terms=[], pins={"CS 3305": "Spring 2027"})
    req.snapshot.sections[0].status = "waitlisted"
    assert solve_plan(req, repairs=False).status == "infeasible"
    req.settings.waitlist = True
    result = proof(req)
    assert result.assignments[0].crn == "SYN-01"
    assert result.complete_weeks == []
    assert "waitlisted" in " ".join(result.assignments[0].warnings)


def test_lock_checks_section_identity_and_work():
    pinned = {"CS 3305": "Spring 2027"}
    with pytest.raises(ValidationError, match="No matching section"):
        demo(pins=pinned, section_locks={"CS 3305": "X"})
    req = demo(pins=pinned, section_locks={"CS 3305": "SYN-02"})
    result = solve_plan(req, repairs=False)
    assert result.status == "infeasible" and "Section lock for CS 3305" in result.conflicts


def test_strict_evidence_missing_is_inconclusive():
    req = near("CS 4850", terms=1, strict_terms=["Fall 2030"])
    result = solve_plan(req, repairs=False)
    assert result.status == "incomplete" and not result.validated
    assert any("schedule" in item for item in result.limits)
    req.settings.strict_terms = []
    plan = proof(req)
    assert plan.assignments[0].offering.state == "unknown" and not plan.complete_weeks


def test_elective_identity_and_course_credit_are_separate():
    result = proof(near("CS 4504", "CS 3502", terms=1))
    assert set(terms(result)) == {"CS 3502", "CS 4504"}
    assert terms(result)["CS 4504"] == terms(result)["CS 3502"]
    strict = near("CS 4850", "CS 3502", terms=1)
    assert solve_plan(strict, repairs=False).status == "infeasible"


def test_zero_is_a_proven_finish_with_no_placements():
    result = proof(near())
    assert result.status == "optimal" and result.finish is None and result.finish_index is None
    assert not result.assignments and not sum(result.loads.values())


def test_repeat_when_course_grade_exceeds_the_degree_minimum():
    req = near("CS 3622")
    next(a for a in req.record.attempts if a.course == "CSE 1322L").grade = "C"
    result = proof(req)
    assert terms(result) == {"CSE 1322L": "Fall 2030", "CS 3622": "Spring 2031"}
    assert sum(result.loads.values()) == 4
    assert result.audit.earned == 120
    assert "CSE 1322L" in result.assignments[-1].enrollment.used


def test_withdrawal_counts_before_third_enrollment_and_permission_has_an_end():
    req = near("CS 4850")
    req.record.attempts.extend(
        [
            Attempt(id=f"x{i}", course="CS 4850", credits=3, term=term, grade=g)
            for i, (term, g) in enumerate([("Fall 2029", "W"), ("Spring 2030", "F")])
        ]
    )
    assert solve_plan(req, repairs=False).status == "infeasible"
    req.record.approvals.append(
        Approval(
            kind="repeat",
            courses=["CS 4850"],
            status="documented",
            evidence="Synthetic approval",
            start="Spring 2031",
            until="Spring 2031",
        )
    )
    assert proof(req).finish == "Spring 2031"


def test_dated_approval_applies_at_finish_and_never_invents_credit():
    req = near("CS 4850", terms=3, excluded=["CS 4850"])
    req.record.attempts.append(
        Attempt(
            id="external",
            course="CS 3999",
            term="Fall 2029",
            credits=3,
            grade="B",
            credit_confirmed=True,
            evidence="Synthetic transcript confirmation",
        )
    )
    ex = Approval(
        kind="degree",
        courses=["CS 3999"],
        substitutes_for=["CS 4850"],
        status="documented",
        evidence="Synthetic ruling",
        until=req.record.as_of,
    )
    req.record.approvals.append(ex)
    assert not proof(req).assignments
    req.settings.requested = ["POLS 2401"]
    assert solve_plan(req, repairs=False).status == "infeasible"
    ex.until = "Spring 2031"
    ex.start = "Spring 2031"
    assert proof(req).finish == "Spring 2031"


def test_unknown_request_needs_evidence():
    result = solve_plan(near("CS 4850", requested=["ZZ 4000"]), repairs=False)
    assert result.status == "incomplete"
    assert "ZZ 4000" in " ".join(result.limits)


@pytest.mark.parametrize("setting", [{"minimum": 6}, {"requested": ["HIST 2112"]}])
def test_explicit_reason_for_extra_work(setting):
    result = proof(near("CS 4850", **setting))
    assert sum(result.loads.values()) == 6
    assert all(a.reason for a in result.assignments)


def test_first_year_joint_allocation_covers_prerequisites_and_calendar():
    req = PlanRequest(record={}, settings={"time_limit": 12})
    result = proof(req)
    assert result.finish_index >= 7
    assert sum(result.loads.values()) >= 120
    assert terms(result)["CSE 1321"] == terms(result)["CSE 1321L"]
    assert terms(result)["CSE 1322"] == terms(result)["CSE 1322L"]
    assert all(
        load <= (13 if term.startswith("Summer") else 18) for term, load in result.loads.items()
    )
    assert len({p.attempt.key for p in result.assignments}) == len(result.assignments)


def test_no_incumbent_is_not_infeasible():
    result = solve_plan(PlanRequest(record={}, settings={"time_limit": 0.001}))
    assert result.status == "timeout" and not result.assignments and not result.validated


def test_all_objectives_are_recomputed_after_serialization():
    req = demo(objective="balanced", deadline="Spring 2028")
    result = proof(req)
    assert result.objectives[0].metric == "peak" and max(result.loads.values()) == 9
    assert result.finish == "Spring 2028"
    fewer = proof(demo(objective="trips", deadline="Spring 2028"))
    assert [(o.metric, o.value) for o in fewer.objectives[:2]] == [
        ("untimed_hours", 24),
        ("campus_days", 4),
    ]
    assert terms(fewer)["CS 3305"] == "Spring 2027"
    assert fewer.label == "Fewest known campus days within the deadline"


def test_api_and_cli_share_the_projection_and_import_contract():
    client = TestClient(app)
    request = demo().model_dump(mode="json")
    response = client.post("/plans", json=request)
    assert response.status_code == 200
    result = response.json()
    cli = run("plans", request)
    assert result.pop("solve_seconds") > 0 and cli.pop("solve_seconds") > 0
    assert cli == result
    assert client.get("/registration").json()["version"] == result["version"]["registration"]
    sections = {"format": "json", "content": Path("fixtures/sections.json").read_text()}
    assert client.post("/sections/import", json=sections).json() == run("sections", sections)
    request["settings"]["start"] = "Fall 2024"
    assert client.post("/plans", json=request).status_code == 422


def test_independent_replay_refuses_silent_changes():
    req = demo()
    result = proof(req)
    for keys, value in [
        (["assignments", 0, "attempt", "grade"], "A"),
        (["assignments", 0, "attempt", "status"], "completed"),
        (["assignments", 0, "attempt", "term"], "Spring 2028"),
        (["assignments", 0, "requirements"], []),
        (["assignments", 0, "enrollment", "used"], []),
        (["assignments", 0, "offering", "state"], "unknown"),
        (["weeks", 0, "sections", 0, "meetings", 0, "days"], [1, 3]),
        (["weeks", 0, "fixed"], []),
        (["audit", "applied"], 121),
        (["audit", "progress", 0, "evidence", 0, "hours"], 9),
        (["objectives", 0, "value"], 0),
        (["checks"], []),
        (["version", "forecast"], "stale"),
        (["complete_weeks"], req.settings.calendar),
    ]:
        witness = result.model_dump(mode="json")
        target = witness
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
        assert check_plan(req, witness), keys


def test_fail_closed_diagnostic_has_no_user_input(monkeypatch):
    req = near("CS 4850")
    req.record.attempts[0].evidence = "PRIVATE_TEST_MARKER"
    monkeypatch.setattr("packages.planner.solve.check_plan", lambda *_: ["PRIVATE_TEST_MARKER"])
    result = solve_plan(req)
    assert result.status == "error" and result.diagnostic
    assert "PRIVATE_TEST_MARKER" not in result.model_dump_json()
    assert not result.assignments and not result.weeks and not result.audit


def test_maximum_import_still_allows_new_attempts_and_independent_replay():
    request = near("CS 4850", terms=1)
    rows = request.record.attempts
    rows.extend(
        Attempt(
            id=f"withdrawal{i}", course=f"ZZ {1000 + i}", credits=3, term="Fall 2029", grade="W"
        )
        for i in range(300 - len(rows))
    )
    request = PlanRequest.model_validate(request.model_dump())
    with pytest.raises(ValidationError):
        PlanRequest.model_validate(
            {"record": {"attempts": [*rows, rows[-1].model_copy(update={"id": "tooMany"})]}}
        )
    plan = proof(request)
    assert [item.attempt.course for item in plan.assignments] == ["CS 4850"]
    assert plan.audit.earned == 120


def test_summer_standing_crosses_a_finish_boundary_and_is_replayed():
    old = proof(demo())
    req = demo(standing={"Summer 2027": "warning"})
    plan = proof(req)
    assert plan.finish == "Spring 2028"
    assert plan.loads["Summer 2027"] <= 9
    assert any("Summer 2027" in note and "warning" in note for note in plan.assumptions)
    assert check_plan(req, old.model_dump(mode="json"))
    req.settings.deadline = "Fall 2027"
    # Unknown spring sections may change the deadline. A hard capacity bound cannot.
    assert solve_plan(req, repairs=False).status == "incomplete"
    req.settings.caps = {"Spring 2027": 3}
    failure = solve_plan(req, repairs=False)
    assert failure.status == "infeasible"
    assert any("warning" in note for note in failure.limits)
    assert "at most 24" in failure.conflicts[0]


@pytest.mark.parametrize("branch", ["general", "ai", "cyber", "data"])
def test_prefer_an_equally_early_full_plan_with_positive_forecasts_and_current_rules(branch):
    result = proof(PlanRequest(record={"branch": branch}, settings={"time_limit": 8}))
    assert result.status == "optimal" and result.finish == "Summer 2029"
    assert sum(result.loads.values()) == 120 and max(result.loads.values()) == 17
    assert all(row.offering.state == "forecast" for row in result.assignments)
    assert all(row.enrollment.coverage == "current" for row in result.assignments)
    assert "MATH 1190" in terms(result) and "MATH 1179" not in terms(result)
    assert result.objectives[-2].metric == "uncertain_courses"
    assert result.objectives[-2].value == 0 and result.complete_weeks == []


def test_an_earlier_conditional_finish_can_win_over_an_available_later_term():
    req = near("CS 4850", terms=2)
    req.snapshot = PlanRequest.model_validate(
        req.model_dump()
        | {
            "snapshot": {
                "source": "Synthetic listing",
                "snapshot_date": "2026-12-18",
                "synthetic": True,
                "sections": [
                    {
                        "term": "Spring 2031",
                        "course": "CS 4850",
                        "crn": "A",
                        "delivery": "asynchronous",
                        "status": "open",
                    }
                ],
            }
        }
    ).snapshot
    early = proof(req)
    assert early.finish == "Fall 2030" and early.objectives[-2].value == 1
    req.settings.allow_unknown = False
    later = proof(req)
    assert later.finish == "Spring 2031" and later.objectives[-2].value == 0


def test_ongoing_completion_before_planning_start_can_finish_after_the_last_posted_term():
    req = near()
    current = next(r for r in req.record.attempts if r.course == "CS 4850")
    current.status, current.term = "in_progress", "Summer 2030"
    result = proof(req)
    assert not result.assignments and result.finish is None
    assert "projected" in result.label.lower()
    assert any(
        "Summer 2030" in note and "in progress" in note.lower() for note in result.assumptions
    )
    assert req.record.as_of == "Spring 2030"


def test_closing_before_the_horizon_checks_a_substitution_on_the_projected_completion_date():
    req = near("CS 4850", excluded=["CS 4850"])
    row = Attempt(
        id="current-substitution",
        course="CS 3999",
        term="Summer 2030",
        credits=3,
        grade="A",
        status="in_progress",
        credit_confirmed=True,
        evidence="Synthetic transcript confirmation",
    )
    req.record.attempts.append(row)
    ruling = Approval(
        kind="degree",
        courses=["CS 3999"],
        substitutes_for=["CS 4850"],
        status="documented",
        evidence="Synthetic approval",
        until="Spring 2030",
    )
    req.record.approvals.append(ruling)
    assert solve_plan(req, repairs=False).status == "infeasible"
    ruling.start = ruling.until = "Summer 2030"
    assert not proof(req).assignments


def test_completion_beyond_the_forecast_still_proves_the_course_load_without_filler():
    req = PlanRequest(
        record={},
        settings={"start": "Spring 2027", "terms": 15, "cap": 15, "seed": 9, "time_limit": 8},
    )
    result = proof(req)
    assert result.finish == "Fall 2029"
    assert sum(result.loads.values()) == 120
    assert max(result.loads.values()) == 14
    # Eight terms include three summers. At 13 in each, the other five
    # terms at 15 give only 114 hours. Nine terms at 13 give only 117.
    assert sum(list(result.loads.values())[:8]) <= 114
    metrics = {s.metric: s for s in result.objectives}
    for metric, value in [("finish", 9), ("enrolled_hours", 120), ("peak", 14)]:
        stage = metrics[metric]
        assert stage.proven and stage.bound == stage.value == value
    unknown = [item for item in result.assignments if item.offering.state == "unknown"]
    assert unknown and metrics["uncertain_courses"].value >= len(unknown)
    assert any("Unknown offerings" in warning for warning in result.assumptions)
    assert all(item.requirements for item in result.assignments)
