import { useState } from "react";
import { ArrowRight, CalendarDays, Columns2, Info } from "lucide-react";
import { useApi } from "./client";
import type { Profile, Schema } from "./profile";
import {
  academicYear,
  attendance,
  attendedYears,
  type Timeline,
} from "./timeline";
import { useCalculation } from "./useCalculation";
import type { Inputs } from "./planModel";
import "./compare.css";

interface Props {
  inputs: Inputs;
  profile: Profile;
  timeline: Timeline;
  onTimeline: (value: Timeline) => void;
  catalogs: Schema["CatalogSummary"][];
}

function Attendance({ profile, timeline, onTimeline, catalogs }: Props) {
  const [exception, setException] = useState(profile.year);
  const known = catalogs.map((c) => c.year);
  const until = Number(academicYear(profile.as_of).slice(0, 4));
  const reported = attendedYears(timeline, profile.as_of);
  const fromRecord = attendance(profile).filter((y) => !reported.has(y));
  const years = [
    ...new Set([
      ...reported,
      ...Array.from(
        { length: Math.max(0, until - 2015) },
        (_, i) => 2016 + i + "-" + (2017 + i),
      ),
    ]),
  ].sort();
  const update = (next: Partial<Timeline>) =>
    onTimeline({ ...timeline, ...next });
  return (
    <section className="panel attendance">
      <h2>
        <CalendarDays />
        Enrollment history
      </h2>
      <p>
        Check each academic year with at least one term at KSU. Count fall, then
        spring and summer. A single summer term counts. Verify withdrawals and
        audits before marking your history complete.
      </p>
      <fieldset>
        <legend>Years attended through {profile.as_of}</legend>
        <div className="enrolled-years">
          {years.map((year) => (
            <label key={year}>
              <input
                type="checkbox"
                checked={reported.has(year)}
                onChange={(e) =>
                  update({
                    attended: e.target.checked
                      ? [...timeline.attended, year]
                      : timeline.attended.filter(
                          (x) => academicYear(x) !== year,
                        ),
                  })
                }
              />
              {year}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="actions">
        <button
          className="line-btn"
          onClick={() =>
            update({
              attended: [...timeline.attended, ...fromRecord],
              complete: false,
            })
          }
          disabled={!fromRecord.length}
        >
          Add years from record
        </button>
        <label>
          <input
            type="checkbox"
            checked={timeline.complete}
            onChange={(e) => update({ complete: e.target.checked })}
          />
          My enrollment history is complete
        </label>
      </div>
      <details>
        <summary>Major changes, readmission and exceptions</summary>
        <div className="timeline-events">
          {(["major_change", "readmission", "reinstatement"] as const).map(
            (key, i) => (
              <label className="stack" key={key}>
                {["Latest major change", "Readmission", "Reinstatement"][i]}
                <select
                  value={timeline[key] ?? ""}
                  onChange={(e) => update({ [key]: e.target.value || null })}
                >
                  <option value="">None reported</option>
                  {timeline[key] && !years.includes(timeline[key]) && (
                    <option value={timeline[key]}>{timeline[key]}</option>
                  )}
                  {years.map((y) => (
                    <option key={y}>{y}</option>
                  ))}
                </select>
              </label>
            ),
          )}
          <label className="stack">
            BSCS program status
            <select
              value={
                timeline.terminated === null
                  ? "unknown"
                  : timeline.terminated
                    ? "ended"
                    : "active"
              }
              onChange={(e) =>
                update({
                  terminated:
                    e.target.value === "unknown"
                      ? null
                      : e.target.value === "ended",
                })
              }
            >
              <option value="active">Active</option>
              <option value="unknown">Unknown</option>
              <option value="ended">Terminated</option>
            </select>
          </label>
          <label className="stack">
            Exception for
            <select
              value={exception}
              onChange={(e) => setException(e.target.value)}
            >
              {known.map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          <label className="stack">
            Exception evidence
            <input
              maxLength={300}
              value={timeline.exceptions[exception] ?? ""}
              placeholder="No names or IDs"
              onChange={(e) => {
                const exceptions = { ...timeline.exceptions };
                if (e.target.value) exceptions[exception] = e.target.value;
                else delete exceptions[exception];
                update({ exceptions });
              }}
            />
          </label>
        </div>
        <p>
          Three consecutive terms away, including summer, can require
          readmission under{" "}
          <a
            href="https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270"
            target="_blank"
            rel="noreferrer"
          >
            registration §2.2
          </a>
          . Record any return date above, even if you attended every academic
          year. A prior catalog can be compared even if you cannot elect it.
        </p>
      </details>
    </section>
  );
}

function Row({
  row,
  select,
}: {
  row: Schema["ComparisonRow"];
  select: () => void;
}) {
  const { year, label, reasons } = row.eligibility;
  const missing = row.unresolved ?? [];
  const questions = row.questions ?? [];
  const gaps = Object.entries(row.coverage)
    .filter(([, status]) => status === "partial")
    .map(([name]) => name);
  return (
    <tr className={label === "Current record" ? "on-record" : undefined}>
      <th scope="row">
        <button
          className="plain"
          onClick={select}
          aria-label={"Compare " + year + " with record"}
        >
          {year}
        </button>
        {row.alternate && <small>General alternative</small>}
      </th>
      <td>
        {label}
        <small>
          {gaps.length ? "Partial · " + gaps.join(", ") : row.evidence}
        </small>
      </td>
      <td>
        {row.applied ?? "—"}
        <small>
          {row.delta == null
            ? "Unavailable"
            : row.delta === 0
              ? "No change"
              : (row.delta > 0 ? "+" : "") + row.delta + " cr"}
        </small>
      </td>
      <td>
        {row.finish ??
          row.label ??
          (row.applied != null ? 120 - row.applied + " cr left" : row.evidence)}
        {row.validated && (
          <small>
            {row.status} · {row.remaining_load} credits ·{" "}
            {row.conditional_terms?.length ?? 0} conditional terms
          </small>
        )}
      </td>
      <td>
        <details>
          <summary>
            {missing.length} missing · {questions.length} to check
          </summary>
          <div className="expanded-year">
            {reasons.map((r, i) => (
              <p key={i}>{r}</p>
            ))}
            <p>
              {row.evidence} · {row.version}
            </p>
            {row.label && (
              <p>
                {row.label} · {row.seconds} seconds
              </p>
            )}
            {!!row.conditional_terms?.length && (
              <p>
                Check section timing for {row.conditional_terms.join(", ")}.
              </p>
            )}
            {questions.length > 0 && (
              <ul>
                {questions.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            )}
            {missing.length > 0 && (
              <p>
                <b>Unmet requirements</b>
                <br />
                {missing.join(" · ")}
              </p>
            )}
            {!!row.unused?.length && (
              <p>
                <b>Unused credit</b>
                <br />
                {row.unused.join(" · ")}
              </p>
            )}
            <p>
              {Object.entries(row.coverage)
                .map(([key, value]) => key + " · " + value)
                .join(", ")}
            </p>
            <a href={row.url} target="_blank" rel="noreferrer">
              {year} BSCS entry ↗
            </a>
          </div>
        </details>
      </td>
    </tr>
  );
}

function Deltas({ changes }: { changes: Schema["Change"][] }) {
  const [filter, setFilter] = useState("");
  const visible = changes.filter((d) => !filter || d.kind === filter);
  return (
    <>
      <div className="actions">
        <label>
          Show{" "}
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All changes</option>
            {[...new Set(changes.map((c) => c.kind))].sort().map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <small>{visible.length} changes</small>
      </div>
      <p>
        For lists, the left side shows removals and the right side additions. A
        shared number or title alone cannot authorize a substitution.
      </p>
      {visible.map((d, i) => (
        <details key={[d.kind, d.subject, d.rule_id, d.branch, i].join("-")}>
          <summary>
            {(d.kind === "prefix" || d.kind === "title") && (
              <strong>
                {d.before} and {d.after} ·{" "}
              </strong>
            )}
            {d.subject} {d.branch && " · " + d.branch} <small>{d.kind}</small>
          </summary>
          <div className="differences">
            <div>
              <strong>Before</strong>
              <p>{d.before ?? "—"}</p>
            </div>
            <div>
              <strong>After</strong>
              <p>{d.after ?? "—"}</p>
            </div>
          </div>
        </details>
      ))}
    </>
  );
}

export function Compare(props: Props) {
  const { profile, timeline, catalogs } = props;
  const [general, setGeneral] = useState(false);
  const [pair, setPair] = useState<[string, string]>([
    catalogs.findLast((c) => c.year < profile.year)?.year ?? catalogs[1].year,
    profile.year,
  ]);
  const { last, calculate, cancel } = useCalculation<
    Schema["ComparisonResult"]
  >("/compare", { inputs: props.inputs, timeline, general });
  const results = useApi<Schema["ComparisonResult"]>("/compare", {
    kind: "catalogs",
    record: profile,
    timeline,
    general_if_missing: general,
    pair,
  });
  const value = results.state === "ready" ? results.value : null;
  return (
    <div className="results comparison">
      <Attendance {...props} />
      <section className="panel">
        <h2>
          <Columns2 />
          Compare catalogs
        </h2>
        <p>
          Keep {profile.year} on record. Click an edition to see what changed,
          or open its checks for sources and unresolved questions.
        </p>
        {profile.branch !== "general" && (
          <label>
            <input
              type="checkbox"
              checked={general}
              onChange={(e) => setGeneral(e.target.checked)}
            />
            Compare general electives separately where my concentration is
            unavailable
          </label>
        )}
        <div className="actions">
          {last?.state === "loading" ? (
            <>
              <small role="status">
                Solving each eligible and hypothetical scenario…
              </small>
              <button className="line-btn" onClick={cancel}>
                Cancel comparison
              </button>
            </>
          ) : (
            <button
              className="dark-btn"
              onClick={() =>
                void calculate({
                  kind: "catalogs",
                  record: profile,
                  timeline,
                  general_if_missing: general,
                  settings: props.inputs.settings,
                  snapshot: props.inputs.snapshot,
                })
              }
            >
              Compare projected finishes
            </button>
          )}
          {last?.value && (
            <button className="line-btn" onClick={cancel}>
              Show posted credit only
            </button>
          )}
        </div>
        <p>
          <small>
            Uses the same record and Plan settings, starting{" "}
            {props.inputs.settings.start}. Each solve has up to{" "}
            {props.inputs.settings.time_limit} seconds.
          </small>
        </p>
        {last?.message && <p role="alert">{last.message}</p>}
        {results.state === "error" && <p role="alert">{results.message}</p>}
        {results.state === "loading" && (
          <p role="status">Checking each edition…</p>
        )}
        {value && (
          <>
            <div
              className="table-window"
              role="region"
              aria-label="Catalog results"
              tabIndex={0}
            >
              <table>
                <caption>Posted credit compared with {profile.year}</caption>
                <thead>
                  <tr>
                    <th>Catalog</th>
                    <th>Eligibility &amp; coverage</th>
                    <th>Applied</th>
                    <th>Coursework</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {(last?.value ?? value).rows.toReversed().map((row) => (
                    <Row
                      key={row.eligibility.year}
                      row={row}
                      select={() => {
                        setPair([row.eligibility.year, profile.year]);
                        document.getElementById("changes")?.focus();
                      }}
                    />
                  ))}
                </tbody>
              </table>
            </div>
            {(last?.value ?? value).notes.map((note) => (
              <p key={note}>
                <small>{note}</small>
              </p>
            ))}
            <a
              href="https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273"
              target="_blank"
              rel="noreferrer"
            >
              Catalog selection · §5.4 ↗
            </a>
          </>
        )}
      </section>
      <section className="panel" id="changes" tabIndex={-1}>
        <h2>
          <Info />
          What changed
        </h2>
        <div className="actions">
          {pair.map((year, i) => (
            <label key={i}>
              {i === 1 && <ArrowRight size={16} aria-hidden="true" />}
              {i === 0 ? "From" : "To"}
              <select
                value={year}
                onChange={(e) =>
                  setPair(
                    i === 0
                      ? [e.target.value, pair[1]]
                      : [pair[0], e.target.value],
                  )
                }
              >
                {catalogs.map((c) => (
                  <option key={c.year}>{c.year}</option>
                ))}
              </select>
            </label>
          ))}
        </div>
        {value?.difference && (
          <Deltas
            key={value.difference.before + value.difference.after}
            changes={value.difference.changes}
          />
        )}
      </section>
    </div>
  );
}
