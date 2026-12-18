import {
  BadgeCheck,
  CircleAlert,
  ExternalLink,
  ListChecks,
} from "lucide-react";
import { plannedAttempts } from "./gpaModel";
import { metrics, type Inputs, type Plan } from "./planModel";
import type { Schema } from "./profile";
import { CoreReview, KCreditReview, Requirement } from "./Audit";

function Messages({ items }: { items?: string[] }) {
  return items?.length ? (
    <ul>
      {items.map((text, i) => (
        <li key={i}>{text}</li>
      ))}
    </ul>
  ) : null;
}
export function SolveFailure({
  plan,
  apply,
}: {
  plan: Plan;
  apply: (change: Schema["Repair"]) => void;
}) {
  return (
    <section className="panel solve-failure">
      <h2 role="status">
        <CircleAlert />
        {plan.label}
      </h2>
      <Messages items={plan.conflicts} />
      <KCreditReview questions={plan.k_credit} />
      <Messages items={plan.limits} />
      {plan.diagnostic && <p>{plan.diagnostic}</p>}
      {plan.status === "timeout" && (
        <p>Try more search time. Nothing has been ruled out.</p>
      )}
      {!!plan.repairs?.length && (
        <>
          <h3>Checked changes</h3>
          <p>Each change was solved separately. Choose one to try it.</p>
          {plan.repairs.map((r) => (
            <button
              key={r.change}
              className="line-btn"
              onClick={() => apply(r)}
            >
              {r.change} → {r.finish ?? "Already covered"}
            </button>
          ))}
        </>
      )}
    </section>
  );
}
export function Summary({
  plan,
  sources,
  remaining,
}: {
  plan: Plan;
  sources: Schema["Source"][];
  remaining?: number;
}) {
  const rows = plan.assignments ?? [];
  const first = rows.find(
    (a) =>
      a.offering.state !== "scheduled" ||
      a.enrollment.coverage !== "current" ||
      !plan.complete_weeks?.includes(a.attempt.term),
  );
  const outstanding = plan.checks?.filter((c) => c.state === "unmet") ?? [];
  return (
    <section className="plan-summary panel">
      <div className="summary-head">
        <div>
          <small>{plan.label}</small>
          <h2 role="status">{plan.finish ?? "Coursework covered"}</h2>
        </div>
        <div>
          <b>{remaining ?? "–"} credits left</b>
          <small>In posted audit</small>
        </div>
        <div>
          <b>
            {rows.length ? (
              <>
                {plan.complete_weeks?.length ?? 0} /{" "}
                {Object.values(plan.loads ?? {}).filter((h) => h > 0).length}{" "}
                terms timed
              </>
            ) : (
              "No new classes"
            )}
          </b>
          <small>
            <BadgeCheck size={15} /> Plan independently checked
          </small>
        </div>
      </div>
      {plan.finish && plan.loads?.[plan.finish] === 0 && (
        <p className="notice">
          Completion depends on a documented degree decision in {plan.finish}.
          Confirm its effective date with KSU. No classes are needed that term.
        </p>
      )}
      {!!plan.travel_review_terms?.length && (
        <p className="notice">
          Check travel to and from work in {plan.travel_review_terms.join(", ")}
          .
        </p>
      )}
      {first && (
        <p>
          Check {first.attempt.course} for {first.attempt.term} first.{" "}
          {first.attempt.origin === "transfer"
            ? "Confirm transfer credit and the outside class schedule."
            : first.enrollment.coverage === "current"
              ? "Confirm sections, seats and times."
              : "Confirm current registration rules."}
        </p>
      )}
      <CoreReview view={plan.audit} sources={sources} />
      <KCreditReview questions={plan.k_credit} />
      {outstanding.map((c) => (
        <p key={c.id} className="notice">
          <b>{c.title}</b> · {c.detail}
        </p>
      ))}
    </section>
  );
}
export function Evidence({
  plan,
  degree,
  inputs,
}: {
  plan: Plan;
  inputs: Inputs;
  degree: Schema["Edition"];
}) {
  const v = plan.version;
  const attempts = plannedAttempts(inputs, plan.assignments ?? []);
  return (
    <section className="panel solve-evidence">
      <h2>
        <ListChecks /> Evidence and limits
      </h2>
      <Messages items={plan.assumptions} />
      <details>
        <summary>Search and proof</summary>
        <p>
          {v.solver} · {plan.solve_seconds} s elapsed · {v.time_limit} s search
          limit · seed {v.seed}.
        </p>
        <p>
          Objectives run in the order below. Each bound applies after fixing the
          proven earlier choices. Lower is better.
        </p>
        <div className="proof-list">
          {plan.objectives?.map((o) => (
            <div key={o.metric}>
              <span>{metrics[o.metric] ?? o.metric}</span>
              <b>{o.value}</b>
              <span>{o.proven ? "Proven" : "Bound " + o.bound}</span>
            </div>
          ))}
        </div>
        <p>
          Trip and gap totals cover only known meetings and work. Each missed
          start or campus preference costs one point per meeting pattern. Each
          weekday to avoid costs one point per pattern with an actual class that
          day. Each missed delivery preference, active summer you wanted to
          avoid or missing travel minute costs one point.
          {inputs.settings.prefer_program &&
            degree.rules.some((r) => r.guidance) &&
            " Each core requirement that uses new work outside BSCS guidance costs one point. Previously recorded work alone adds no penalty."}
        </p>
        <p>
          A course counts once toward uncertainty if it has an advising caution,
          provisional rules, an unknown or assumed offering, or a section
          without open status or known timing. A forecast leaves seats and times
          unconfirmed. When every other score ties, GradGraph prefers fewer new
          hours repeating courses already credited before the planning period.
        </p>
        <Messages items={plan.limits} />
        <small>
          Degree {v.degree} · registration {v.registration} · forecast{" "}
          {v.forecast} · sections {v.sections ?? "none"} · policy {v.policies}
        </small>
      </details>
      <details>
        <summary>
          Projected allocation · {plan.audit?.applied} / 120 credits
        </summary>
        <p>
          The solver can reassign completed hours while choosing future courses.
          This ledger assumes the listed grades.
        </p>
        {plan.audit?.progress.map((p) => (
          <Requirement
            key={p.rule.id}
            item={p}
            sources={degree.sources}
            attempts={attempts}
          />
        ))}
        <Messages items={plan.audit?.review} />
      </details>
      <details>
        <summary>
          Graduation checks ·{" "}
          {plan.checks?.filter((c) => c.state !== "met").length} to review
        </summary>
        {plan.checks?.map((c) => (
          <p key={c.id}>
            <b>
              {c.title} · {c.state}
            </b>
            <br />
            {c.detail}{" "}
            <a href={c.source} target="_blank" rel="noreferrer">
              Source <ExternalLink size={12} />
            </a>
          </p>
        ))}
      </details>
    </section>
  );
}
