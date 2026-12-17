import { useState } from "react";
import {
  BookOpenCheck,
  Files,
  Columns2,
  GraduationCap,
  NotebookTabs,
} from "lucide-react";
import { useApi } from "./client";
import { RecordEditor } from "./RecordEditor";
import { Audit } from "./Audit";
import {
  branchSchema,
  calendar,
  exampleProfile,
  emptyProfile,
  legislative,
  type Profile,
  type Schema,
} from "./profile";
import { Compare } from "./Compare";
import { timelineSchema } from "./timeline";
import "./workspace.css";

export function Workspace() {
  const [profile, set] = useState<Profile>(emptyProfile);
  const [timeline, setTimeline] = useState(() => timelineSchema.parse({}));
  const [tab, setTab] = useState("record");
  const options = useApi<Schema["CatalogSummary"][]>("/catalogs");
  const degree = useApi<Schema["Edition"]>("/catalogs/" + profile.year);
  const result = useApi<Schema["AuditResult"]>("/audit", profile);
  const grade = useApi<Schema["GpaResult"]>("/gpa", {
    attempts: profile.attempts,
    as_of: profile.as_of,
  });
  const edition =
    options.state === "ready"
      ? options.value.find((d) => d.year === profile.year)
      : undefined;
  const view = result.state === "ready" ? result.value.posted : undefined;
  const notes: Record<string, string> = {};
  if (grade.state === "ready")
    for (const row of grade.value.posted.ledger) {
      const evidence = view?.progress.flatMap((p) =>
        p.evidence
          .filter((a) => a.attempt_id === row.attempt_id)
          .map((a) => a.hours + " cr for " + p.rule.title),
      );
      notes[row.attempt_id] = [
        row.reason,
        ...(evidence?.length ? evidence : ["No applied credit."]),
      ].join(" ");
    }
  const update = (next: Partial<Profile>) => set({ ...profile, ...next });
  return (
    <main className="workspace personal">
      <div className="heading">
        <div>
          <div className="eyebrow">KSU · B.S. in Computer Science</div>
          <h1>My degree</h1>
        </div>
        <div className="actions">
          {!profile.attempts.length && (
            <button className="line-btn" onClick={() => set(exampleProfile)}>
              <Files size={16} />
              Load 120-credit example
            </button>
          )}
        </div>
      </div>
      <div className="tabbar">
        {[
          { id: "record", label: "Record", icon: NotebookTabs },
          { id: "audit", label: "Audit", icon: BookOpenCheck },
          { id: "compare", label: "Compare", icon: Columns2 },
        ].map(({ id, label, icon: Icon }) => (
          <button key={id} aria-pressed={tab === id} onClick={() => setTab(id)}>
            <Icon size={17} />
            {label}
          </button>
        ))}
      </div>
      <div className="dashboard">
        <aside className="panel settings">
          <h2>
            <GraduationCap />
            Degree details
          </h2>
          <label className="stack">
            Catalog on record
            <select
              value={profile.year}
              onChange={(e) =>
                update({ year: e.target.value, branch: "general" })
              }
            >
              {options.state === "ready" &&
                options.value.toReversed().map((o) => (
                  <option key={o.year} disabled={!o.available} value={o.year}>
                    {o.year}
                    {o.available ? "" : " · pending"}
                  </option>
                ))}
            </select>
          </label>
          <label className="stack">
            Pathway
            <select
              value={profile.branch}
              onChange={(e) =>
                update({ branch: branchSchema.parse(e.target.value) })
              }
            >
              {Object.entries(edition?.pathways ?? {}).map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label className="stack">
            Audit through
            <select
              value={profile.as_of}
              onChange={(e) => update({ as_of: e.target.value })}
            >
              {calendar.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <small>
            Select the year shown in Degree Works. Changing the year here resets
            the pathway to general electives.
          </small>
          <details>
            <summary>Exams or legislative credit</summary>
            <p>Mark only requirements KSU has confirmed. This adds no hours.</p>
            {legislative.options.map((item) => (
              <label key={item}>
                <input
                  type="checkbox"
                  checked={profile.legislative.includes(item)}
                  onChange={(e) =>
                    update({
                      legislative: e.target.checked
                        ? [...profile.legislative, item]
                        : profile.legislative.filter((x) => x !== item),
                    })
                  }
                />
                {item}
              </label>
            ))}
          </details>
          {view && (
            <div className="mini-audit">
              <b>{view.applied} / 120 applied</b>
              <progress
                aria-label="Posted degree credit"
                value={view.applied}
                max="120"
              />
              <small>
                {view.in_progress} in progress · {view.remaining} remaining
              </small>
              {tab !== "audit" && (
                <button className="plain" onClick={() => setTab("audit")}>
                  Review audit →
                </button>
              )}
            </div>
          )}
        </aside>
        <div className="results">
          {[options, degree, result, grade].map((q, i) =>
            q.state === "error" ? (
              <p key={i} role="alert">
                {q.message}
              </p>
            ) : null,
          )}
          {degree.state === "loading" && (
            <p role="status">Loading requirements…</p>
          )}
          {tab === "record" && degree.state === "ready" && (
            <>
              <div className="notice">
                Use accepted KSU course codes. Enter grades only on this device.
                A projected grade never counts as posted credit.
              </div>
              <RecordEditor
                attempts={profile.attempts}
                onChange={(attempts) => update({ attempts })}
                courses={degree.value.courses}
                notes={notes}
              />
            </>
          )}
          {tab === "compare" && options.state === "ready" && (
            <Compare
              profile={profile}
              timeline={timeline}
              onTimeline={setTimeline}
              catalogs={options.value}
            />
          )}
          {tab === "audit" &&
            (result.state === "ready" ? (
              <Audit result={result.value} />
            ) : (
              result.state === "loading" && (
                <p role="status">Matching courses…</p>
              )
            ))}
        </div>
      </div>
    </main>
  );
}
