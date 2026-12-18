from datetime import date

import pytest

from packages.planner.records import Attempt
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import FixedWork, FlexibleWork, Meeting, Section, Week
from packages.planner.week_check import check_weeks

SPRING = "Spring 2027"
SUMMER = "Summer 2027"
MONDAY = date(2027, 1, 11)
HOLIDAY = date(2027, 1, 18)
LAST = date(2027, 1, 25)
LECTURE = "CSE 1321"
LAB = "CSE 1321L"


def request(*sections, record=None, **settings):
    return PlanRequest.model_validate(
        {
            "record": record or {},
            "settings": {"terms": 1, **settings},
            "snapshot": {"source": "Example", "snapshot_date": "2026-12-15", "sections": sections}
            if sections
            else None,
        }
    )


def attempt(course=LECTURE, term=SPRING, grade="B"):
    return Attempt(
        id="private",
        course=course,
        term=term,
        grade=grade,
        credits=1 if course == LAB else 3,
        status="planned",
    )


def section(course=LECTURE, crn="1", **fields):
    return Section.model_validate(
        {
            "term": SPRING,
            "course": course,
            "crn": crn,
            "status": "open",
            "delivery": "asynchronous",
            **fields,
        }
    )


def week(*sections, **fields):
    return Week.model_validate(
        {
            "term": SPRING,
            "sections": sections,
            "fixed": [],
            "shifts": [],
            "campus_days": 0,
            "changes": 0,
            "gaps": 0,
            "travel_shortfall": 0,
            **fields,
        }
    )


def meeting(start, end, campus="Marietta", **fields):
    return Meeting.model_validate(
        {
            "first": MONDAY,
            "last": LAST,
            "days": [0],
            "start": start,
            "end": end,
            "campus": campus,
            **fields,
        }
    )


def test_every_term_including_skipped_summer_has_one_week():
    req = request(terms=2, summer=False)
    assert not check_weeks(req, [], [week(term=SUMMER), week()])
    assert check_weeks(req, [], [week()])
    assert check_weeks(req, [], [week(), week()])
    assert check_weeks(req, [], [week(), week(term="Fall 2027")])


def test_section_coverage_and_snapshot_identity():
    rows = [attempt()]
    offered = section()
    canceled = section(status="canceled", crn="2")
    assert not check_weeks(request(), rows, [week()])
    assert not check_weeks(request(canceled), rows, [week()])
    assert check_weeks(request(strict_terms=[SPRING]), rows, [week()])
    assert check_weeks(request(section(status="full")), rows, [week()])
    req = request(offered, canceled)
    assert not check_weeks(req, rows, [week(offered)])
    assert check_weeks(req, rows, [week()])
    assert check_weeks(req, [], [week(offered)])
    assert check_weeks(req, rows, [week(offered, offered)])
    assert check_weeks(req, rows, [week(section(term=SUMMER))])
    assert check_weeks(req, rows, [week(section(links={LAB: ["2"]}))])
    assert check_weeks(request(section(credits=4)), rows, [week(section(credits=4))])


def test_locks_and_hard_starts_apply_to_all_meetings():
    timed = section(
        delivery="hybrid",
        meetings=[
            meeting(700, 750),
            meeting(540, 700, "Online"),
        ],
    )
    other = section(crn="2")
    req = request(
        timed,
        other,
        strict_terms=[SPRING],
        earliest_start=540,
        hard_start=True,
        pins={LECTURE: SPRING},
        section_locks={LECTURE: "1"},
    )
    valid = week(timed, campus_days=1)
    assert not check_weeks(req, [attempt()], [valid])
    assert check_weeks(req, [attempt()], [week(other)])
    assert check_weeks(req, [], [week()])
    req.settings.earliest_start = 541
    assert check_weeks(req, [attempt()], [valid])
    req.settings.hard_start = False
    assert not check_weeks(req, [attempt()], [valid])


@pytest.mark.parametrize("status", ["full", "closed", "canceled"])
def test_unavailable_section_cannot_be_chosen(status):
    chosen = section(status=status)
    assert check_weeks(
        request(chosen, section(crn="2"), waitlist=True), [attempt()], [week(chosen)]
    )


@pytest.mark.parametrize(
    "chosen",
    [
        section(status="unknown"),
        section(delivery="online"),
        section(delivery="unknown"),
        section(delivery="in_person", arranged=True),
        section(status="waitlisted"),
    ],
)
def test_exploratory_only(chosen):
    req = request(chosen, waitlist=True)
    assert not check_weeks(req, [attempt()], [week(chosen)])
    req.settings.strict_terms = [SPRING]
    assert check_weeks(req, [attempt()], [week(chosen)])


