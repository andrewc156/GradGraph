import { useState } from "react";
import { useApi } from "./client";
import {
  graduationGpa,
  letters,
  postedRequest,
  scenarioRequest,
  withOverride,
} from "./gpaModel";
import type { Inputs, Plan } from "./planModel";
import type { Schema } from "./profile";
import { attemptSchema } from "./recordTypes";
import type { Settings } from "./settings";
import "./gpa.css";

type Props = {
  inputs: Inputs;
  plan?: Plan;
  onChange: (settings: Settings) => void;
};

type Snapshot = Schema["GpaSnapshot"];
type Result = Schema["GpaResult"];

function GradeOptions() {
  return letters.options.map((letter) => (
    <option key={letter}>{letter}</option>
  ));
}

function GradeEditor({
  settings,
  projected,
  change,
}: {
  settings: Settings;
  projected: Schema["Attempt"][];
  change: (settings: Settings) => void;
}) {
  const [code, setCode] = useState("");
  const [otherGrade, setOtherGrade] = useState(settings.grade);
  const [error, setError] = useState("");
  const courses = new Set([
    ...projected.map((row) => row.course),
    ...Object.keys(settings.grades),
  ]);
  return (
    <>
      <label className="row">
        Default grade
        <select
          value={settings.grade}
          onChange={(e) =>
            change({ ...settings, grade: letters.parse(e.target.value) })
          }
        >
          <GradeOptions />
        </select>
      </label>
      <small>
        For upcoming work, an override takes priority over the letter grade in
        Record. The default fills gaps and applies to a later retake of a
        recorded commitment. Non-letter outcomes such as W and transfer credit
        keep their recorded codes. Choose No override to undo a change.
      </small>
      <fieldset className="gpa-overrides">
        <legend>Course overrides</legend>
        {Array.from(courses).map((course) => {
          const rows = projected.filter((row) => row.course === course);
          return (
            <label className="row" key={course}>
              <span>
                {course}
                <small>
                  {rows.map((row) => row.term + " · " + row.grade).join(", ") ||
                    "Outside this preview"}
                </small>
              </span>
              <select
                aria-label={course + " override"}
                value={settings.grades[course] ?? ""}
                onChange={(e) =>
                  change(
                    withOverride(
                      settings,
                      course,
                      e.target.value ? letters.parse(e.target.value) : null,
                    ),
                  )
                }
              >
                <option value="">No override</option>
                <GradeOptions />
              </select>
            </label>
          );
        })}
      </fieldset>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const course = attemptSchema.shape.course.safeParse(code);
          if (!course.success)
            return setError("Enter a course code such as CS 3502.");
          if (courses.has(course.data))
            return setError("Use the existing row for " + course.data + ".");
          change(withOverride(settings, course.data, otherGrade));
          setCode("");
          setError("");
        }}
      >
        <label className="stack">
          Other course code
          <input
            value={code}
            placeholder="CS 3502"
            onChange={(e) => {
              setCode(e.target.value);
              setError("");
            }}
          />
        </label>
        <label className="row">
          Override grade
          <select
            value={otherGrade}
            onChange={(e) => setOtherGrade(letters.parse(e.target.value))}
          >
            <GradeOptions />
          </select>
        </label>
        <button className="line-btn" disabled={!code.trim()}>
          Add override
        </button>
        {error && <small role="alert">{error}</small>}
        <small>Adding an override does not schedule the course.</small>
      </form>
    </>
  );
}

function Totals({ totals }: { totals: Schema["GpaTotals"] }) {
  return (
    <span className="gpa-total">
      <b>{totals.display ?? "No GPA"}</b>
      <small>
        {totals.quality_points} points / {totals.hours} GPA hours
      </small>
    </span>
  );
}

function Overview({
  title,
  snapshot,
  program,
}: {
  title: string;
  snapshot: Snapshot;
  program: boolean;
}) {
  const rule = graduationGpa(snapshot);
  return (
    <section className="gpa-card stack" data-scenario={title}>
      <h3>{title}</h3>
      <div>
        Institutional <Totals totals={snapshot.institutional} />
      </div>
      <div>
        Cumulative <Totals totals={snapshot.cumulative} />
      </div>
      <small>{snapshot.qualifying_hours} qualifying KSU hours</small>
      <b>
        {rule.status} · {rule.basis}
      </b>
      {program && rule.conflict && (
        <span className="notice">
          The university and BSCS GPA checks differ. Ask your advisor to review
          both.
        </span>
      )}
      {snapshot.credit_review?.university && (
        <small className="notice">{snapshot.credit_review.university}</small>
      )}
      {program &&
        snapshot.credit_review?.program &&
        snapshot.credit_review.program !==
          snapshot.credit_review.university && (
          <small className="notice">{snapshot.credit_review.program}</small>
        )}
      {snapshot.ambiguities.map((message, i) => (
        <small key={i}>{message}</small>
      ))}
    </section>
  );
}

