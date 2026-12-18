import { useState } from "react";
import {
  BookOpenCheck,
  ExternalLink,
  CircleCheck,
  CircleDashed,
  CircleHelp,
} from "lucide-react";
import { CreditChecks } from "./CreditChecks";
import { CreditLink, type CreditSources } from "./CreditLink";
import { pendingGrade } from "./gpaModel";
import type { Schema } from "./profile";

export const requirementGroups: Record<Schema["Rule"]["group"], string> = {
  core: "General education",
  field: "Field of study",
  major: "Major requirements",
  additional: "Additional requirements",
  electives: "Major electives or concentration",
  free: "Free electives",
};

function State({ state }: { state: string }) {
  const icon =
    state === "met" ? (
      <CircleCheck />
    ) : state === "review" ? (
      <CircleHelp />
    ) : (
      <CircleDashed />
    );
  return (
    <span className={"state " + state}>
      {icon}
      {state === "met"
        ? "Met"
        : state === "unmet"
          ? "Missing"
          : state === "review"
            ? "Review"
            : "Waived"}
    </span>
  );
}

type Attempts = ReadonlyMap<string, Schema["Attempt"]>;

function creditLabel(row: Schema["Attempt"] | undefined, code?: string) {
  if (!row) return code ?? "Unmatched attempt";
  const posted = row.status === "completed";
  const grade = !posted && pendingGrade(row.grade) ? "B" : row.grade;
  return [
    row.course,
    row.term,
    grade,
    posted ? "Posted" : "Projected",
    row.origin === "KSU" ? "" : row.origin,
    row.topic,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function CoreReview({
  view,
  sources,
}: {
  view?: Schema["AuditView"] | null;
  sources: Schema["Source"][];
}) {
  if (!view?.guidance?.length) return null;
  return (
    <details className="core-guidance">
      <summary>Eligible core choices outside BSCS guidance</summary>
      {view.guidance.map((note) => {
        const source = sources.find((s) => s.source_id === note.source_id);
        return (
          <p key={note.rule_id}>
            <b>{note.courses.join(", ")}</b> · {note.text}{" "}
            {source && (
              <a href={source.url} target="_blank" rel="noreferrer">
                {source.edition} program <ExternalLink size={13} />
              </a>
            )}
          </p>
        );
      })}
      <p>
        These courses count in this audit. Ask your advisor about the selection
        before changing your schedule.
      </p>
    </details>
  );
}

export function KCreditReview({
  questions,
}: {
  questions?: Schema["KCreditQuestion"][];
}) {
  if (!questions?.length) return null;
  const targets = questions.flatMap((q) => q.targets);
  return (
    <details>
      <summary>
        Check possible K credit for {targets.slice(0, 3).join(", ")}
        {targets.length > 3 ? " and " + (targets.length - 3) + " more" : ""}
      </summary>
      <p>
        No hours added. Check your posted record before repeating or signing up
        for these courses. Prior attempts, including withdrawals and audits, can
        rule out credit.
      </p>
      {questions.map((q) => (
        <p key={q.course}>
          <b>{q.course}</b> may support K credit for {q.targets.join(", ")}.{" "}
          {q.detail}{" "}
          <a href={q.source.url} target="_blank" rel="noreferrer">
            {q.source.edition} · {q.source.locator}
            <ExternalLink size={14} />
          </a>
        </p>
      ))}
      <p>
        Enter each posted award in Record with grade K. Confirm any grade
        minimum separately with KSU.
      </p>
    </details>
  );
}

export function Requirement({
  item,
  sources,
  attempts,
  credits,
}: {
  attempts: Attempts;
  credits?: CreditSources;
  item: Schema["Progress"];
  sources: Schema["Source"][];
}) {
  const rule = item.rule;
  const source = sources.find((s) => s.source_id === rule.source_id);
  const programSource = sources.find(
    (s) => s.source_id === rule.program_source_id,
  );
  const gradeSource = sources.find((s) => s.source_id === rule.grade_source_id);
  const bundles = rule.bundles ?? [];
  const choices = rule.courses ?? [];
  const replacement = Object.values(rule.waiver_hours ?? {}).reduce(
    (total, n) => total + n,
    0,
  );
  return (
    <details className="requirement">
      <summary>
        <span>{rule.title}</span>
        <b>
          {item.state === "waived"
            ? "0 cr earned"
            : `${item.applied} / ${rule.hours} cr`}
        </b>
        <State state={item.state} />
      </summary>
      <div className="trace">
        {replacement > 0 && (
          <p className="note">
            {rule.hours > replacement
              ? `${rule.hours - replacement} published free-elective credits plus `
              : ""}
            {replacement} replacement {replacement === 1 ? "credit" : "credits"}{" "}
            for waived requirements. Each eligible course counts once toward
            this combined total. Confirm the replacement courses with advising.
          </p>
        )}
        {item.waiver_approval && (
          <p className="note">
            Approval {item.waiver_approval} waives this requirement and awards
            no credit. The degree still needs {rule.hours} replacement{" "}
            {rule.hours === 1 ? "credit" : "credits"} under Free electives to
            reach 120.
          </p>
        )}
        <p>
          {item.progression_approval ? (
            <>
              Published minimum grade {rule.grade}. Approval{" "}
              {item.progression_approval} permits C for this requirement.
              Registration minimums still apply.
            </>
          ) : (
            <>Minimum grade {rule.grade}.</>
          )}{" "}
          {gradeSource ? (
            <a href={gradeSource.url} target="_blank" rel="noreferrer">
              {gradeSource.edition} grade rule <ExternalLink size={14} />
            </a>
          ) : (
            "Confirm this threshold with KSU."
          )}{" "}
          {rule.count && "Choose " + rule.count + " courses."}{" "}
          {rule.min_cs > 0 &&
            "At least " +
              rule.min_cs +
              " upper-level CS hours. Up to " +
              rule.max_other +
              " other approved hours."}
          {rule.donor && "Use only real surplus from " + rule.donor + "."}
          {rule.group === "free" &&
            "Eligible courses at the 1000 to 4000 level."}
        </p>
        {choices.length > 1 && <p>Options · {choices.join(", ")}</p>}
        {rule.lab_route && (
          <details>
            <summary>Additional one-credit lab option</summary>
            <p>
              The core lists one-credit labs as additional coursework. Confirm
              with advising before using three of them after a four-credit lab
              or pair. Seven hours leave no science surplus for the major.
            </p>
            <ul className="options">
              {rule.lab_route.four_hour.map((first) => (
                <li key={first.join()}>{first.join(" + ")}</li>
              ))}
            </ul>
            <p>Additional labs · {rule.lab_route.one_hour.join(", ")}</p>
          </details>
        )}
        {bundles.length > 0 && (
          <details>
            <summary>Approved combinations ({bundles.length})</summary>
            <ul className="options">
              {bundles.map((b, i) => (
                <li key={i}>{b.join(" + ")}</li>
              ))}
            </ul>
          </details>
        )}
        {!!rule.topic_for?.length && (
          <p>
            Document the concentration topic for {rule.topic_for.join(" and ")}.
          </p>
        )}
        {item.evidence.map((a, i) => (
          <p key={i}>
            <b>{creditLabel(attempts.get(a.attempt_id), a.course)}</b>
            {a.applied_as !== a.course && " as " + a.applied_as} · {a.hours} cr
            · {a.reason}
            {a.topic_approval && " · Topic approval " + a.topic_approval}
            {a.substitution && (
              <>
                {" · Approval " + a.substitution.approval}
                {a.substitution.attempt_ids.length > 1 &&
                  " requires " +
                    a.substitution.attempt_ids
                      .map((id) => creditLabel(attempts.get(id)))
                      .join(" and ")}
              </>
            )}
            {a.authorization && " · " + a.authorization}
            {credits?.has(a.attempt_id) && (
              <>
                <br />
                <CreditLink entry={credits.get(a.attempt_id)} />
              </>
            )}
          </p>
        ))}
        {item.issues.map((issue, i) => (
          <p className="note" key={i}>
            {issue}
          </p>
        ))}
        {programSource && (
          <p>
            <a href={programSource.url} target="_blank" rel="noreferrer">
              {programSource.edition} BSCS requirements{" "}
              <ExternalLink size={14} />
            </a>{" "}
            {programSource.finding}
          </p>
        )}
        {source && (
          <a href={source.url} target="_blank" rel="noreferrer">
            {source.edition} · {rule.locator}
            <ExternalLink size={14} />
          </a>
        )}
      </div>
    </details>
  );
}

export function Audit({
  result,
  rows,
}: {
  result: Schema["AuditResult"];
  rows: Schema["Attempt"][];
}) {
  const attempts: Attempts = new Map(rows.map((a) => [a.id, a]));
  const credits = new Map(Object.entries(result.credit_sources));
  const [project, setProject] = useState(false);
  const view =
    project && result.conditional ? result.conditional : result.posted;
  return (
    <div className="results">
      <section className="panel">
        <div className="row">
          <h2>
            <BookOpenCheck />
            Degree audit
          </h2>
          {result.conditional && (
            <label>
              <input
                type="checkbox"
                checked={project}
                onChange={(e) => setProject(e.target.checked)}
              />
              Include projected work
            </label>
          )}
        </div>
        <div className="summary-total" aria-live="polite">
          <b>{view.applied} / 120</b> credits applied ·{" "}
          {view.complete
            ? "Coursework complete"
            : view.remaining + " credits remaining"}
        </div>
        <progress max="120" value={view.applied} aria-label="Credits applied" />
        <div className="facts">
          {Object.entries({
            Attempted: result.posted.attempted,
            Earned: result.posted.earned,
            "In progress": result.posted.in_progress,
            Resident: result.posted.resident,
            ...(view === result.conditional
              ? {
                  "Projected earned": view.earned,
                  "Projected resident": view.resident,
                }
              : {}),
            [view === result.conditional ? "Projected unused" : "Unused"]:
              view.unused.reduce((n, x) => n + x.hours, 0),
          }).map(([label, n]) => (
            <div key={label}>
              <b>{n}</b>
              {label}
            </div>
          ))}
        </div>
        {view === result.conditional && (
          <p className="note">
            This preview assumes B for unposted courses with no grade, I, IP or
            NR. Graduation checks below use posted work. Plan grade overrides
            apply separately.
          </p>
        )}
        {!view.validated && (
          <p role="alert">
            No validated allocation. Check the record and any locks.
          </p>
        )}
        {view.review.map((x, i) => (
          <p className="note" key={i}>
            {x}
          </p>
        ))}
        <CoreReview view={view} sources={result.sources} />
        <KCreditReview questions={result.k_credit} />
        {view.unused.length > 0 && (
          <details>
            <summary>Unused credit</summary>
            {view.unused.map((x) => (
              <p key={x.attempt_id}>
                {creditLabel(attempts.get(x.attempt_id))} · {x.hours} cr ·{" "}
                {x.reason}
                {credits.has(x.attempt_id) && (
                  <>
                    <br />
                    <CreditLink entry={credits.get(x.attempt_id)} />
                  </>
                )}
              </p>
            ))}
          </details>
        )}
      </section>
      {Object.entries(requirementGroups).map(([group, title]) => {
        const rows = view.progress.filter((p) => p.rule.group === group);
        if (!rows.length) return null;
        return (
          <section className="panel" key={group}>
            <div className="row">
              <h2>{title}</h2>
              <span className="tag">
                {rows.reduce((t, r) => t + r.applied, 0)} /{" "}
                {rows.reduce((t, r) => t + r.applied + r.missing, 0)} cr
              </span>
            </div>
            {rows.map((r) => (
              <Requirement
                key={r.rule.id}
                item={r}
                sources={result.sources}
                credits={credits}
                attempts={attempts}
              />
            ))}
          </section>
        );
      })}
      <section className="panel">
        <h2>Graduation checks</h2>
        <p>
          Projected under the 2026-2027 policy. Confirm graduation with KSU.
        </p>
        {result.checks.map((c) => (
          <details key={c.id} className="requirement">
            <summary>
              <span>{c.title}</span>
              <State state={c.state} />
            </summary>
            <div className="trace">
              <p>{c.detail}</p>
              <a href={c.source} target="_blank" rel="noreferrer">
                KSU policy <ExternalLink size={14} />
              </a>
            </div>
          </details>
        ))}
      </section>
      <section className="panel">
        <h2>Sources and assumptions</h2>
        <CreditChecks year={result.year} version={result.version} />
        {result.notes.map((n, i) => (
          <p key={i}>{n}</p>
        ))}
        <p>Degree revision {result.version}</p>
        {result.sources.map((s) => (
          <p key={s.source_id}>
            <a href={s.url} target="_blank" rel="noreferrer">
              {s.locator}
              <ExternalLink size={14} />
            </a>{" "}
            · {s.retrieved_at?.slice(0, 10)}
            <br />
            {s.finding}
          </p>
        ))}
      </section>
    </div>
  );
}
