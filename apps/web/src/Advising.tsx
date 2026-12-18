import { useMemo, useState } from "react";
import { CalendarDays, FileSpreadsheet, Printer } from "lucide-react";
import type { Inputs, Plan } from "./planModel";
import type { Schema } from "./profile";
import {
  assignmentsCsv,
  calendarEvents,
  calendarIcs,
  termAssignments,
} from "./share";
import "./advising.css";

type Props = {
  inputs: Inputs;
  plan: Plan;
  degree: Schema["Edition"];
  decisions?: string[];
};

function download(name: string, type: string, text: string) {
  const url = URL.createObjectURL(
    new Blob([text], { type: type + ";charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Downloads({ inputs, plan }: Pick<Props, "inputs" | "plan">) {
  const [workPlan, setWorkPlan] = useState<Plan>();
  const includeWork = workPlan === plan;
  const synthetic = inputs.snapshot?.synthetic || inputs.record.synthetic;
  const hasWork = plan.weeks?.some((w) => w.fixed.length || w.shifts.length);
  const { events, skipped } = useMemo(
    () => calendarEvents(plan.weeks ?? [], inputs.settings.travel, includeWork),
    [plan.weeks, inputs.settings.travel, includeWork],
  );
  return (
    <div className="advising-downloads">
      <div className="actions">
        <button
          type="button"
          className="primary"
          onClick={() => window.print()}
        >
          <Printer size={16} aria-hidden /> Print / save PDF
        </button>
        <button
          type="button"
          className="line-btn"
          disabled={!plan.assignments?.length}
          onClick={() =>
            download(
              "gradgraph-terms.csv",
              "text/csv",
              assignmentsCsv(
                plan,
                inputs.snapshot?.synthetic,
                inputs.record.synthetic,
              ),
            )
          }
        >
          <FileSpreadsheet size={16} aria-hidden /> Download CSV
        </button>
        <button
          type="button"
          className="line-btn"
          disabled={!events.length}
          onClick={() =>
            download(
              "gradgraph-calendar.ics",
              "text/calendar",
              calendarIcs(events, synthetic),
            )
          }
        >
          <CalendarDays size={16} aria-hidden /> Download calendar (.ics)
        </button>
        {hasWork && (
          <label>
            <input
              type="checkbox"
              checked={includeWork}
              onChange={(e) => setWorkPlan(e.target.checked ? plan : undefined)}
            />
            Include work and proposed shifts without labels or locations
          </label>
        )}
      </div>
      <small role="status">
        {events.length
          ? `${events.length} calendar events in Eastern time.`
          : "No known meetings to export."}{" "}
        The calendar skips asynchronous sections and sections with incomplete
        times or locations.
        {skipped > 0 &&
          ` Skipped ${skipped} events in the daylight saving time gap.`}
      </small>
    </div>
  );
}

function Questions({ inputs, plan, degree }: Props) {
  const { record } = inputs;
  const rules = plan.assignments
    ?.filter(
      (a) =>
        a.attempt.origin !== "transfer" && a.enrollment.coverage !== "current",
    )
    .map((a) => a.attempt.course);
  const transfers = record.attempts.filter(
    (a) => a.origin === "transfer" && a.status !== "completed",
  );
  const checks = plan.checks?.filter(
    (c) =>
      c.state !== "met" &&
      c.id !== "graduation_steps" &&
      !/gpa|grade/.test(c.id),
  );
  const review = degree.review_leads?.filter(
    (lead) =>
      record.attempts.some((a) => lead.courses.includes(a.course)) &&
      plan.audit?.progress.some(
        (p) =>
          p.rule.id === lead.rule &&
          (p.state === "review" || p.state === "unmet"),
      ),
  );
  return (
    <>
      <h3>Questions for advising</h3>
      <ul>
        {plan.audit?.guidance?.map((note) => (
          <li key={note.rule_id}>
            Do my core choices of {note.courses.join(", ")} fit the BSCS
            recommendations? {note.text}
          </li>
        ))}
        {transfers.map((a) => (
          <li key={a.id}>
            Will {a.course} transfer from {a.term} in time to count toward this
            plan?
          </li>
        ))}
        {!!rules?.length && (
          <li>
            Which current registration rules apply to{" "}
            {[...new Set(rules)].join(", ")}?
          </li>
        )}
        {plan.finish && plan.loads?.[plan.finish] === 0 && (
          <li>
            Will the documented degree decision apply in {plan.finish} without
            enrolling in another class?
          </li>
        )}
        {!!plan.travel_review_terms?.length && (
          <li>
            How much travel time should I allow for shifts with unconfirmed
            locations in {plan.travel_review_terms.join(", ")}?
          </li>
        )}
        {plan.weeks
          ?.filter((w) => w.travel_shortfall > 0)
          .map((w) => (
            <li key={w.term}>
              Can I adjust {w.term} to allow {w.travel_shortfall} more minutes
              of travel?
            </li>
          ))}
        {record.approvals
          .filter((a) => a.status !== "documented")
          .map((a, i) => (
            <li key={i}>
              {a.status === "hypothetical" ? "Hypothetical" : "Pending"}{" "}
              {a.kind} approval.{" "}
              {a.substitutes_for.length
                ? `Can I use ${a.courses.join(", ")} in place of ${a.substitutes_for.join(", ")}?`
                : `What documentation do I need${a.courses.length ? " for " + a.courses.join(", ") : ""}?`}
            </li>
          ))}
        {plan.k_credit?.map((question) => {
          const planned = question.targets.filter((code) =>
            plan.assignments?.some((a) => a.attempt.course === code),
          );
          return planned.length ? (
            <li key={question.course}>
              Could {question.course} qualify me for{" "}
              <a href={question.source.url} target="_blank" rel="noreferrer">
                K credit for {planned.join(", ")}
              </a>{" "}
              before I register?
            </li>
          ) : null;
        })}
        {review?.map((lead) => (
          <li key={lead.question}>{lead.question}</li>
        ))}
        {!!checks?.length && (
          <li>
            How can I resolve these graduation checks?{" "}
            {checks.map((c) => c.title).join(", ")}.
          </li>
        )}
        <li>
          Does Degree Works confirm this catalog and the proposed credit
          allocations? When should I file for graduation?
        </li>
      </ul>
    </>
  );
}

function Sources({ inputs, plan, degree }: Props) {
  const forecast = plan.assignments?.find(
    (a) => a.offering.source === "KSU course forecast",
  );
  const registration = new Set(
    plan.assignments?.flatMap(({ enrollment: { source } }) =>
      source
        ? [
            source.edition +
              (source.retrieved_at
                ? " · " + source.retrieved_at.slice(0, 10)
                : ""),
          ]
        : [],
    ),
  );
  return (
    <>
      <h3>Sources and data dates</h3>
      <ul className="advising-sources">
        {degree.sources
          .filter(
            (s) =>
              s.source_id.startsWith("degree.") ||
              s.source_id.startsWith("core."),
          )
          .map((s) => (
            <li key={s.source_id}>
              <a href={s.url}>
                {s.source_id.startsWith("degree.") ? "KSU program" : "Core"}{" "}
                {s.edition}
              </a>
              {s.retrieved_at && " · " + s.retrieved_at.slice(0, 10)}
            </li>
          ))}
        {!!registration.size && (
          <li>Registration rules · {[...registration].join(", ")}</li>
        )}
        {forecast && (
          <li>
            <a href="https://campus.kennesaw.edu/current-students/academics/academic-advising/resources/course-forecasts-1.php">
              KSU course forecast
            </a>{" "}
            · {forecast.offering.snapshot_date}
          </li>
        )}
        {inputs.snapshot && (
          <li>
            {inputs.snapshot.synthetic ? "Synthetic" : "Imported"} sections ·{" "}
            {inputs.snapshot.snapshot_date}
          </li>
        )}
      </ul>
      <small>
        GradGraph is an independent planner. KSU determines eligibility,
        registration and graduation.
      </small>
    </>
  );
}

export function Advising({ inputs, plan, degree, decisions }: Props) {
  const rows = termAssignments(plan);
  const terms = new Set(rows.map((row) => row.term));
  const branch = inputs.record.branch;
  return (
    <section className="panel advising" aria-label="Advising and downloads">
      <Downloads inputs={inputs} plan={plan} />
      <article className="advising-sheet" aria-labelledby="advising-title">
        <div className="eyebrow">GradGraph · Advising summary</div>
        <h2 id="advising-title">
          {plan.finish
            ? "Target finish · " + plan.finish
            : "Coursework covered"}
        </h2>
        <p>
          {degree.program} ·{" "}
          {branch === "general" ? "General electives" : branch.toUpperCase()} ·{" "}
          {degree.year} catalog · {plan.label}
        </p>
        {inputs.record.synthetic && (
          <strong className="delta">Synthetic record. </strong>
        )}
        {inputs.snapshot?.synthetic && (
          <strong className="delta">
            Synthetic sections for demonstration only.
          </strong>
        )}
        {rows.length ? (
          <>
            <h3>Proposed courses</h3>
            <dl>
              {[...terms].map((term) => (
                <div key={term}>
                  <dt>
                    {term}{" "}
                    {plan.loads && <span>· {plan.loads[term]} credits</span>}
                  </dt>
                  <dd>
                    {rows
                      .filter((row) => row.term === term)
                      .map((row, i) => (
                        <span key={i}>
                          <b>{row.course}</b> · {row.credits} cr ·{" "}
                          {row.crn
                            ? `CRN ${row.crn} · ${row.seats} · ${row.timing}`
                            : row.offering}
                        </span>
                      ))}
                  </dd>
                </div>
              ))}
            </dl>
            <p>
              Confirm seats and permissions. Courses without a CRN or marked TBA
              need a schedule check against work and travel.
            </p>
          </>
        ) : (
          <p>No additional courses proposed.</p>
        )}
        {rows.length > 0 && (
          <>
            <h3>Critical timing decisions</h3>
            {decisions?.length ? (
              <ul>
                {decisions.map((d) => (
                  <li key={d}>{d}</li>
                ))}
              </ul>
            ) : (
              <p>No measured timing changes to share.</p>
            )}
          </>
        )}
        <Questions inputs={inputs} plan={plan} degree={degree} />
        <Sources inputs={inputs} plan={plan} degree={degree} />
      </article>
    </section>
  );
}
