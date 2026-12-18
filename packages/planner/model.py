"""A single enrollment, allocation, section and work model."""

from collections import defaultdict

from ortools.sat.python import cp_model

from .allocation import AllocationModel
from .catalog import credit_conflicts
from .directory import credit_issue, directed_study
from .domain import Domain
from .elective_bound import Electives
from .enrollment import campus_obstacle, permitted
from .planning_data import attempts_so_far, prior_cutoff
from .predicates import EnrollmentModel
from .prior_gpa import add_prior_gpa
from .records import term_number
from .scenario import PlanRequest, credit_limit
from .section_model import SectionModel


class PlanningModel:
    def __init__(
        self,
        req: PlanRequest,
        data: Domain,
        window: tuple[int, int] | None = None,
        explain=False,
        *,
        pool: Electives | None = None,
    ):
        self.model = model = cp_model.CpModel()
        self.labels = {}
        self.flags = {}
        self.explain = explain
        self.request = req
        self.data = data
        prefs = req.settings
        terms = prefs.calendar
        start, end = window or (0, len(terms))
        self.pool = pool
        self.bound = pool.bound(model, req, end) if pool is not None else None
        self.placements = {}
        self.selected = {}
        by_code = defaultdict(list)
        term_codes = defaultdict(list)
        loads = defaultdict(list)
        study = defaultdict(list)
        by_identity = defaultdict(list)
        self.finish = model.new_int_var(start, end, "finish")
        self.active = []
        fixed = defaultdict(list)
        for item in data.options:
            if item.fixed:
                fixed[item.code].append(item.row)
        for opt in data.options:
            row, code = opt.row, opt.code
            present = model.new_bool_var("selected." + row.id)
            self.selected[row.id] = present
            by_code[code].append(present)
            if not opt.fixed:
                by_identity[data.identity(row)].append(present)
            placements = {}
            directed = row.resident and directed_study(row)
            attempts = attempts_so_far(data.earlier, code)
            attempts += attempts_so_far(
                [
                    r
                    for r in fixed[code]
                    if not opt.fixed or term_number(r.term) < term_number(row.term)
                ],
                code,
            )
            for i, term in enumerate(terms):
                if opt.fixed and term != row.term:
                    continue
                if not opt.fixed and any(
                    term_number(a.term) >= term_number(term) for a in fixed[code]
                ):
                    continue
                if i >= end:
                    continue
                if opt.entry.permission and not permitted(
                    req.record.approvals,
                    "permission",
                    code,
                    term,
                    row.topic,
                    opt.entry.id,
                    specific=opt.entry.topic_specific,
                ):
                    continue
                if (
                    row.resident
                    and attempts >= 2
                    and not any(
                        a.id == row.id and a.status == "in_progress" for a in req.record.attempts
                    )
                    and not row.repeat_credit
                    and not permitted(req.record.approvals, "repeat", code, term, row.topic)
                ):
                    continue
                x = model.new_bool_var(f"{row.id}@{i}")
                placements[i] = x
                loads[i].append(x * row.credits)
                if directed:
                    study[i].append(x * row.credits)
                term_codes[code, i].append(x)
                if any(block.course == code and block.term == term for block in prefs.forbidden):
                    model.add(x == 0).only_enforce_if(
                        self.assumption("Excluded placement for " + code)
                    )
            self.placements[row.id] = placements
            model.add(sum(placements.values()) == present)
            if row.resident and (
                reason := campus_obstacle(opt.entry.campus_restriction, prefs.online_learner)
            ):
                model.add(present == 0).only_enforce_if(self.assumption(f"{code} {reason}"))
            if code in prefs.excluded:
                model.add(present == 0).only_enforce_if(self.assumption("Excluded " + code))
            if opt.fixed:
                model.add(present == 1)
        for slots in by_identity.values():
            model.add_at_most_one(slots)
        for (code, i), slots in term_codes.items():
            # Only pre-checked, fixed topics may share a code and semester.
            if sum(r.term == terms[i] and r.repeat_credit for r in fixed[code]) < 2:
                model.add_at_most_one(slots)
        for course, term in prefs.pins.items():
            model.add(sum(term_codes[course, terms.index(term)]) >= 1).only_enforce_if(
                self.assumption(f"Keep {course} in {term}")
            )
        for course in prefs.requested:
            after = prefs.requested_after.get(course)
            eligible = (
                [
                    x
                    for i, t in enumerate(terms)
                    if prefs.satisfies_request(course, t)
                    for x in term_codes[course, i]
                ]
                if after
                else by_code[course]
            )
            label = "Include " + course + (f" after {after}" if after else "")
            model.add(sum(eligible) >= 1).only_enforce_if(self.assumption(label))

        self.loads = []
        for i, term in enumerate(terms):
            load = model.new_int_var(0, 30, "load")
            self.loads.append(load)
            model.add(load == sum(loads[i]) + (self.bound.hours[i] if self.bound else 0))
            if study[i]:
                model.add(sum(study[i]) <= 3)
            active = model.new_bool_var("active")
            self.active.append(active)
            model.add(load >= 1).only_enforce_if(active)
            model.add(load == 0).only_enforce_if(~active)
            cap = credit_limit(req, term)
            model.add(load <= cap).only_enforce_if(self.assumption(f"{term} cap of {cap}"))
            if prefs.minimum:
                model.add(load >= prefs.minimum).only_enforce_if(
                    [active, self.assumption("Active-term minimum")]
                )
        # A degree decision may take effect after the last class. Reaching its
        # first valid term does not require any enrollment in that term.
        model.add_max_equality(
            self.finish, [start, *((i + 1) * x for i, x in enumerate(self.active))]
        )
        if prefs.deadline:
            model.add(self.finish <= terms.index(prefs.deadline) + 1).only_enforce_if(
                self.assumption("Finish by " + prefs.deadline)
            )

        add_prior_gpa(model, req, data, self.placements, self.bound)
        self.enrollment = EnrollmentModel(model, req, data, self.placements, self.bound)
        self.sections = SectionModel(model, req, data, self.enrollment, self.assumption)
        self._credits(terms[end - 1] if end else prior_cutoff(req))
        self._objectives()

    def assumption(self, label):
        if label not in self.flags:
            if self.explain:
                flag = self.model.new_bool_var("user")
                self.model.add_assumption(flag)
                self.labels[flag.index] = label
            else:
                flag = self.model.new_constant(1)
            self.flags[label] = flag
        return self.flags[label]

    def _credits(self, as_of):
        model, data, req = self.model, self.data, self.request
        prefs = req.settings
        earlier = data.baseline()
        keys = {a.course for a in earlier.values()}
        replacement = defaultdict(list)
        earning = {}
        future = []
        for opt in data.options:
            row = opt.row
            if opt.fixed or not row.earned or not self.placements[row.id]:
                continue
            past = earlier.get(data.identity(row))
            if past and data.rank(past) > data.rank(row):
                continue
            earning[row.id] = self.selected[row.id]
            future.append(row)
            if past:
                replacement[past.id].append(self.selected[row.id])
        for row in earlier.values():
            if row.id in replacement:
                stays = model.new_bool_var("prior_credit")
                model.add(stays + sum(replacement[row.id]) == 1)
                earning[row.id] = stays
        for first, second in credit_conflicts(data.degree):
            left, right = set(first), set(second)
            branch = model.new_bool_var("credit_group")
            if keys & left:
                model.add(branch == 1)
            if keys & right:
                model.add(branch == 0)
            for option in data.options:
                if not option.fixed and (option.code in left or option.code in right):
                    model.add(branch == int(option.code in left)).only_enforce_if(
                        self.selected[option.row.id]
                    )
        eligible = list(earlier.values()) + future
        req_at_finish = req.record.model_copy(update={"as_of": as_of})
        allocation = AllocationModel(
            model, req_at_finish, data.degree, eligible, earning, require_all=True, bound=self.bound
        )
        self.allocation = allocation
        model.add(sum(allocation.major.values()) >= 21)

        # The transcript keeps reported credit. An unverified claim cannot
        # unlock a threshold unless a selected substitution documents it.
        conditional = {}
        for row in eligible:
            if credit_issue(row, data.degree):
                uses = allocation.consumed[row.id]
                conditional[row.id] = self.enrollment.gate(uses, any_of=True) if uses else 0
        balance = earning | conditional

        support = defaultdict(list)
        relaxed = self.bound.used if self.bound else 0
        for minimum, include in [
            (39, lambda r: r.level >= 3000),
            (30, lambda r: r.instruction),
            (120, lambda r: True),
        ]:
            total = sum(r.credits * balance.get(r.id, 1) for r in eligible if include(r))
            if self.bound:
                # Treat all additional hours as upper division and resident. They
                # can never satisfy a named major or major-residence constraint.
                total += sum(self.bound.hours)
            model.add(total >= minimum)
            # Removing a given number of credits has the same effect on this
            # threshold for every option with that net gain.
            by_gain = {}
            for row in future:
                previous = earlier.get(data.identity(row))
                prior_hours = (
                    previous.credits
                    if previous and include(previous) and not credit_issue(previous, data.degree)
                    else 0
                )
                gain = row.credits - prior_hours if include(row) else 0
                if gain <= 0:
                    continue
                if gain not in by_gain:
                    needed = model.new_bool_var("graduation_hours")
                    model.add(total < minimum + gain).only_enforce_if(needed)
                    by_gain[gain] = needed
                counts = by_gain[gain]
                if row.id in conditional:
                    counts = self.enrollment.gate([counts, conditional[row.id]], any_of=False)
                support[row.id].append(counts)

        for opt in data.options:
            if opt.companion_only:
                # A previous pass cannot satisfy a same-term requirement. Do not start
                # a repeat simply to replace those hours in a degree slot.
                key = opt.row.id
                model.add(self.selected[key] <= sum(self.enrollment.support[key]) + relaxed)
                continue
            if not opt.residence_only:
                continue
            key = opt.row.id
            necessary = model.new_bool_var("major_residence")
            model.add(allocation.major_without(model, key) < 21).only_enforce_if(necessary)
            support[key].append(necessary)
            # Existing transfer credit already covers the academic requirement.
            model.add(
                self.selected[key] <= sum(support[key] + self.enrollment.support[key]) + relaxed
            )

        if prefs.minimum:
            # An active-term minimum can top up a necessary term, never start one.
            boundary = [model.new_int_var(0, len(data.options), "anchor_rank") for _ in self.loads]
            for i, load in enumerate(self.loads):
                anchors = []
                for opt in data.options:
                    row = opt.row
                    if i not in self.placements[row.id]:
                        continue
                    x = self.placements[row.id][i]
                    anchor = model.new_bool_var("term_anchor")
                    model.add(anchor <= x)
                    model.add(self.enrollment.rank[row.id] <= boundary[i]).only_enforce_if(anchor)
                    anchors.append(anchor)
                    needed = model.new_bool_var("load_support")
                    model.add(needed <= x)
                    model.add(load - row.credits < prefs.minimum).only_enforce_if(needed)
                    model.add(self.enrollment.rank[row.id] > boundary[i]).only_enforce_if(needed)
                    support[row.id].append(needed)
                model.add(sum(anchors) + relaxed >= self.active[i])

        committed = {
            o.code for o in data.options if o.fixed and prefs.satisfies_request(o.code, o.row.term)
        }
        for opt in data.options:
            row = opt.row
            if opt.fixed or (opt.code in prefs.requested and opt.code not in committed):
                continue
            if opt.code in prefs.pins:
                t = prefs.calendar.index(prefs.pins[opt.code])
                support[row.id].append(self.placements[row.id].get(t, 0))
            uses = allocation.consumed[row.id] + self.enrollment.support[row.id] + support[row.id]
            # In the relaxation a retained course may support a pooled course.
            model.add(self.selected[row.id] <= sum(uses) + relaxed)
        # Tight lower bound on remaining hours also improves proof on a full first-year record.
        model.add(sum(self.loads) >= 120 - sum(r.credits for r in data.earned))

    def _program_preferences(self):
        """Score only core choices involving new work. Earlier awards remain eligible."""
        new = {o.row.id for o in self.data.options if not o.fixed}
        penalties = []
        for match in self.allocation.matches.values():
            advice = match.rule.guidance
            if not advice or match.exempt:
                continue
            by_code = defaultdict(list)
            planned = []
            for c in match.choices:
                by_code[c.credit.code].append(c.take)
                if any(row.id in new for row in c.credit.inputs):
                    planned.append(c.take)
            if not planned:
                continue
            gate = self.enrollment.gate
            groups = [
                gate((gate(by_code[code], any_of=True) for code in group), any_of=False)
                for group in advice.groups
            ]
            short = self.model.new_bool_var("outside_recommendation")
            self.model.add(sum(groups) < advice.choose).only_enforce_if(short)
            self.model.add(sum(groups) >= advice.choose).only_enforce_if(~short)
            penalties.append(gate([short, gate(planned, any_of=True)], any_of=False))
        return sum(penalties)

    def _objectives(self):
        model = self.model
        prefs = self.request.settings
        section = self.sections
        self.peak = model.new_int_var(0, 30, "peak")
        model.add_max_equality(self.peak, self.loads)
        summer = sum(
            x for t, x in zip(prefs.calendar, self.active, strict=True) if t.startswith("Summer")
        )
        advice = self._program_preferences() if prefs.prefer_program else 0
        soft = sum(section.penalty) + section.travel + int(prefs.avoid_summer) * summer + advice
        earned = {a.key for a in self.data.earned}
        priorities = {
            "finish": self.finish,
            "enrolled_hours": sum(self.loads),
            "unlisted_sections": sum(section.unlisted),
            "preference_cost": soft,
            "peak": self.peak,
            "idle_minutes": section.gaps,
            "campus_days": section.campus_days,
            "campus_changes": section.changes,
            "uncertain_courses": sum(section.uncertain)
            + (sum(self.bound.uncertain) if self.bound else 0),
            "repeated_hours": sum(
                self.selected[o.row.id] * o.row.credits
                for o in self.data.options
                if not o.fixed and o.row.key in earned
            ),
        }
        if prefs.objective == "trips":
            # A section with no meeting data cannot prove a saving over a timed one.
            priorities["untimed_hours"] = sum(self.loads) - sum(section.known_hours)
        first = {
            "earliest": ["finish"],
            "balanced": ["peak"],
            "trips": ["untimed_hours", "campus_days", "campus_changes"],
        }[prefs.objective]
        self.objectives = {key: priorities[key] for key in dict.fromkeys([*first, *priorities])}
