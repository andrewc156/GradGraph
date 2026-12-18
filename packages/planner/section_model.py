"""Select meeting bundles jointly with attempts, never as a timetable repair."""

from collections import defaultdict

from ortools.sat.python import cp_model

from .domain import Domain, Option
from .enrollment import PAIRS, advising_caution, meets_grade, permitted, section_obstacle
from .planning_data import offering
from .predicates import Condition, EnrollmentModel
from .scenario import PlanRequest
from .schedule import Section
from .timetable import TermSchedule, add_timetables


def can_select(req: PlanRequest, section: Section, option: Option) -> bool:
    prefs = req.settings
    row = option.row
    if section_obstacle(
        section,
        req.record.approvals,
        option.entry.id,
        strict=section.term in prefs.strict_terms,
        waitlist=prefs.waitlist,
        online_learner=prefs.online_learner,
        allow_unknown=prefs.allow_unknown,
    ):
        return False
    if section.credits is not None and section.credits != row.credits:
        return False
    return row.topic.casefold() == section.topic.casefold()


class SectionModel:
    def __init__(
        self,
        model: cp_model.CpModel,
        request: PlanRequest,
        data: Domain,
        enrollment: EnrollmentModel,
        assumption,
    ):
        prefs = request.settings
        placements = enrollment.placements
        sections = defaultdict(list)
        if request.snapshot:
            for s in request.snapshot.sections:
                sections[s.term, s.course].append(s)
        rules = {o.code: o.entry.id for o in data.options if o.row.resident}
        self.known_hours = []
        self.penalty = []
        self.unlisted = []
        self.uncertain = []
        schedules = []
        self.unavailable = set()
        self.missing_links = set()
        blocked_start = assumption("Hard start-time limit") if prefs.hard_start else None
        for i, term in enumerate(prefs.calendar):
            slots = []
            owner = {}
            components = defaultdict(list)
            for option in data.options:
                code, row = option.code, option.row
                chosen = placements[row.id].get(i)
                if chosen is None:
                    continue
                if not row.resident:
                    self.uncertain.append(chosen)
                    continue
                availability = offering(request, code, term)
                if availability.state == "not_expected":
                    model.add(chosen == 0)
                    continue
                if term in prefs.strict_terms and availability.state != "scheduled":
                    self.unavailable.add((code, term))
                    model.add(chosen == 0)
                    continue
                if availability.state == "unknown" and (
                    not prefs.allow_unknown
                    or (not option.fixed and option.entry.coverage == "unconfirmed")
                ):
                    self.unavailable.add((code, term))
                    model.add(chosen == 0)
                    continue
                # An imported topic can only support its own listed sections.
                # Topic-specific clearance can also support a conditional projection.
                needs_section = (
                    bool(row.topic)
                    and not option.fixed
                    and not permitted(
                        request.record.approvals,
                        "permission",
                        code,
                        term,
                        row.topic,
                        option.entry.id,
                        specific=True,
                    )
                )
                clear = option.entry.coverage == "current" and not advising_caution(code)
                if not clear or availability.state in {"assumed", "unknown"}:
                    self.uncertain.append(chosen)
                if availability.state != "scheduled":
                    if needs_section:
                        model.add(chosen == 0)
                    continue
                available = []
                for section in sections[term, code]:
                    if not can_select(request, section, option):
                        if (
                            prefs.online_learner
                            and section.delivery == "unknown"
                            and not prefs.allow_unknown
                        ):
                            self.unavailable.add((code, term))
                        if term in prefs.strict_terms and (
                            (section.status == "open" and not section.timing_known)
                            or section.status == "unknown"
                        ):
                            self.unavailable.add((code, term))
                        continue
                    decision = model.new_bool_var(f"section_{term}_{section.crn}")
                    available.append(decision)
                    if section.timing_known:
                        self.known_hours.append(row.credits * decision)
                    owner[decision.index] = row.id
                    if clear and (section.status != "open" or not section.timing_known):
                        self.uncertain.append(decision)
                    components[code].append((section, decision))
                    slots.append((section, decision))
                    if prefs.preferred_delivery and section.delivery != prefs.preferred_delivery:
                        self.penalty.append(decision)
                    for meeting in section.meetings:
                        if meeting.start < prefs.earliest_start:
                            if blocked_start is not None:
                                model.add(decision == 0).only_enforce_if(blocked_start)
                            else:
                                self.penalty.append(decision)
                        if (
                            prefs.preferred_campus
                            and meeting.campus in {"Marietta", "Kennesaw"}
                            and meeting.campus != prefs.preferred_campus
                        ):
                            self.penalty.append(decision)
                        if prefs.avoid_days:
                            weekdays = {d.weekday() for d in meeting.dates()}
                            self.penalty.append(
                                len(weekdays.intersection(prefs.avoid_days)) * decision
                            )
                # A CRN lock forces its matching section below. A different topic
                # of the same code may still lack a listing in a partial import.
                if not needs_section and not availability.complete:
                    fallback = offering(request, code, term, without_section=True)
                    if term not in prefs.strict_terms and (
                        prefs.allow_unknown or fallback.state == "assumed"
                    ):
                        unlisted = model.new_bool_var("unconfirmed_section")
                        available.append(unlisted)
                        self.unlisted.append(unlisted)
                        if clear:
                            self.uncertain.append(unlisted)
                    else:
                        self.unavailable.add((code, term))
                model.add(sum(available) == chosen)
            for code, crn in prefs.section_locks.items():
                if prefs.pins[code] == term:
                    locked = [x for s, x in components[code] if s.crn == crn]
                    model.add(sum(locked) == 1).only_enforce_if(
                        assumption("Section lock for " + code)
                    )
            for s, v in slots:
                for course, allowed in s.links.items():
                    approved = permitted(
                        request.record.approvals,
                        "pairing",
                        s.course,
                        term,
                        s.topic,
                        rules[s.course],
                    )
                    if approved or any(
                        a.course == course and meets_grade(a, "C") for a in data.earlier
                    ):
                        continue
                    imported = {other.crn for other in sections[term, course]}
                    if set(allowed) - imported and not request.snapshot.complete_for(course, term):
                        self.missing_links.add((term, s.course, s.crn, course))
                    linked = [
                        Condition(flag, {owner[flag.index]: 0})
                        for other, flag in components[course]
                        if other.crn in allowed
                    ]
                    passed = [
                        Condition(x, {opt.row.id: 0})
                        for opt in enrollment.by_code[course]
                        if meets_grade(opt.row, "C")
                        for j, x in placements[opt.row.id].items()
                        if j < i
                    ]
                    condition = enrollment.group(linked + passed, any_of=True)
                    enrollment.require(owner[v.index], v, condition)
                if s.course in PAIRS and not s.course.endswith("L"):
                    for lab, w in components[PAIRS[s.course]]:
                        if {lab.status, s.status} == {"open", "waitlisted"}:
                            model.add_at_most_one(v, w)
            fixed = [f for f in prefs.fixed if f.term == term]
            flexible = next((f for f in prefs.flexible if f.term == term), None)
            schedules.append(TermSchedule(term, slots, fixed, flexible))
        self.weeks = add_timetables(model, schedules, prefs.travel)
        self.campus_days = sum(w.campus_days for w in self.weeks)
        self.changes = sum(w.changes for w in self.weeks)
        self.gaps = sum(w.gaps for w in self.weeks)
        self.travel = sum(w.travel_shortfall for w in self.weeks)
