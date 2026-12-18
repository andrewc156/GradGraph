import Papa from "papaparse";
import type { Plan } from "./planModel";
import type { Schema } from "./profile";
import { calendarWeeks, timingKnown } from "./weekModel";

type Schedule = Pick<Plan, "assignments" | "weeks">;

export function termAssignments({ assignments = [], weeks = [] }: Schedule) {
  return assignments.map(({ attempt, title, crn, requirements, offering }) => {
    const { term, course, credits } = attempt;
    const section = weeks
      .find((w) => w.term === term)
      ?.sections.find((s) => s.crn === crn);
    const timing = !section
      ? "No verified section"
      : !timingKnown(section)
        ? "Time or location TBA"
        : section.delivery === "asynchronous"
          ? "Asynchronous"
          : "Timed";
    return {
      term,
      course,
      title,
      credits,
      requirements: requirements.join(", "),
      crn: crn ?? "",
      offering:
        attempt.origin === "transfer"
          ? "Conditional transfer credit"
          : offering.state.replace("_", " "),
      snapshot: offering.snapshot_date ?? "",
      seats: section?.status ?? "",
      timing,
    };
  });
}

export function assignmentsCsv(
  plan: Schedule,
  syntheticSections = false,
  syntheticRecord = false,
) {
  const rows = termAssignments(plan);
  for (const row of rows) {
    if (row.crn && syntheticSections) row.offering += " (synthetic)";
    if (syntheticRecord) row.offering += " · Synthetic record";
  }
  return (
    "\uFEFF" +
    Papa.unparse(rows, {
      escapeFormulae: /^[\s\p{Cf}\p{Cc}]*[=+@\-＝＋＠－\t\r\n]/u,
      quotes: true,
    }) +
    "\r\n"
  );
}

const eastern = new Intl.DateTimeFormat("en-GB", {
  timeZone: "America/New_York",
  hourCycle: "h23",
  hour: "2-digit",
  minute: "2-digit",
});

function timestamp(date: Date) {
  return date.toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
}

function instant(date: string, minutes: number) {
  const wall = Date.parse(date) + minutes * 60_000;
  const clock = new Date(wall).toISOString().slice(11, 16);
  // Try daylight time first for repeated clocks. A spring gap has no match.
  for (const offset of [4, 5]) {
    const utc = new Date(wall + offset * 3_600_000);
    if (eastern.format(utc) === clock) return timestamp(utc);
  }
}

type CalendarEvent = {
  uid: string;
  start: string;
  end: string;
  summary: string;
  location?: string;
};

export function calendarEvents(
  weeks: Schema["Week"][],
  travel: Schema["Travel"],
  includeWork = false,
) {
  const events: CalendarEvent[] = [];
  let skipped = 0;
  for (const week of weeks) {
    const sections = week.sections.filter(timingKnown);
    const byMeeting = new Map(
      sections.flatMap((s) => (s.meetings ?? []).map((m) => [m, s] as const)),
    );
    const schedule = calendarWeeks({ ...week, sections }, travel);
    for (const { date, blocks } of schedule.flatMap((w) => w.days)) {
      for (const { kind, meeting } of blocks) {
        if (kind !== "class" && !includeWork) continue;
        const start = instant(date, meeting.start);
        const end = instant(date, meeting.end);
        if (!start || !end) {
          skipped++;
          continue;
        }
        const section = kind === "class" ? byMeeting.get(meeting) : undefined;
        const summary = section
          ? section.course + " · CRN " + section.crn
          : kind === "fixed"
            ? "Work"
            : "Proposed shift";
        const key = [week.term, kind, section?.crn, date, meeting.start].join(
          "/",
        );
        events.push({
          uid: encodeURIComponent(key) + "@gradgraph.local",
          start,
          end,
          summary,
          location: section && meeting.campus,
        });
      }
    }
  }
  return { events, skipped };
}

function calendarText(value: string) {
  return value
    .replace(/[\\;,]/g, "\\$&")
    .replace(/\r\n?|\n/g, "\\n")
    .replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "");
}

const encoder = new TextEncoder();
function foldLine(line: string) {
  if (encoder.encode(line).length <= 75) return line;
  let folded = "";
  let bytes = 0;
  for (const char of line) {
    const size = encoder.encode(char).length;
    if (bytes + size > 75) {
      folded += "\r\n ";
      bytes = 1;
    }
    folded += char;
    bytes += size;
  }
  return folded;
}

export function calendarIcs(events: CalendarEvent[], synthetic = false) {
  const stamp = timestamp(new Date());
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//GradGraph//Degree plan//EN",
    "X-WR-TIMEZONE:America/New_York",
  ];
  for (const event of events) {
    lines.push(
      "BEGIN:VEVENT",
      "UID:" + event.uid,
      "DTSTAMP:" + stamp,
      "DTSTART:" + event.start,
      "DTEND:" + event.end,
      "CLASS:PRIVATE",
      "STATUS:TENTATIVE",
      "SUMMARY:" + (synthetic ? "Demo · " : "") + calendarText(event.summary),
    );
    if (event.location) lines.push("LOCATION:" + calendarText(event.location));
    lines.push("END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  return lines.map(foldLine).join("\r\n") + "\r\n";
}
