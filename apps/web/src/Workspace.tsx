import { lazy, Suspense, useMemo, useState } from "react";
import {
  BookOpenCheck,
  Files,
  Columns2,
  GraduationCap,
  NotebookTabs,
  CalendarRange,
  CalendarDays,
  Calculator,
  FileDown,
  GitBranch,
} from "lucide-react";
import { useApi } from "./client";
import { type CourseIndex, recordCourses } from "./recordTypes";
import { RecordEditor } from "./RecordEditor";
import { Audit } from "./Audit";
import {
  branchSchema,
  calendar,
  exampleProfile,
  emptyProfile,
  legislative,
  profileSchema,
  type Profile,
  type Schema,
} from "./profile";
import { Compare } from "./Compare";
import { timelineSchema } from "./timeline";
import { Approvals } from "./ApprovalEditor";
import { WeekView } from "./WeekView";
import { PlanDesk } from "./PlanDesk";
import { useCalculation } from "./useCalculation";
import { settingsSchema } from "./settings";
import { usePlan } from "./usePlan";
import type { Inputs, Snapshot } from "./planModel";
import demo from "../../../fixtures/degree.json";
import { GpaView } from "./GpaView";
import { postedRequest } from "./gpaModel";
import { Advising } from "./Advising";
import { PlanFiles, type ClearSession } from "./PlanFiles";
import type { Saved } from "./archive";
import "./workspace.css";

const GraphPanel = lazy(() =>
  import("./GraphPanel").then((m) => ({ default: m.GraphPanel })),
);

function CatalogGaps({
  rows,
  selected,
}: {
  rows: Schema["CatalogSummary"][];
  selected: string;
}) {
  const missing = rows.filter((row) => !row.available);
  if (!missing.length) return null;
  return (
    <details key={selected} open={missing.some((row) => row.year === selected)}>
      <summary>Unavailable catalogs ({missing.length})</summary>
      <p>
        Keep the year on your official audit. GradGraph cannot check these
        editions until the local rules are restored.
      </p>
      {missing.toReversed().map((row) => (
        <p key={row.year}>
          <a href={row.url} target="_blank" rel="noreferrer">
            {row.year} KSU requirements
          </a>
          <br />
          <span>{row.notes.join(" ")}</span>
        </p>
      ))}
    </details>
  );
}

