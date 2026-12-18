"""Replay selected sections, work, and travel on actual local dates."""

from collections import Counter, defaultdict
from datetime import date, timedelta

from .enrollment import PAIR_COURSES, meets_grade, permitted, rulebook
from .planning_data import history, projected_attempt
from .records import Attempt, term_number
from .scenario import PlanRequest
from .schedule import FlexibleWork, Meeting, Section, Travel, Week

_PHYSICAL = {"Marietta", "Kennesaw"}


def meeting_dates(meeting: Meeting) -> set[date]:
    span = (meeting.last - meeting.first).days + 1
    days = (meeting.first + timedelta(days=i) for i in range(span))
    return {day for day in days if day.weekday() in meeting.days}.difference(meeting.exceptions)


def _valid_shifts(job: FlexibleWork | None, shifts: list[Meeting]) -> bool:
    if job is None:
        return not shifts
    days = set()
    total = 0
    for shift in shifts:
        length = shift.end - shift.start
        if (
            len(shift.days) != 1
            or shift.days[0] not in job.days
            or shift.days[0] in days
            or shift.campus != job.campus
            or shift.first != job.first
            or shift.last != job.last
            or set(shift.exceptions) != set(job.exceptions)
            or not job.earliest <= shift.start < shift.end <= job.latest
            or not job.min_minutes <= length <= job.max_minutes
            or (shift.start - job.earliest) % job.grid
            or length % job.grid
        ):
            return False
        days.add(shift.days[0])
        total += length
    return len(days) <= job.max_days and total == job.target_minutes


def check_meetings(meetings: list[Meeting], travel: Travel) -> list[str]:
    """Check a proposed section against other commitments on shared dates."""
    return _calendar({"": meetings}, travel, [])


def _calendar(by_term: dict[str, list[Meeting]], travel: Travel, reported: list[Week]) -> list[str]:
    calendar: dict[date, list[tuple[str, Meeting]]] = defaultdict(list)
    for term, meetings in by_term.items():
        for meeting in meetings:
            dates = meeting_dates(meeting)
            if not dates:
                return ["Meeting has no active dates"]
            for day in dates:
                calendar[day].append((term, meeting))

    campus_days = defaultdict(set)
    changes, gaps, shortfall = Counter(), Counter(), Counter()
    for day, events in calendar.items():
        end = None
        campus = None
        longest_gap = 0
        for term, event in sorted(events, key=lambda pair: pair[1].start):
            if end is not None:
                idle = event.start - end
                if idle < 0:
                    return ["Overlapping commitments"]
                gaps[term] += idle
                longest_gap = max(longest_gap, idle)
            end = event.end
            if event.campus in _PHYSICAL:
                campus_days[term].add(day.weekday())
                if campus is not None:
                    changes[term] += campus != event.campus
                    required = travel.local if campus == event.campus else travel.between
                    shortfall[term] += max(0, required - longest_gap)
                campus = event.campus
                longest_gap = 0

    errors = []
    if travel.hard and shortfall.total():
        errors.append("Insufficient uninterrupted travel time")
    for week in reported:
        term = week.term
        expected = (len(campus_days[term]), changes[term], gaps[term], shortfall[term])
        if (week.campus_days, week.changes, week.gaps, week.travel_shortfall) != expected:
            errors.append("Weekly totals disagree with the calendar")
    return errors


def _matches(section: Section, row: Attempt) -> bool:
    return (
        row.course == section.course
        and (section.credits is None or section.credits == row.credits)
        and section.topic.casefold() == row.topic.casefold()
    )


