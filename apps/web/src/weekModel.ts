import type { Schema } from "./profile";
import type { Settings } from "./settings";

type Meeting = Schema["Meeting"];
type Section = Schema["Section"];
type Block = {
  meeting: Meeting;
  label: string;
  kind: "class" | "fixed" | "shift";
};
type Campus = Extract<Meeting["campus"], "Kennesaw" | "Marietta">;
type Transition = {
  from: Campus;
  to: Campus;
  start: number;
  end: number;
  required: number;
  shortfall: number;
};

export function timingKnown(section: Section) {
  const { delivery, meetings = [], arranged } = section;
  if (delivery === "asynchronous") return true;
  return (
    delivery !== "online" &&
    delivery !== "unknown" &&
    !arranged &&
    meetings.length > 0 &&
    meetings.every((m) => m.campus !== "Other" && m.campus !== "TBA") &&
    (delivery === "synchronous" || meetings.some((m) => m.campus !== "Online"))
  );
}

export function lockSection(
  settings: Settings,
  { course, term, crn }: Section,
): Settings {
  return {
    ...settings,
    pins: { ...settings.pins, [course]: term },
    section_locks: { ...settings.section_locks, [course]: crn },
  };
}

export function releaseSection(settings: Settings, course: string): Settings {
  const section_locks = { ...settings.section_locks };
  delete section_locks[course];
  return { ...settings, section_locks };
}

function daySchedule(
  date: string,
  blocks: Block[],
  travel: Settings["travel"],
) {
  const transitions: Transition[] = [];
  let from: Campus | undefined;
  let gaps = 0;
  let start = 0;
  let end = 0;
  for (const [i, { meeting }] of blocks.entries()) {
    if (i > 0) {
      const previous = blocks[i - 1].meeting;
      const gap = meeting.start - previous.end;
      gaps += gap;
      // Online meetings split the commute. Only one uninterrupted window counts.
      if (gap > end - start) {
        start = previous.end;
        end = meeting.start;
      }
    }
    const to = meeting.campus;
    if (to !== "Marietta" && to !== "Kennesaw") continue;
    if (from) {
      const required = from === to ? travel.local : travel.between;
      transitions.push({
        from,
        to,
        start,
        end,
        required,
        shortfall: Math.max(0, required - (end - start)),
      });
    }
    from = to;
    start = end = meeting.end;
  }
  return { date, blocks, transitions, gaps };
}

const day = 86400000;
function isoDate(time: number) {
  return new Date(time).toISOString().slice(0, 10);
}

function commitments(week: Schema["Week"]) {
  const blocks: Block[] = [];
  for (const section of week.sections)
    for (const meeting of section.meetings ?? [])
      blocks.push({
        kind: "class",
        label: section.topic
          ? section.course + " · " + section.topic
          : section.course,
        meeting,
      });
  for (const { label, meeting } of week.fixed)
    blocks.push({ kind: "fixed", label, meeting });
  for (const meeting of week.shifts)
    blocks.push({ kind: "shift", label: "Proposed shift", meeting });
  return blocks;
}

export function calendarWeeks(
  week: Schema["Week"],
  travel: Settings["travel"],
  horizon: Schema["Week"][] = [],
) {
  const blocks = commitments(week);
  if (!blocks.length) return [];

  // UTC is a date counter. Meeting minutes stay on the New York wall clock.
  const first = Math.min(
    ...blocks.map(({ meeting }) => Date.parse(meeting.first)),
  );
  const last = Math.max(
    ...blocks.map(({ meeting }) => Date.parse(meeting.last)),
  );
  const offset = (new Date(first).getUTCDay() + 6) % 7;
  const start = first - offset * day;
  const end = last + ((7 - new Date(last).getUTCDay()) % 7) * day;
  for (const other of horizon) {
    if (other.term === week.term) continue;
    for (const block of commitments(other)) {
      if (
        Date.parse(block.meeting.first) <= end &&
        Date.parse(block.meeting.last) >= start
      ) {
        blocks.push({ ...block, label: block.label + " · " + other.term });
      }
    }
  }
  blocks.sort((a, b) => a.meeting.start - b.meeting.start);
  const weeks = [];
  for (let time = start; time <= last; time += 7 * day) {
    const days = Array.from({ length: 7 }, (_, weekday) => {
      const date = isoDate(time + weekday * day);
      const active = blocks.filter(
        ({ meeting: m }) =>
          date >= m.first &&
          date <= m.last &&
          m.days.includes(weekday) &&
          !m.exceptions?.includes(date),
      );
      return daySchedule(date, active, travel);
    });
    const transitions = days.flatMap((d) => d.transitions);
    weeks.push({
      monday: days[0].date,
      days,
      changes: transitions.filter((t) => t.from !== t.to).length,
      gaps: days.reduce((sum, d) => sum + d.gaps, 0),
      shortfall: transitions.reduce((sum, t) => sum + t.shortfall, 0),
    });
  }
  return weeks;
}