export function Workspace({
  opening,
  clear,
}: {
  opening: boolean;
  clear: ClearSession;
}) {
  const [profile, set] = useState<Profile>(emptyProfile);
  const [timeline, setTimeline] = useState(() => timelineSchema.parse({}));
  const [tab, selectTab] = useState(opening ? "open" : "record");
  const [checkingFile, setCheckingFile] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  function setTab(next: string) {
    if (tab !== next) setDetailsOpen(false);
    selectTab(next);
  }
  const [notices, setNotices] = useState<string[]>([]);
  const [course, selectCourse] = useState("");
  const [proofs, setProofs] = useState<{
    key: string;
    byCode: Record<string, string>;
  }>({ key: "", byCode: {} });
  const [experiments, setExperiments] = useState<Schema["Experiment"][]>([]);
  const [settings, setSettings] = useState(() => settingsSchema.parse({}));
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const inputs: Inputs = {
    kind: "degree",
    record: profile,
    settings,
    snapshot,
  };
  const example = useCalculation<Snapshot>(
    "/sections/import",
    tab === "record" && !profile.attempts.length ? { inputs, timeline } : null,
  );
  const exampleLoading = example.last?.state === "loading";
  const planning = tab === "plan" || tab === "week" || tab === "graph";
  const analysisKey = JSON.stringify(inputs);
  const decisions =
    proofs.key === analysisKey ? Object.values(proofs.byCode) : [];
  function measure(test: Schema["Experiment"], message: string) {
    setExperiments((prev) =>
      [test, ...prev.filter((e) => e.course !== test.course)].slice(0, 50),
    );
    setProofs((prev) => ({
      key: analysisKey,
      byCode: {
        ...(prev.key === analysisKey ? prev.byCode : {}),
        [test.course]: message,
      },
    }));
  }
  function viewGraph(code: string) {
    selectCourse(code);
    setTab("graph");
  }
  const planner = usePlan(
    inputs,
    planning || tab === "gpa" || tab === "export",
  );
  function loadFile(data: Saved, messages: string[], openPlan = !!data.result) {
    planner.load(
      data.result ? { inputs: data.inputs, result: data.result } : undefined,
      data.baseline,
    );
    setNotices(messages);
    selectCourse("");
    setProofs({ key: "", byCode: {} });
    setTimeline(data.timeline);
    setExperiments(data.experiments);
    setInputs(data.inputs);
    setTab(openPlan ? "plan" : "record");
  }
  const saved: Saved = {
    inputs,
    result: planner.result,
    timeline,
    baseline: planner.baseline,
    experiments,
  };
  const fileControls = {
    data: saved,
    onLoad: loadFile,
    clear,
    busy: checkingFile,
    setBusy: setCheckingFile,
  };
  function applyGrades(next: typeof settings) {
    planner.freeze();
    setSettings(next);
  }
  function setInputs(input: Inputs) {
    set(input.record);
    setSettings(input.settings);
    setSnapshot(input.snapshot);
  }
  async function showExample(schedule: boolean) {
    const emptyTimeline = timelineSchema.parse({});
    const defaults = {
      kind: "degree",
      record: emptyProfile,
      settings: settingsSchema.parse({}),
      snapshot: null,
    };
    if (
      (JSON.stringify(inputs) !== JSON.stringify(defaults) ||
        JSON.stringify(timeline) !== JSON.stringify(emptyTimeline) ||
        planner.baseline ||
        experiments.length) &&
      !window.confirm(
        "Replace the entries in this session with a synthetic record? Your saved browser copy will stay unchanged.",
      )
    )
      return;
    const sections = schedule
      ? await example.calculate({
          format: "json",
          content: JSON.stringify(demo.snapshot),
        })
      : null;
    if (sections === undefined) return;
    loadFile(
      {
        inputs: {
          kind: "degree",
          record: schedule ? profileSchema.parse(demo.record) : exampleProfile,
          settings: settingsSchema.parse(
            schedule ? demo.settings : { start: "Fall 2030" },
          ),
          snapshot: sections,
        },
        timeline: emptyTimeline,
        experiments: [],
      },
      [],
      schedule,
    );
  }
  const options = useApi<Schema["CatalogSummary"][]>("/catalogs");
  const degree = useApi<Schema["Edition"]>("/catalogs/" + profile.year);
  const extra = useApi<CourseIndex | null>("/course-credits/" + profile.year);
  const directory = extra.state === "ready" ? extra.value : null;
  const named = degree.state === "ready" ? degree.value.courses : undefined;
  const courses = useMemo(
    () => recordCourses(named ?? {}, directory),
    [named, directory],
  );
  const result = useApi<Schema["AuditResult"]>("/audit", profile);
  const grade = useApi<Schema["GpaResult"]>("/gpa", postedRequest(profile));
  const edition =
    options.state === "ready"
      ? options.value.find((d) => d.year === profile.year)
      : undefined;
  const missing = edition?.available === false;
  const canCollapse = !missing && (tab === "audit" || tab === "compare");
  const view =
    !missing && result.state === "ready" ? result.value.posted : undefined;
  const notes: Record<string, string> = {};
  if (grade.state === "ready")
    for (const row of grade.value.posted.ledger) {
      const evidence = view?.progress.flatMap((p) =>
        p.evidence
          .filter((a) => a.attempt_id === row.attempt_id)
          .map((a) => a.hours + " cr for " + p.rule.title),
      );
      const unused = view?.unused.find((x) => x.attempt_id === row.attempt_id);
      notes[row.attempt_id] = [
        row.reason,
        ...(evidence ?? []),
        unused
          ? `${unused.hours} cr unused. ${unused.reason.replace(/\.$/, "")}.`
          : view && !evidence?.length
            ? "No applied credit."
            : "",
      ]
        .filter(Boolean)
        .join(" ");
    }
  const update = (next: Partial<Profile>) => {
    planner.reset();
    setExperiments([]);
    set({ ...profile, ...next });
  };
  return (
    <main className="workspace personal">
      <div className="heading">
        <div>
          <div className="eyebrow">KSU · B.S. in Computer Science</div>
          <h1>My degree</h1>
        </div>
        {profile.synthetic && (
          <p className="notice">
            Synthetic record for demonstration. Start a new plan to enter your
            own courses.
          </p>
        )}
        {!profile.attempts.length && tab === "record" && (
          <div className="actions">
            <button
              className="line-btn"
              disabled={exampleLoading}
              onClick={() => void showExample(false)}
            >
              <Files size={16} />
              Load 120-credit example
            </button>
            <button
              className="dark-btn"
              disabled={exampleLoading}
              onClick={() => void showExample(true)}
            >
              <CalendarRange size={16} />
              Try a 93-credit record
            </button>
          </div>
        )}
      </div>
      {example.last?.message && <p role="alert">{example.last.message}</p>}
      {exampleLoading && <p role="status">Loading example sections…</p>}
      {notices.length > 0 && (
        <div className="notice" role="status">
          {notices.map((n) => (
            <p key={n}>{n}</p>
          ))}
          <button className="plain" onClick={() => setNotices([])}>
            Dismiss
          </button>
        </div>
      )}
      <nav className="tabbar" aria-label="Degree tools">
        {[
          { id: "record", label: "Record", icon: NotebookTabs },
          { id: "audit", label: "Audit", icon: BookOpenCheck },
          { id: "plan", label: "Plan", icon: CalendarRange },
          { id: "week", label: "Week", icon: CalendarDays },
          { id: "graph", label: "Graph", icon: GitBranch },
          { id: "gpa", label: "GPA", icon: Calculator },
          { id: "compare", label: "Compare", icon: Columns2 },
          { id: "export", label: "Export", icon: FileDown },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            disabled={checkingFile}
            aria-pressed={tab === id}
            onClick={() => setTab(id)}
          >
            <Icon size={17} />
            {label}
          </button>
        ))}
      </nav>
      {tab === "open" ? (
        <PlanFiles {...fileControls} openOnly />
      ) : tab === "gpa" ? (
        <div className="results">
          {planner.response.state === "loading" && (
            <p role="status">Rechecking grade rules and timing…</p>
          )}
          {planner.response.state === "error" && (
            <p role="alert">{planner.response.message}</p>
          )}
          {planner.result && (
            <div className="notice" role="status">
              {planner.result.label}
              {planner.result.finish ? " · " + planner.result.finish : ""}.{" "}
              {planner.result.validated
                ? "Review changes in Plan."
                : "A grade may block the plan. Adjust overrides or inspect Plan for conflicts."}
            </div>
          )}
          <GpaView
            inputs={inputs}
            plan={planner.result?.validated ? planner.result : undefined}
            onChange={applyGrades}
          />
        </div>
      ) : tab === "export" ? (
        <div className="results">
          <PlanFiles {...fileControls} />
          {planner.response.state === "loading" && (
            <p role="status">Checking the schedule before sharing…</p>
          )}
          {planner.response.state === "error" && (
            <p role="alert">{planner.response.message}</p>
          )}
          {planner.result?.validated && degree.state === "ready" ? (
            <Advising
              inputs={inputs}
              plan={planner.result}
              decisions={decisions}
              degree={degree.value}
            />
          ) : (
            planner.response.state !== "loading" && (
              <p className="notice">
                Open Plan and resolve missing information before exporting a
                schedule.
              </p>
            )
          )}
        </div>
      ) : planning ? (
        degree.state === "ready" ? (
          <PlanDesk
            inputs={inputs}
            planner={planner}
            degree={degree.value}
            remaining={view?.remaining}
            onInputs={setInputs}
            onGraph={viewGraph}
          >
            {tab === "graph"
              ? ({ plan, inputs, change, frozen }) => (
                  <Suspense fallback={<p role="status">Opening graph…</p>}>
                    <GraphPanel
                      plan={plan}
                      inputs={inputs}
                      selected={course}
                      onSelect={selectCourse}
                      onChange={frozen ? undefined : change}
                      onMeasure={frozen ? undefined : measure}
                      experiments={experiments}
                    />
                  </Suspense>
                )
              : tab === "week"
                ? ({ plan, inputs, change, frozen }) => (
                    <WeekView
                      plan={plan}
                      snapshot={inputs.snapshot}
                      settings={inputs.settings}
                      onChange={frozen ? undefined : change}
                    />
                  )
                : undefined}
          </PlanDesk>
        ) : (
          <p role="status">
            {missing ? (
              <>
                The {profile.year} rules are unavailable.{" "}
                <a href={edition.url} target="_blank" rel="noreferrer">
                  Check KSU requirements
                </a>{" "}
                or return to Record.
              </>
            ) : degree.state === "error" ? (
              degree.message
            ) : (
              "Loading degree…"
            )}
          </p>
        )
      ) : (
        <div className="dashboard">
          {canCollapse && (
            <button
              className="line-btn degree-toggle"
              aria-controls="degree-details"
              aria-expanded={detailsOpen}
              onClick={() => setDetailsOpen(!detailsOpen)}
            >
              <GraduationCap size={17} />
              {detailsOpen ? "Hide" : "Edit"} degree details · {profile.year}
            </button>
          )}
          <aside id="degree-details" className="panel settings">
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
            {options.state === "ready" && (
              <CatalogGaps rows={options.value} selected={profile.year} />
            )}
            <label className="stack">
              Pathway
              <select
                disabled={missing}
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
              Select the year shown in Degree Works. Changing the year here
              resets the pathway to general electives.
            </small>
            <details>
              <summary>Exams or legislative credit</summary>
              <p>
                Mark only requirements KSU has confirmed. This adds no hours.
              </p>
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
            {missing && (
              <p className="notice" role="status">
                No audit for {profile.year}. See Unavailable catalogs for the
                KSU source and the missing evidence.
              </p>
            )}
            {(missing
              ? [options, grade]
              : [options, degree, result, grade]
            ).map((q, i) =>
              q.state === "error" ? (
                <p key={i} role="alert">
                  {q.message}
                </p>
              ) : null,
            )}
            {!missing && degree.state === "loading" && (
              <p role="status">Loading requirements…</p>
            )}
            {!missing && tab === "record" && degree.state === "ready" && (
              <>
                <div className="notice">
                  Use accepted KSU course codes. Enter grades only on this
                  device. A projected grade never counts as posted credit.
                  {directory &&
                    "edition" in directory &&
                    " Search covers the degree lists and selected other courses. You can still enter unlisted codes and document their hours."}
                  {extra.state !== "loading" &&
                    !directory &&
                    " Search covers the named degree courses for this catalog. You can still enter other codes and document their hours."}
                </div>
                <RecordEditor
                  key={profile.synthetic ? "example" : "personal"}
                  attempts={profile.attempts}
                  approvals={profile.approvals}
                  onChange={(attempts) =>
                    update({
                      attempts,
                      allocation_pins: Object.fromEntries(
                        Object.entries(profile.allocation_pins).filter(([id]) =>
                          attempts.some((a) => a.id === id),
                        ),
                      ),
                    })
                  }
                  courses={courses}
                  notes={notes}
                  sources={
                    result.state === "ready"
                      ? new Map(Object.entries(result.value.credit_sources))
                      : undefined
                  }
                />
                <Approvals
                  attempts={profile.attempts}
                  approvals={profile.approvals}
                  pins={profile.allocation_pins}
                  degree={degree.value}
                  branch={profile.branch}
                  onChange={(approvals, allocation_pins) =>
                    update({ approvals, allocation_pins })
                  }
                />
              </>
            )}
            {tab === "compare" && options.state === "ready" && (
              <Compare
                inputs={inputs}
                profile={profile}
                timeline={timeline}
                onTimeline={setTimeline}
                catalogs={options.value}
              />
            )}
            {tab === "audit" &&
              (result.state === "ready" ? (
                <Audit result={result.value} rows={profile.attempts} />
              ) : (
                result.state === "loading" && (
                  <p role="status">Matching courses…</p>
                )
              ))}
          </div>
        </div>
      )}
    </main>
  );
}