def _check_sections(
    req: PlanRequest,
    week: Week,
    rows: list[Attempt],
    passed: set[str],
    unlisted: set[tuple[str, str]],
) -> list[str]:
    settings = req.settings
    term = week.term
    strict = term in settings.strict_terms
    imported = {s.crn: s for s in (req.snapshot.sections if req.snapshot else []) if s.term == term}
    scheduled = {s.course for s in imported.values() if s.status != "canceled"}
    required = [
        row
        for row in rows
        if row.resident
        and (strict or (row.course in scheduled and (term, row.course) not in unlisted))
    ]
    if Counter(row.course for row in required) != Counter(s.course for s in week.sections):
        return ["Section coverage does not match selected attempts"]
    if len({s.crn for s in week.sections}) != len(week.sections):
        return ["Duplicate section"]

    errors = []
    selected: dict[str, set[str]] = defaultdict(set)
    for section in week.sections:
        if imported.get(section.crn) != section:
            return ["Section differs from the supplied snapshot"]
        selected[section.course].add(section.crn)

    for course, crn in settings.section_locks.items():
        if settings.pins[course] == term and crn not in selected[course]:
            errors.append("Section lock violated")

    for section in sorted(
        week.sections, key=lambda s: (bool(s.topic), bool(s.credits)), reverse=True
    ):
        code = section.course
        entry = rulebook().courses.get(code)
        rule_id = entry.id if entry else "unconfirmed." + code.replace(" ", "")
        row = next((r for r in required if _matches(section, r)), None)
        if row is None:
            return ["Section credits or topic do not match the attempt"]
        required.remove(row)
        if (
            section.status in {"full", "closed", "canceled"}
            or (section.status == "waitlisted" and not settings.waitlist)
            or (strict and section.status != "open")
        ):
            errors.append("Section status disallowed")
        if (
            (settings.online_learner and section.campus_restriction == "main")
            or (not settings.online_learner and section.campus_restriction == "online_learner")
            or (
                settings.online_learner
                and (
                    section.delivery in {"hybrid", "in_person"}
                    or (section.delivery == "unknown" and not settings.allow_unknown)
                    or any(m.campus not in {"Online", "TBA"} for m in section.meetings)
                )
            )
        ):
            errors.append("Section conflicts with registration campus")
        if strict and not section.timing_known:
            errors.append("Unverified timing in a strict term")
        if (section.permission or section.status == "permission") and not permitted(
            req.record.approvals, "permission", code, term, row.topic, rule_id, crn=section.crn
        ):
            errors.append("Missing section permission")
        if settings.hard_start and any(m.start < settings.earliest_start for m in section.meetings):
            errors.append("Section starts too early")
        for other, allowed in section.links.items():
            if other in passed or permitted(
                req.record.approvals, "pairing", code, term, row.topic, rule_id
            ):
                continue
            if selected[other].isdisjoint(allowed):
                errors.append("Missing or incompatible linked section")

    for lecture in PAIR_COURSES:
        statuses = {s.status for s in week.sections if s.course in {lecture, lecture + "L"}}
        if {"open", "waitlisted"} <= statuses:
            errors.append("Mixed lecture and lab registration statuses")
    return errors


def check_weeks(
    req: PlanRequest,
    attempts: list[Attempt],
    weeks: list[Week],
    *,
    unlisted: set[tuple[str, str]] | None = None,
) -> list[str]:
    """Check one week per term against selected future attempts and the original request."""
    settings = req.settings
    if Counter(w.term for w in weeks) != Counter(settings.calendar):
        return ["Expected one week per calendar term"]

    errors = []
    events = {}
    jobs = {job.term: job for job in settings.flexible}
    passed = {row.course for row in history(req) if meets_grade(row, "C")}
    for week in sorted(weeks, key=lambda w: term_number(w.term)):
        rows = [row for row in attempts if row.term == week.term]
        fixed = [work for work in settings.fixed if work.term == week.term]
        if Counter(w.model_dump_json() for w in fixed) != Counter(
            w.model_dump_json() for w in week.fixed
        ):
            errors.append("Fixed work differs from the request")
        if not _valid_shifts(jobs.get(week.term), week.shifts):
            errors.append("Flexible shifts violate the work request")
        errors.extend(_check_sections(req, week, rows, passed, unlisted or set()))
        events[week.term] = [work.meeting for work in week.fixed] + week.shifts
        events[week.term].extend(m for section in week.sections for m in section.meetings)
        passed.update(row.course for row in rows if meets_grade(projected_attempt(req, row), "C"))
    return errors + _calendar(events, settings.travel, weeks)