function needed(value: number | null | undefined) {
  if (value == null) return "No graded hours";
  if (value > 4) return "Above 4.00 for these counted attempts";
  return "≈ " + value.toFixed(3);
}

function TargetPoints({ goal }: { goal?: Schema["TargetPoints"] | null }) {
  if (!goal || goal.attainable_points == null) return null;
  return (
    <small>
      {goal.attainable_points} of {4 * goal.graded_hours} quality points across{" "}
      {goal.graded_hours} graded credits
      {goal.attainable_points > goal.minimum_points &&
        " · next possible total above " + goal.minimum_points}
    </small>
  );
}

function RepeatOutcomes({ result }: { result: Result }) {
  const range = result.repeat_range;
  if (!range) return null;
  const { graded_hours: hours, minimum_points: points } = range;
  return (
    <section className="notice" aria-label="Repeat outcomes">
      <strong>
        Highest institutional GPA {range.highest ?? "unavailable"}
      </strong>
      {result.target != null &&
        (points == null ? (
          <p>
            No combination reaches this target when repeat exclusions are
            recalculated.
          </p>
        ) : (
          <p>
            The target can be met with as few as {points} of {4 * hours} quality
            points across {hours} planned, graded KSU{" "}
            {hours === 1 ? "credit" : "credits"} (average ≈{" "}
            {(points / hours).toFixed(3)}). A repeat can change which grade
            counts, so the same total can lead to a different GPA.
          </p>
        ))}
      <small>
        This checks GPA only. A passing grade or department permission may still
        be required. Confirm how KSU treats lower repeats.
      </small>
    </section>
  );
}

function Target({ result }: { result: Result }) {
  return (
    <div>
      {result.target != null && result.projected && (
        <>
          <h3>Average needed for a {result.target.toFixed(2)} GPA</h3>
          <div className="facts">
            <div>
              Institutional{result.repeat_range && " with all-A exclusions"}{" "}
              <b>{needed(result.needed_average)}</b>
              <TargetPoints goal={result.institutional_target} />
            </div>
            <div>
              Cumulative <b>{needed(result.needed_cumulative_average)}</b>
              <TargetPoints goal={result.cumulative_target} />
            </div>
          </div>
          {result.cumulative_target && (
            <p>
              Each total uses the smallest combination of A through F grades
              that reaches the target. Individual courses may require higher
              grades to count toward the degree.
            </p>
          )}
        </>
      )}
      <RepeatOutcomes result={result} />
      {result.notes?.map((note, i) => (
        <p key={i}>{note}</p>
      ))}
    </div>
  );
}

function Ledger({
  snapshot,
  projected,
}: {
  snapshot: Snapshot;
  projected: Set<string>;
}) {
  return (
    <>
      <h3>Term GPA</h3>
      <p>
        Term totals use the institutional repeat exclusions for this scenario.
      </p>
      <div className="gpa-terms">
        {Object.entries(snapshot.terms).map(([term, totals]) => (
          <div key={term}>
            {term}
            <Totals totals={totals} />
          </div>
        ))}
        {!Object.keys(snapshot.terms).length && (
          <small>No KSU terms in this record.</small>
        )}
      </div>
      <h3>Attempt ledger</h3>
      {snapshot.ledger.length === 0 && (
        <p>Add attempts in Record to see their GPA treatment.</p>
      )}
      {snapshot.ledger.map((row) => (
        <div className="gpa-attempt" key={row.attempt_id}>
          <div>
            <b>
              {row.course} · {row.grade ?? "No grade"}
            </b>
            <small>
              {row.term} · {row.origin} ·{" "}
              {projected.has(row.attempt_id)
                ? "Projected"
                : row.status.replace("_", " ")}
            </small>
            <small>ID {row.attempt_id}</small>
          </div>
          <div>
            {row.credits} cr · {row.quality_points} points
            <small>{row.earned_hours} earned hours</small>
          </div>
          <div>
            <b>
              {row.institutional
                ? "Both GPAs"
                : row.cumulative
                  ? "Cumulative only"
                  : "Excluded from both"}
            </b>
            <small>{row.reason}</small>
          </div>
        </div>
      ))}
    </>
  );
}