@pytest.mark.parametrize("flag", [True, False])
def test_permission_requires_current_documentation(flag):
    chosen = section(permission=flag, status="open" if flag else "permission")
    approval = {
        "kind": "permission",
        "status": "documented",
        "evidence": "private",
        "courses": [LECTURE],
        "until": SPRING,
    }
    assert check_weeks(request(chosen), [attempt()], [week(chosen)])
    req = request(chosen, record={"approvals": [approval]})
    assert not check_weeks(req, [attempt()], [week(chosen)])
    req.settings.strict_terms = [SPRING]
    assert bool(check_weeks(req, [attempt()], [week(chosen)])) == (not flag)
    req.settings.strict_terms = []
    req.record.approvals[0].until = "Fall 2026"
    errors = check_weeks(req, [attempt()], [week(chosen)])
    assert errors and "private" not in str(errors)


@pytest.mark.parametrize("code", [LECTURE, "CSE 1322"])
def test_waitlist_requires_opt_in_and_matched_status_even_without_links(code):
    rows = [attempt(code), attempt(code + "L")]
    lab = section(code + "L", "2", status="waitlisted")
    lecture = section(code, status="waitlisted")
    pair = week(lecture, lab)
    assert check_weeks(request(lecture, lab), rows, [pair])
    assert not check_weeks(request(lecture, lab, waitlist=True), rows, [pair])
    mixed = section(code)
    assert check_weeks(request(mixed, lab, waitlist=True), rows, [week(mixed, lab)])


def test_linked_crn_must_be_selected_in_the_same_term_or_excused():
    lecture = section(links={LAB: ["2"]})
    lab = section(LAB, "2")
    other = section(LAB, "3")
    req = request(lecture, lab, other)
    rows = [attempt(), attempt(LAB)]
    assert not check_weeks(req, rows, [week(lab, lecture)])
    assert check_weeks(req, rows, [week(other, lecture)])
    assert check_weeks(req, [attempt()], [week(lecture)])
    approval = {"kind": "pairing", "status": "documented", "courses": [LECTURE], "evidence": "ok"}
    req = request(lecture, record={"approvals": [approval]})
    assert not check_weeks(req, [attempt()], [week(lecture)])
    req.record.approvals[0].status = "pending"
    assert check_weeks(req, [attempt()], [week(lecture)])


def test_only_recognized_prior_pass_or_earlier_projected_pass_waives_link():
    lecture = section(links={LAB: ["2"]})
    posted = attempt(LAB, "Fall 2026", "C")
    posted.status = "completed"
    posted.origin = "transfer"
    req = request(lecture, record={"attempts": [posted]})
    assert check_weeks(req, [attempt()], [week(lecture)])
    req.record.attempts[0].accepted = True
    assert not check_weeks(req, [attempt()], [week(lecture)])
    req.record.attempts[0].credits = 3
    assert check_weeks(req, [attempt()], [week(lecture)])
    req.record.attempts[0].credits = 1
    req.record.attempts[0].grade = "D"
    assert check_weeks(req, [attempt()], [week(lecture)])

    later = section(term=SUMMER, links={LAB: ["2"]})
    req = request(later, terms=2)
    weeks = [week(later, term=SUMMER), week()]
    rows = [attempt(term=SUMMER), attempt(LAB, grade="C")]
    assert not check_weeks(req, rows, weeks)
    rows[1].term = SUMMER
    assert check_weeks(req, rows, weeks)


def test_exceptions_and_inclusive_session_endpoints():
    work = FixedWork(term=SPRING, label="private", meeting=meeting(540, 600, exceptions=[HOLIDAY]))
    visit = meeting(599, 650, first=HOLIDAY, last=HOLIDAY)
    chosen = section(delivery="in_person", meetings=[visit])
    req = request(chosen, fixed=[work])
    plan = week(chosen, fixed=[work], campus_days=1)
    assert not check_weeks(req, [attempt()], [plan])
    errors = check_weeks(req, [attempt()], [week(chosen, campus_days=1)])
    assert errors and "private" not in str(errors)
    collision = section(delivery="in_person", meetings=[meeting(599, 650, first=LAST)])
    assert check_weeks(
        request(collision, fixed=[work]),
        [attempt()],
        [week(collision, fixed=[work], campus_days=1)],
    )


