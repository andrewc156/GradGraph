import { useMemo, useState } from "react";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import type { Schema } from "./profile";
import { settingsSchema, type Settings } from "./settings";
import {
  calendarWeeks,
  lockSection,
  releaseSection,
  timingKnown,
} from "./weekModel";
import "./week.css";

type Props = {
  plan: Schema["PlanResult"];
  settings: Settings;
  snapshot: Schema["SectionSnapshot"] | null;
  onChange?: (settings: Settings) => void;
};
type Section = Schema["Section"];
type Week = Schema["Week"];
const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const dateLabel = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});
const formats = {
  in_person: "In person",
  hybrid: "Hybrid",
  synchronous: "Live online",
  asynchronous: "Asynchronous",
  online: "Online, time unspecified",
  unknown: "Unknown format",
};
const seats = {
  open: "Open",
  waitlisted: "Waitlisted · conditional",
  permission: "Permission only",
  unknown: "Seat status unknown",
  closed: "Closed",
  full: "Full",
  canceled: "Canceled",
};

function clock(minutes: number) {
  return [Math.floor(minutes / 60), minutes % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}

function times({ start, end }: Pick<Schema["Meeting"], "start" | "end">) {
  return clock(start) + " to " + clock(end);
}

function Pattern({ meeting }: { meeting: Schema["Meeting"] }) {
  return (
    <div>
      {meeting.days.map((d) => weekdays[d]).join(", ")} · {times(meeting)} ·{" "}
      {meeting.campus}
      <br />
      {meeting.first} to {meeting.last}
      {!!meeting.exceptions?.length && (
        <div>Exceptions · {meeting.exceptions.join(", ")}</div>
      )}
    </div>
  );
}

function Calendar({
  week,
  horizon,
  travel,
}: {
  week: Week;
  horizon: Week[];
  travel: Settings["travel"];
}) {
  const weeks = useMemo(
    () => calendarWeeks(week, travel, horizon),
    [week, travel, horizon],
  );
  const [monday, setMonday] = useState("");
  const current =
    weeks.find((w) => w.monday === monday) ??
    weeks.find((w) => w.days.some((d) => d.blocks.length));
  if (!current) return <p>No dated meetings or shifts in {week.term}.</p>;
  const index = weeks.indexOf(current);
  const { days, changes, gaps, shortfall } = current;
  const boundaries = days.flatMap((d) =>
    d.blocks.flatMap(({ meeting }) => [meeting.start, meeting.end]),
  );
  const ticks = [...new Set(boundaries)].sort((a, b) => a - b);
  return (
    <>
      <div className="actions week-picker">
        <button
          type="button"
          className="line-btn"
          aria-label="Previous week"
          disabled={!index}
          onClick={() => setMonday(weeks[index - 1].monday)}
        >
          <ChevronLeft size={16} />
        </button>
        <label>
          Week of
          <select
            value={current.monday}
            onChange={(e) => setMonday(e.target.value)}
          >
            {weeks.map((w) => (
              <option key={w.monday} value={w.monday}>
                {dateLabel.format(new Date(w.monday))}
                {w.shortfall > 0 && " · Travel warning"}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="line-btn"
          aria-label="Next week"
          disabled={index === weeks.length - 1}
          onClick={() => setMonday(weeks[index + 1].monday)}
        >
          <ChevronRight size={16} />
        </button>
        <small>Eastern time · America/New_York</small>
      </div>
      {!ticks.length ? (
        <p role="status">No meetings or shifts this week.</p>
      ) : (
        <>
          <div className="week-summary" role="status">
            <span>
              {changes} campus {changes === 1 ? "change" : "changes"}
            </span>
            <span>{gaps} min in gaps</span>
            {shortfall > 0 && (
              <strong className="delta">Travel short by {shortfall} min</strong>
            )}
          </div>
          <div className="week-calendar" aria-hidden="true">
            {days.map(({ date, blocks }, i) => (
              <div className="week-column" key={date}>
                <b style={{ gridColumn: i + 1, gridRow: 1 }}>
                  {weekdays[i]} {Number(date.slice(-2))}
                </b>
                {blocks.map(({ meeting, kind, label }) => (
                  <div
                    className={"week-block " + kind}
                    key={meeting.start}
                    style={{
                      gridColumn: i + 1,
                      gridRowStart: ticks.indexOf(meeting.start) + 2,
                      gridRowEnd: ticks.indexOf(meeting.end) + 2,
                    }}
                  >
                    <strong>
                      {kind === "fixed" && "Work · "}
                      {label}
                    </strong>
                    <div>{times(meeting)}</div>
                    {meeting.campus}
                  </div>
                ))}
              </div>
            ))}
          </div>
          {days.map(({ date, transitions }, i) =>
            transitions.map((t, j) => (
              <div className="week-travel" key={date + j}>
                <b>
                  {weekdays[i]} ·{" "}
                  {t.from === t.to
                    ? t.to + " transition"
                    : t.from + " to " + t.to}
                </b>
                <span>
                  {t.start === t.end ? "No gap" : times(t)} · {t.end - t.start}{" "}
                  min available · {t.required} min{" "}
                  {travel.hard ? "required" : "preferred"}
                </span>
                {t.shortfall > 0 && (
                  <strong className="delta">{t.shortfall} min short</strong>
                )}
              </div>
            )),
          )}
          <details className="week-agenda">
            <summary>
              Agenda for the week of{" "}
              {dateLabel.format(new Date(current.monday))}
            </summary>
            {days.map(
              ({ date, blocks }, i) =>
                blocks.length > 0 && (
                  <div key={date}>
                    <b>
                      {weekdays[i]}, {dateLabel.format(new Date(date))}
                    </b>
                    {blocks.map(({ meeting, label, kind }) => (
                      <div key={meeting.start}>
                        {times(meeting)} · {kind === "fixed" && "Fixed work · "}
                        {label} · {meeting.campus}
                      </div>
                    ))}
                  </div>
                ),
            )}
          </details>
        </>
      )}
    </>
  );
}

function SectionInfo({ section }: { section: Section }) {
  return (
    <>
      <div>
        <span
          className={
            "tag " + (section.status === "open" ? "verified" : "delta")
          }
        >
          {seats[section.status]}
        </span>{" "}
        {formats[section.delivery]} {section.part_of_term} {section.topic}
      </div>
      {section.campus_restriction && (
        <div>
          {section.campus_restriction === "main"
            ? "Excludes Online Learners"
            : "Online Learners only"}
        </div>
      )}
      {section.permission && <strong>Permission required</strong>}
      {section.delivery === "asynchronous" && (
        <div>Set aside time for coursework. No scheduled meetings.</div>
      )}
      {!timingKnown(section) && (
        <div className="delta">
          {section.arranged && "Arranged component. "}Time or location TBA.
          Check for conflicts.
        </div>
      )}
      {section.meetings?.map((meeting, i) => (
        <Pattern key={i} meeting={meeting} />
      ))}
      {Object.entries(section.links ?? {}).map(([course, crns]) => (
        <div key={course}>
          Linked to {course} · CRN {crns.join(", ")}
        </div>
      ))}
    </>
  );
}

function lockIssue(section: Section, settings: Settings) {
  if (
    section.campus_restriction === "online_learner" &&
    !settings.online_learner
  )
    return "KSU Online Learner status is required for this section.";
  if (settings.online_learner) {
    if (section.campus_restriction === "main")
      return "This section excludes Online Learners.";
    if (
      ["hybrid", "in_person"].includes(section.delivery) ||
      section.meetings?.some((m) => !["Online", "TBA"].includes(m.campus)) ||
      (section.delivery === "unknown" && !settings.allow_unknown)
    )
      return "Online Learners need a fully online section.";
  }
  if (["closed", "canceled", "full"].includes(section.status))
    return "This section is unavailable.";
  if (
    settings.strict_terms.includes(section.term) &&
    (section.status !== "open" || !timingKnown(section))
  )
    return "This term requires an open section with confirmed times and locations.";
  if (section.status === "waitlisted" && !settings.waitlist)
    return "Allow waitlists in plan settings to choose this section.";
  const result = settingsSchema.safeParse(settings);
  if (!result.success) return result.error.issues[0].message;
}

function SectionChoice({
  section,
  snapshot,
  settings,
  onChange,
}: Omit<Props, "plan"> & { section: Section }) {
  const { course, term, crn } = section;
  const [choice, setChoice] = useState(crn);
  const options =
    snapshot?.sections?.filter(
      (s) =>
        s.course === course &&
        s.term === term &&
        (s.topic ?? "").toLowerCase() === (section.topic ?? "").toLowerCase(),
    ) ?? [];
  const selected = options.find((s) => s.crn === choice) ?? section;
  const locked = settings.section_locks[course];
  const thisSectionLocked = settings.pins[course] === term && locked === crn;
  const next = lockSection(settings, selected);
  const issue = lockIssue(selected, next);
  return (
    <div className="week-entry">
      <div className="week-info">
        <h3>
          {course} · CRN {crn}{" "}
          {thisSectionLocked && <span className="tag">Locked</span>}
        </h3>
        <SectionInfo section={section} />
      </div>
      {onChange && options.length > 0 && (
        <div className="week-info">
          <label>
            CRN for {course}
            {section.topic && " · " + section.topic}
            <select
              value={selected.crn}
              onChange={(e) => setChoice(e.target.value)}
            >
              {options.map((s) => (
                <option key={s.crn} value={s.crn}>
                  {s.crn} · {seats[s.status]}
                  {!timingKnown(s) && " · TBA"}
                </option>
              ))}
            </select>
          </label>
          {selected.crn !== crn && <SectionInfo section={selected} />}
          {issue && <small>{issue}</small>}
          {!issue &&
            (selected.crn !== locked || settings.pins[course] !== term) && (
              <>
                <small>
                  Pins {course} to {term}.{" "}
                  {locked &&
                    !thisSectionLocked &&
                    "This replaces the lock on " +
                      locked +
                      " in " +
                      settings.pins[course] +
                      "."}
                </small>
                <button
                  type="button"
                  className="dark-btn"
                  onClick={() => onChange(next)}
                >
                  {locked ? "Change lock to" : "Lock"} {selected.crn} and
                  recompute
                </button>
              </>
            )}
          {thisSectionLocked && (
            <>
              <button
                type="button"
                className="line-btn"
                onClick={() => onChange(releaseSection(settings, course))}
              >
                Release {locked} and recompute
              </button>
              <small>Keeps the {term} pin.</small>
            </>
          )}
        </div>
      )}
    </div>
  );
}

export function WeekView({ plan, settings, snapshot, onChange }: Props) {
  const [term, setTerm] = useState("");
  const weeks = plan.weeks ?? [];
  const week = weeks.find((w) => w.term === term) ?? weeks[0];
  if (!week) return <p className="panel">No terms in this plan.</p>;
  const missing =
    plan.assignments?.filter((a) => a.attempt.term === week.term && !a.crn) ??
    [];
  const incomplete = week.sections.filter((s) => !timingKnown(s));
  const waitlisted = week.sections.filter((s) => s.status === "waitlisted");
  return (
    <section className="panel week-view">
      <div className="week-header">
        <h2>
          <CalendarDays /> Weekly schedule
        </h2>
        <label>
          Term
          <select value={week.term} onChange={(e) => setTerm(e.target.value)}>
            {weeks.map((w) => (
              <option key={w.term}>{w.term}</option>
            ))}
          </select>
        </label>
      </div>
      {waitlisted.length > 0 && (
        <div className="notice">
          Conditional plan. Waitlisted for{" "}
          {waitlisted.map((s) => s.course).join(", ")}.
        </div>
      )}
      {week.travel_shortfall > 0 && (
        <div className="notice">
          This term is short by {week.travel_shortfall} min of preferred travel
          time. Check weeks marked with a travel warning.
        </div>
      )}
      {plan.travel_review_terms?.includes(week.term) && (
        <div className="notice">
          A work location is unconfirmed. The shift blocks time, but you still
          need to check travel to and from it.
        </div>
      )}
      {(missing.length > 0 || incomplete.length > 0) && (
        <div className="notice">
          <b>Partial schedule. Check these courses against work and travel.</b>
          {missing.map(({ attempt, offering }) => (
            <div key={attempt.id}>
              {attempt.course}
              {attempt.topic && " · " + attempt.topic} ·{" "}
              {attempt.origin === "transfer"
                ? "Transfer · Check outside schedule"
                : offering.state.replace("_", " ") + " · No verified section"}
            </div>
          ))}
          {incomplete.map((s) => (
            <div key={s.crn}>
              {s.course}
              {s.topic && " · " + s.topic} · Time or location TBA
            </div>
          ))}
        </div>
      )}
      <Calendar
        key={week.term}
        week={week}
        horizon={weeks}
        travel={settings.travel}
      />
      {week.sections.length > 0 && (
        <>
          <h2>Sections</h2>
          {snapshot && (
            <small>
              {snapshot.synthetic && "Synthetic data · "}
              {snapshot.source} · {snapshot.snapshot_date}. Seats can change.
            </small>
          )}
          {week.sections.map((section) => (
            <SectionChoice
              key={week.term + section.crn}
              section={section}
              settings={settings}
              snapshot={snapshot}
              onChange={onChange}
            />
          ))}
        </>
      )}
      {(week.fixed.length > 0 || week.shifts.length > 0) && (
        <>
          <h2>Work</h2>
          {week.fixed.map((job, i) => (
            <div className="week-entry" key={i}>
              <h3>{job.label} · Fixed</h3>
              <Pattern meeting={job.meeting} />
            </div>
          ))}
          {week.shifts.map((meeting, i) => (
            <div className="week-entry" key={i}>
              <h3>Proposed shift</h3>
              <Pattern meeting={meeting} />
            </div>
          ))}
        </>
      )}
    </section>
  );
}
