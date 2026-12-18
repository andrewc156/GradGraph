import { useState } from "react";
import { GitBranch, ExternalLink } from "lucide-react";
import { RegistrationProof, RegistrationSources } from "./RegistrationProof";
import { DependencyGraph } from "./DependencyGraph";
import { DeltaFacts } from "./Alternatives";
import { useApi } from "./client";
import { useCalculation } from "./useCalculation";
import { planningTerms, settingsSchema, type Settings } from "./settings";
import type { Inputs, Plan } from "./planModel";
import type { Schema } from "./profile";
import { PlanDiff } from "./PlanDiff";

type Props = {
  inputs: Inputs;
  plan: Plan;
  selected: string;
  onSelect: (code: string) => void;
  onChange?: (s: Settings) => void;
  onMeasure?: (test: Schema["Experiment"], message: string) => void;
  experiments: Schema["Experiment"][];
};
export function GraphPanel({
  inputs,
  plan,
  selected,
  onSelect,
  onChange,
  onMeasure,
  experiments,
}: Props) {
  const book = useApi<Schema["Rulebook"]>("/registration");
  const rows = plan.assignments ?? [];
  const target =
    selected ||
    rows[0]?.attempt.course ||
    inputs.record.attempts[0]?.course ||
    "CS 3305";
  const placement = rows.findLast((a) => a.attempt.course === target);
  const terms = planningTerms(inputs.settings);
  const [chosen, setTerm] = useState("");
  const term = terms.includes(chosen)
    ? chosen
    : (placement?.attempt.term ?? terms[0]);
  const { last, calculate, cancel } = useCalculation<Schema["Explanation"]>(
    "/explain",
    { inputs, target, term },
  );
  const result = last?.value;
  const assessment = result?.action === "why_not" ? result.enrollment : null;
  async function run(
    action: Schema["ExplainRequest"]["action"],
    testTerm = term,
  ) {
    const when = ["why_not", "move"].includes(action) ? testTerm : null;
    const answer = await calculate({
      scenario: inputs,
      course: target,
      action,
      term: when,
    });
    if (
      answer?.delta?.finish_proven &&
      answer.change &&
      (action === "delay" || action === "move" || action === "forbid") &&
      answer.baseline_finish === plan.finish &&
      answer.proposed === placement?.attempt.term
    ) {
      onMeasure?.(
        { action, course: target, term: when },
        answer.change + ". " + answer.summary,
      );
    }
  }
  if (book.state === "loading")
    return <p role="status">Loading registration rules…</p>;
  if (book.state === "error") return <p role="alert">{book.message}</p>;
  const all = [
    ...new Set([
      ...rows.map((a) => a.attempt.course),
      target,
      ...inputs.record.attempts.map((a) => a.course),
      ...Object.keys(book.value.courses),
    ]),
  ];
  const entry = book.value.courses[target];
  const source = entry && book.value.sources[entry.source_id];
  const actionLabel = placement ? "Test a delay" : "Check eligibility";
  const inspected =
    result?.action === "why_not"
      ? rows.find(
          (row) =>
            row.attempt.course === target && row.attempt.term === result.term,
        )
      : undefined;
  const aligned =
    result &&
    result.baseline_finish === plan.finish &&
    result.proposed === ((inspected ?? placement)?.attempt.term ?? null);
  const replay = experiments.find((x) => x.course === target);
  return (
    <section className="panel graph-panel">
      <h2>
        <GitBranch /> Course dependencies
      </h2>
      <p>
        Choose a course to trace its enrollment rules. Test a change to measure
        the effect on your finish.
      </p>
      <div className="graph-controls">
        <label className="stack">
          Course to inspect
          <select
            value={target}
            onChange={(e) => {
              setTerm("");
              onSelect(e.target.value);
            }}
          >
            {all.map((code) => (
              <option key={code} value={code}>
                {code} · {book.value.courses[code]?.title ?? "On record"}
              </option>
            ))}
          </select>
        </label>
        <label className="stack">
          Term to test
          <select value={term} onChange={(e) => setTerm(e.target.value)}>
            {terms.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
      </div>
      {placement && (
        <p>
          <b>{placement.attempt.term}</b> · {placement.reason}.{" "}
          {placement.offering.detail}
        </p>
      )}
      {last?.state === "loading" ? (
        <div className="actions">
          <p role="status">Solving the original and tested scenarios…</p>
          <button className="plain" onClick={cancel}>
            Cancel test
          </button>
        </div>
      ) : (
        <div className="actions">
          <button
            className="dark-btn"
            onClick={() => run(placement ? "delay" : "why_not")}
          >
            {actionLabel}
          </button>
          {placement && (
            <>
              <button className="line-btn" onClick={() => run("forbid")}>
                Forbid this placement
              </button>
              <button
                className="line-btn"
                onClick={() => run("move")}
                disabled={term === placement.attempt.term}
              >
                Test move
              </button>
              <button className="plain" onClick={() => run("why_not")}>
                Why not in {term}?
              </button>
            </>
          )}
          {replay && !result && (
            <button
              className="plain"
              onClick={() => run(replay.action, replay.term ?? term)}
            >
              Recheck saved test
            </button>
          )}
        </div>
      )}
      {last?.message && <p role="alert">{last.message}</p>}
      {result && (
        <div className="measured" aria-label="Test result">
          {result.change && <small>{result.change}</small>}
          <h3 role="status">{result.summary}</h3>
          {!aligned && (
            <p>
              The new baseline differs from the displayed solution. Review the
              results separately before drawing a conclusion.
            </p>
          )}
          {result.action === "why_not" && (
            <>
              <p>{assessment?.condition}</p>
              {assessment && (
                <>
                  <RegistrationProof
                    proof={assessment}
                    record={inputs.record}
                  />
                  <RegistrationSources proof={assessment} />
                </>
              )}
              <p>{result.offering?.detail}</p>
            </>
          )}
          {!!result.issues?.length && (
            <ul>
              {result.issues.map((x, i) => (
                <li key={i}>{x}</li>
              ))}
            </ul>
          )}
          {result.chain?.map((link) => (
            <p key={link.rule_id}>
              <b>
                {link.source} → {link.target}
              </b>{" "}
              · {link.before} → {link.after}
              <br />
              <small>{link.rule_id}</small>
            </p>
          ))}
          {result.delta && <DeltaFacts delta={result.delta} />}
          {aligned && result.result?.validated && (
            <PlanDiff base={plan} next={result.result} />
          )}
          {result.settings && result.result?.validated && onChange && (
            <button
              className="dark-btn"
              onClick={() => onChange(settingsSchema.parse(result.settings))}
            >
              Try tested settings
            </button>
          )}
        </div>
      )}
      <DependencyGraph
        inputs={inputs}
        plan={plan}
        book={book.value}
        selected={target}
        onSelect={(c) => {
          setTerm("");
          onSelect(c);
        }}
        chain={aligned ? (result?.chain ?? []) : []}
      />
      {entry && source && !assessment?.source && (
        <p>
          <a
            target="_blank"
            rel="noreferrer"
            href={entry.detail_url ?? source.url}
          >
            {entry.locator} · {source.edition}
            <ExternalLink size={14} />
          </a>{" "}
          · {entry.coverage.replaceAll("_", " ")}. {entry.note}
        </p>
      )}
    </section>
  );
}