export function GpaView({ inputs, plan, onChange }: Props) {
  const [draft, setDraft] = useState<Pick<Settings, "grade" | "grades">>();
  const [target, setTarget] = useState("3.00");
  const [ledger, setLedger] = useState("Posted");
  const { record, settings } = inputs;
  const preview = { ...settings, ...draft };
  const value = Number(target);
  const valid =
    value >= 0 && value <= 4 && /^(?:\d(?:\.\d{0,2})?|\.\d{1,2})$/.test(target);
  const posted = useApi<Result>("/gpa", postedRequest(record));
  const edition = useApi<Schema["Edition"]>("/catalogs/" + record.year);
  const request = scenarioRequest(
    { ...inputs, settings: preview },
    plan?.validated
      ? (plan.assignments?.map((item) => item.attempt) ?? [])
      : [],
    valid ? value : null,
  );
  const scenario = useApi<Result>("/gpa", request);
  const result = scenario.state === "ready" ? scenario.value : undefined;
  const snapshots = [
    {
      title: "Posted",
      snapshot: posted.state === "ready" ? posted.value.posted : undefined,
    },
    { title: "Projected", snapshot: result?.projected },
    { title: "All A", snapshot: result?.all_a },
  ];
  const selected = snapshots.find((item) => item.title === ledger);
  const recheck = request.projected.filter((row) =>
    result?.recheck_attempt_ids?.includes(row.id),
  );
  const tooMany = Object.keys(preview.grades).length > 100;
  const program = edition.state === "ready" && edition.value.cumulative_minimum;
  return (
    <div className="gpa-view">
      <section className="panel gpa-editor">
        <h2>Grade assumptions</h2>
        <small>
          Preview grades on the same courses. Apply changes to check eligibility
          and build a new plan.
        </small>
        <GradeEditor
          settings={preview}
          projected={request.projected}
          change={({ grade, grades }) => setDraft({ grade, grades })}
        />
        {tooMany && (
          <small role="alert">Keep at most 100 course overrides.</small>
        )}
        <button
          className="primary"
          disabled={!draft || tooMany}
          onClick={() => {
            onChange(preview);
            setDraft(undefined);
          }}
        >
          Apply grades and recheck
        </button>
        {draft && (
          <button className="plain" onClick={() => setDraft(undefined)}>
            Discard preview
          </button>
        )}
      </section>
      <div className="results">
        <section className="panel">
          <div className="row">
            <h2>GPA scenarios</h2>
            {draft && <span className="tag">Preview · unapplied</span>}
          </div>
          <p>
            Posted through {record.as_of}. All A assumes an A in each remaining
            graded KSU course.
          </p>
          {!plan?.validated && (
            <p className="notice">
              No validated plan. Only in-progress and planned attempts in Record
              can contribute to this preview. You can still change or remove
              overrides.
            </p>
          )}
          {!request.projected.length && (
            <p>
              No courses to project. Add upcoming work in Record or solve a
              plan.
            </p>
          )}
          {recheck.length > 0 && (
            <p className="notice">
              Check prerequisites and degree credit for{" "}
              {recheck
                .map((row) => row.course + " (" + row.grade + ")")
                .join(", ")}
              .
            </p>
          )}
          <div role="status">
            {posted.state === "loading" && "Loading posted grades… "}
            {scenario.state === "loading" && "Updating projection…"}
            {posted.state === "error" && (
              <p>Posted grades unavailable. {posted.message}</p>
            )}
            {scenario.state === "error" && (
              <p>Projection unavailable. {scenario.message}</p>
            )}
          </div>
          <div className="gpa-cards">
            {snapshots.map(
              ({ title, snapshot }) =>
                snapshot && (
                  <Overview
                    key={title}
                    title={title}
                    snapshot={snapshot}
                    program={program}
                  />
                ),
            )}
          </div>
          <p>
            The university requires 2.00 cumulative below 30 qualifying KSU
            hours and 2.00 institutional at 30 or more.
            {program && " This BSCS catalog also requires 2.00 cumulative."}
            {edition.state === "error" &&
              " Check your catalog for a separate BSCS minimum."}
          </p>
          <p>
            Cumulative GPA keeps every GPA-bearing KSU attempt. Institutional
            GPA excludes replaced grades. Both truncate to two decimals.
            External grades add no KSU quality points.{" "}
            {posted.state === "ready" && (
              <a href={posted.value.source}>2026–27 grading policy</a>
            )}
          </p>
          <label>
            Target GPA
            <input
              type="text"
              inputMode="decimal"
              value={target}
              aria-invalid={!!target && !valid}
              onChange={(e) => setTarget(e.target.value)}
            />
          </label>
          {target && !valid && (
            <p role="alert">
              Enter a target from 0 to 4 with up to two decimal places.
            </p>
          )}
          {result && <Target result={result} />}
        </section>
        <section className="panel">
          <div className="row">
            <h2>How grades count</h2>
            <label>
              Scenario
              <select
                value={ledger}
                onChange={(e) => setLedger(e.target.value)}
              >
                {snapshots.map(({ title }) => (
                  <option key={title}>{title}</option>
                ))}
              </select>
            </label>
          </div>
          {selected?.snapshot ? (
            <Ledger
              snapshot={selected.snapshot}
              projected={
                new Set(
                  ledger === "Posted"
                    ? []
                    : request.projected.map((row) => row.id),
                )
              }
            />
          ) : (
            <p>No {ledger.toLowerCase()} ledger available.</p>
          )}
        </section>
      </div>
    </div>
  );
}
