import { useState, type ReactNode } from "react";
import { RefreshCw, RotateCcw, SlidersHorizontal } from "lucide-react";
import { PlanControls } from "./PlanControls";
import { SectionImport } from "./SectionImport";
import { Evidence, SolveFailure, Summary } from "./PlanEvidence";
import { TermBoard } from "./TermBoard";
import {
  changes,
  type Inputs,
  type Placement,
  type Plan,
  type Snapshot,
} from "./planModel";
import { settingsSchema, type Settings } from "./settings";
import type { PlanState } from "./usePlan";
import type { Schema } from "./profile";
import { useApi } from "./client";
import "./planning.css";

type Props = {
  inputs: Inputs;
  planner: PlanState;
  degree: Schema["Edition"];
  remaining?: number;
  onInputs: (v: Inputs) => void;
  children?: (data: {
    plan: Plan;
    inputs: Inputs;
    change: (s: Settings) => void;
    frozen: boolean;
  }) => ReactNode;
};

function line(a: Placement | undefined) {
  return a
    ? [a.attempt.term, a.crn, a.attempt.credits + " cr"]
        .filter(Boolean)
        .join(" · ")
    : "—";
}
export function PlanDiff({ base, next }: { base: Plan; next: Plan }) {
  const diff = changes(base, next);
  return (
    <details className="panel delta-list">
      <summary>
        {diff.length
          ? diff.length + " changed course" + (diff.length === 1 ? "" : "s")
          : "No course changes"}{" "}
        · {base.finish ?? "Covered"} → {next.finish ?? "Covered"}
      </summary>
      {diff.map((x) => (
        <div key={x.key}>
          <b>{x.key}</b> {line(x.before)} → {line(x.after)}
          {x.before &&
            x.after &&
            x.before.attempt.grade !== x.after.attempt.grade && (
              <span>
                {" "}
                · Projected grade {x.before.attempt.grade} →{" "}
                {x.after.attempt.grade}
              </span>
            )}
          {x.before &&
            x.after &&
            x.before.requirements.join() !== x.after.requirements.join() && (
              <span> · Credit use changed</span>
            )}
        </div>
      ))}
    </details>
  );
}

export function PlanDesk({
  inputs,
  planner,
  degree,
  remaining,
  onInputs,
  children,
}: Props) {
  const [mobile, setMobile] = useState(false);
  const book = useApi<Schema["Rulebook"]>("/registration");
  const { baseline, original, response, result } = planner;
  const plan = original && baseline ? baseline.result : result;
  const shown = original && baseline ? baseline.inputs : inputs;
  function change(settings: Settings) {
    if (original) return;
    planner.freeze();
    onInputs({ ...inputs, settings });
  }
  function replace(snapshot: Snapshot | null) {
    if (original) return;
    const settings = inputs.settings;
    if (
      Object.keys(settings.section_locks).length &&
      !window.confirm(
        "Replacing this schedule will release existing section locks. Keep the course pins and continue?",
      )
    )
      return;
    planner.freeze();
    onInputs({
      ...inputs,
      snapshot,
      settings: { ...settings, section_locks: {} },
    });
  }
  function restore() {
    if (!baseline) return;
    planner.load(baseline);
    onInputs(baseline.inputs);
  }
  return (
    <>
      {baseline && (
        <div className="compare-switch degree-switch">
          <button
            aria-pressed={original}
            onClick={() => planner.setOriginal(true)}
          >
            Original <b>{baseline.result.finish ?? "Covered"}</b>
          </button>
          <button
            aria-pressed={!original}
            onClick={() => planner.setOriginal(false)}
          >
            Updated{" "}
            <b>
              {result?.finish ??
                (result?.validated ? "Covered" : (result?.status ?? "…"))}
            </b>
          </button>
          <button className="plain" onClick={restore}>
            <RotateCcw size={15} /> Restore original
          </button>
          {result?.validated && !original && (
            <button className="plain" onClick={planner.reset}>
              Keep update
            </button>
          )}
        </div>
      )}
      <button
        className="line-btn mobile-controls"
        aria-expanded={mobile}
        onClick={() => setMobile(!mobile)}
      >
        <SlidersHorizontal size={16} />
        {mobile ? "Hide" : "Edit"} plan settings
      </button>
      <div className="dashboard planning">
        <aside
          className={"panel filters" + (mobile ? " show" : "")}
          aria-label="Plan settings"
        >
          <h2>
            <SlidersHorizontal /> Settings
          </h2>
          <p>
            {shown.record.year} ·{" "}
            {shown.record.branch === "general"
              ? "General electives"
              : shown.record.branch.toUpperCase()}
          </p>
          {original ? (
            <p>These settings are frozen. Switch to Updated to make changes.</p>
          ) : (
            <>
              <PlanControls
                settings={inputs.settings}
                onChange={change}
                courses={{
                  ...degree.courses,
                  ...(book.state === "ready" ? book.value.courses : {}),
                }}
              />
              <SectionImport snapshot={inputs.snapshot} onChange={replace} />
              <button
                className="dark-btn"
                onClick={planner.retry}
                disabled={response.state === "loading"}
              >
                <RefreshCw size={15} /> Recompute
              </button>
            </>
          )}
        </aside>
        <div className="results">
          {shown.snapshot?.synthetic && (
            <p className="notice">
              Synthetic sections for testing. Other terms use the dated KSU
              forecast where available.
            </p>
          )}
          {!original && response.state === "loading" && (
            <div className="panel">
              <h2 role="status">Solving your plan…</h2>
              <p>
                Checking credits, prerequisites, sections and work together.
              </p>
              <button className="line-btn" onClick={planner.cancel}>
                Cancel
              </button>
            </div>
          )}
          {!original && response.state === "error" && (
            <div className="panel">
              <p role="alert">{response.message}</p>
              <button className="line-btn" onClick={planner.retry}>
                Retry
              </button>
            </div>
          )}
          {!original && response.state === "idle" && (
            <button className="primary" onClick={planner.retry}>
              Solve plan
            </button>
          )}
          {plan &&
            (!plan.validated ? (
              <SolveFailure
                plan={plan}
                apply={(r) =>
                  change(
                    settingsSchema.parse({ ...inputs.settings, ...r.settings }),
                  )
                }
              />
            ) : (
              <>
                <Summary plan={plan} remaining={remaining} />
                {!original && baseline && (
                  <PlanDiff base={baseline.result} next={plan} />
                )}
                {children ? (
                  children({ plan, inputs: shown, change, frozen: original })
                ) : (
                  <TermBoard
                    plan={plan}
                    inputs={shown}
                    baseline={original ? undefined : baseline?.result}
                    degree={degree}
                    change={original ? undefined : change}
                  />
                )}
                <Evidence plan={plan} degree={degree} />
              </>
            ))}
        </div>
      </div>
    </>
  );
}
