"""Select meeting bundles jointly with attempts, never as a timetable repair."""

from collections import defaultdict

from ortools.sat.python import cp_model

from .domain import Domain, Option
from .enrollment import PAIRS, meets_grade, permitted
from .planning_data import offering
from .scenario import PlanRequest
from .schedule import Section
from .timetable import add_timetable


def can_select(req: PlanRequest, section: Section, option: Option) -> bool:
    prefs = req.settings
    row = option.row
    strict = section.term in prefs.strict_terms
    if section.status in {"closed", "canceled", "full"}:
        return False
    if strict and (section.status != "open" or not section.timing_known):
        return False
    if section.status == "waitlisted" and not prefs.waitlist:
        return False
    if (section.permission or section.status == "permission") and not permitted(
        req.record.approvals, "permission", option.code, section.term, row.topic, option.entry.id
    ):
        return False
    if section.credits is not None and section.credits != row.credits:
        return False
    return row.topic.casefold() == section.topic.casefold()


class SectionModel:
    def __init__(
        self, model: cp_model.CpModel, request: PlanRequest, data: Domain, placements, assumption
    ):
        prefs = request.settings
        sections = defaultdict(list)
        if request.snapshot:
            for s in request.snapshot.sections:
                sections[s.term, s.course].append(s)
        self.offerings = {}
        self.choices = defaultdict(list)
        self.penalty = []
        self.uncertain = []
        self.weeks = []
        self.unavailable = set()
        blocked_start = assumption("Hard start-time limit") if prefs.hard_start else None
        for i, term in enumerate(prefs.calendar):
            slots = []
            components = defaultdict(list)
            for option in data.options:
                code, row = option.code, option.row
                chosen = placements[row.id].get(i)
                if chosen is None:
                    continue
                availability = offering(request, code, term)
                self.offerings[code, i] = availability
                if availability.state == "not_expected":
                    model.add(chosen == 0)
                    continue
                if term in prefs.strict_terms and availability.state != "scheduled":
                    self.unavailable.add((code, term))
                    model.add(chosen == 0)
                    continue
                if availability.state == "unknown":
                    if not prefs.allow_unknown:
                        self.unavailable.add((code, term))
                        model.add(chosen == 0)
                        continue
                    self.uncertain.append(chosen)
                if availability.state != "scheduled":
                    continue
                available = []
                for section in sections[term, code]:
                    if not can_select(request, section, option):
                        if term in prefs.strict_terms and (
                            (section.status == "open" and not section.timing_known)
                            or section.status == "unknown"
                        ):
                            self.unavailable.add((code, term))
                        continue
                    decision = model.new_bool_var(f"section_{term}_{section.crn}")
                    if code in prefs.section_locks and section.crn != prefs.section_locks[code]:
                        model.add(decision == 0).only_enforce_if(
                            assumption("Section lock for " + code)
                        )
                    available.append(decision)
                    self.choices[row.id, i].append((section, decision))
                    components[code].append((section, decision))
                    slots.append((section, decision))
                    if not section.timing_known or section.status != "open":
                        self.uncertain.append(decision)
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
                        self.penalty.append(
                            len(set(meeting.days) & set(prefs.avoid_days)) * decision
                        )
                model.add(sum(available) == chosen)
            for s, v in slots:
                for course, allowed in s.links.items():
                    approved = permitted(
                        request.record.approvals, "pairing", s.course, term, s.topic
                    )
                    if approved or any(
                        a.course == course and meets_grade(a, "C") for a in data.earlier
                    ):
                        continue
                    linked = [flag for other, flag in components[course] if other.crn in allowed]
                    passed = [
                        x
                        for opt in data.options
                        if opt.code == course and meets_grade(opt.row, "C")
                        for j, x in placements[opt.row.id].items()
                        if j < i
                    ]
                    model.add(v <= sum(linked + passed))
                if s.course in PAIRS and not s.course.endswith("L"):
                    for lab, w in components[PAIRS[s.course]]:
                        if lab.status != s.status:
                            model.add_at_most_one(v, w)
            fixed = [f for f in prefs.fixed if f.term == term]
            flexible = next((f for f in prefs.flexible if f.term == term), None)
            week = add_timetable(model, term, slots, fixed, flexible, prefs.travel)
            self.weeks.append(week)
        self.campus_days = sum(w.campus_days for w in self.weeks)
        self.changes = sum(w.changes for w in self.weeks)
        self.gaps = sum(w.gaps for w in self.weeks)
        self.travel = sum(w.travel_shortfall for w in self.weeks)