@pytest.mark.parametrize(("campus", "changes"), [("Kennesaw", 2), ("Marietta", 0)])
def test_online_meeting_splits_travel_but_both_gaps_count(campus, changes):
    work = FixedWork(term=SPRING, meeting=meeting(480, 540, exceptions=[HOLIDAY]))
    chosen = section(
        delivery="hybrid",
        meetings=[
            meeting(560, 580, "Online", exceptions=[HOLIDAY]),
            meeting(610, 660, campus),
        ],
    )
    travel = {"between": 40, "local": 40, "hard": False}
    req = request(chosen, fixed=[work], travel=travel)
    plan = week(chosen, fixed=[work], campus_days=1, changes=changes, gaps=100, travel_shortfall=20)
    assert not check_weeks(req, [attempt()], [plan])
    for field in ("campus_days", "changes", "gaps", "travel_shortfall"):
        altered = plan.model_copy(update={field: getattr(plan, field) + 1})
        assert check_weeks(req, [attempt()], [altered])
    req.settings.travel.hard = True
    assert check_weeks(req, [attempt()], [plan])
    req.settings.travel.between = req.settings.travel.local = 30
    plan.travel_shortfall = 0
    assert not check_weeks(req, [attempt()], [plan])


def test_flexible_work_exact_target_offset_grid_and_inherited_dates():
    job = FlexibleWork(
        term=SPRING,
        campus="Kennesaw",
        days=[0, 1],
        first=MONDAY,
        last=LAST,
        exceptions=[HOLIDAY],
        earliest=605,
        latest=785,
        grid=30,
        min_minutes=60,
        max_minutes=120,
        max_days=2,
        target_minutes=180,
    )
    first = meeting(605, 665, "Kennesaw", exceptions=[HOLIDAY])
    second = meeting(665, 785, "Kennesaw", days=[1], exceptions=[HOLIDAY])
    req = request(flexible=[job])
    plan = week(shifts=[first, second], campus_days=2)
    assert not check_weeks(req, [], [plan])
    assert check_weeks(request(), [], [plan])
    assert check_weeks(req, [], [week()])
    for fields in (
        {"exceptions": []},
        {"first": HOLIDAY},
        {"last": HOLIDAY},
        {"campus": "Marietta"},
        {"days": [2]},
        {"days": [0, 1]},
        {"start": 610, "end": 670},
        {"start": 575, "end": 635},
        {"end": 695},
    ):
        changed = first.model_copy(update=fields)
        assert check_weeks(req, [], [week(shifts=[changed, second], campus_days=2)])
    req.settings.flexible[0].max_days = 1
    assert check_weeks(req, [], [plan])
    split = meeting(665, 785, "Kennesaw", exceptions=[HOLIDAY])
    assert check_weeks(req, [], [week(shifts=[first, split], campus_days=1)])


def test_flexible_work_must_fit_after_class_on_every_active_date():
    job = FlexibleWork(
        term=SPRING,
        campus="Kennesaw",
        days=[0],
        first=MONDAY,
        last=LAST,
        exceptions=[HOLIDAY],
        earliest=570,
        latest=720,
        grid=15,
        min_minutes=60,
        max_minutes=60,
        max_days=1,
        target_minutes=60,
    )
    chosen = section(delivery="in_person", meetings=[meeting(540, 600, first=LAST)])
    req = request(chosen, flexible=[job], travel={"between": 30})
    shift = meeting(630, 690, "Kennesaw", exceptions=[HOLIDAY])
    plan = week(chosen, shifts=[shift], campus_days=1, changes=1, gaps=30)
    assert not check_weeks(req, [attempt()], [plan])
    plan.shifts = [meeting(615, 675, "Kennesaw", exceptions=[HOLIDAY])]
    plan.gaps = plan.travel_shortfall = 15
    assert check_weeks(req, [attempt()], [plan])
    req.settings.travel.between = 0
    plan.shifts = [meeting(585, 645, "Kennesaw", exceptions=[HOLIDAY])]
    plan.gaps = plan.travel_shortfall = 0
    assert check_weeks(req, [attempt()], [plan])


def test_repeated_topics_match_distinct_sections_regardless_of_order():
    first = attempt("CS 4491")
    first.topic = "Robotics"
    second = first.model_copy(update={"id": "second", "topic": "Networks"})
    robotics = section("CS 4491", "1", topic="robotics")
    networks = section("CS 4491", "2", topic="Networks")
    general = section("CS 4491", "3")
    req = request(robotics, networks, general)
    assert not check_weeks(req, [first, second], [week(networks, robotics)])
    assert check_weeks(req, [first, second], [week(networks, networks)])
    assert check_weeks(req, [first, second], [week(general, robotics)])
    assert check_weeks(req, [second], [week(robotics)])
