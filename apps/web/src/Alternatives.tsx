import { GitCompare } from "lucide-react";
import { useCalculation } from "./useCalculation";
import { settingsSchema, type Settings } from "./settings";
import type { Inputs } from "./planModel";
import type { Schema } from "./profile";
import { PlanDiff } from "./PlanDiff";

export function DeltaFacts({ delta }: { delta: Schema["PlanDelta"] }) {
  const stats = [
    ["Calendar terms", delta.terms],
    ["Credits", delta.credits],
    ["Peak credits", delta.peak],
    ["Summer credits", delta.summer_credits],
    ["Credits without meeting times", delta.untimed_hours],
    ["Known meeting weekdays", delta.meeting_days],
    ["Known campus weekdays", delta.campus_days],
    ["Known campus changes", delta.campus_changes],
    ["Known idle minutes", delta.idle_minutes],
  ] as const;
  return (
    <div className="delta-facts">
      <p>{delta.tradeoff}</p>
      <dl>
        {stats.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>
              {value > 0 ? "+" : ""}
              {value}
            </dd>
          </div>
        ))}
      </dl>
      <small>
        Weekdays are summed across terms. Transitions and minutes use actual
        meeting dates.{" "}
        {delta.finish_proven
          ? "Both earliest dates are proven."
          : "These dates reflect the selected objectives and search limits."}
      </small>
      {!!delta.shifts_added.length && (
        <p>New work shifts · {delta.shifts_added.join(", ")}</p>
      )}
      {!!delta.shifts_removed.length && (
        <p>Removed shifts · {delta.shifts_removed.join(", ")}</p>
      )}
    </div>
  );
}
const labels = {
  earliest: "Earliest finish",
  balanced: "Balanced",
  trips: "Fewer trips",
};
const objectives = ["earliest", "balanced", "trips"] as const;
export function Alternatives({
  inputs,
  onChange,
}: {
  inputs: Inputs;
  onChange: (s: Settings) => void;
}) {
  const { calculate, cancel, last } = useCalculation<Schema["ComparedPlans"]>(
    "/compare",
    inputs,
  );
  const settings = inputs.settings;
  function run() {
    void calculate({
      kind: "scenarios",
      scenario: inputs,
      alternatives: objectives
        .filter((o) => o !== settings.objective)
        .map((objective) => ({
          label: labels[objective],
          settings: { ...settings, objective },
        })),
    });
  }
  const result = last?.value;
  return (
    <section className="panel alternatives">
      <h2>
        <GitCompare /> Other ways to finish
      </h2>
      <p>
        {settings.deadline
          ? "Compare the same dates, work and credit limits through " +
            settings.deadline +
            ". Only the objective changes."
          : "Set a deadline in Plan and deadline to compare Balanced, Fewer trips and Earliest finish."}
      </p>
      {last?.state === "loading" ? (
        <div className="actions">
          <span role="status">Solving alternative objectives…</span>
          <button className="line-btn" onClick={cancel}>
            Cancel
          </button>
        </div>
      ) : (
        <button
          className="line-btn"
          disabled={!settings.deadline}
          onClick={run}
        >
          Compare objectives
        </button>
      )}
      {last?.message && <p role="alert">{last.message}</p>}
      {result && (
        <>
          <p>
            <b>
              {labels[settings.objective]} ·{" "}
              {result.reference.finish ?? result.reference.label}
            </b>
          </p>
          {result.alternatives.map((a) => (
            <div className="alternative" key={a.variant.label}>
              <h3>
                {a.variant.label} · {a.result.finish ?? a.result.label}
              </h3>
              {a.delta && (
                <>
                  <DeltaFacts delta={a.delta} />
                  <PlanDiff base={result.reference} next={a.result} />
                </>
              )}
              {!a.result.validated && (
                <p>{a.result.conflicts?.join(" ") || a.result.label}</p>
              )}
              {a.result.validated && (
                <button
                  className="dark-btn"
                  onClick={() =>
                    onChange(settingsSchema.parse(a.variant.settings))
                  }
                >
                  Try {a.variant.label}
                </button>
              )}
            </div>
          ))}
          {!!result.duplicates.length && (
            <p>
              {result.duplicates.join(", ")} produced a schedule already shown.
            </p>
          )}
          <small>
            Fewer trips first minimizes credits without known meeting times.
            Confirm missing sections before relying on a travel comparison.
          </small>
        </>
      )}
    </section>
  );
}
