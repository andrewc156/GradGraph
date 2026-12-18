import { useState, type DragEvent } from "react";
import {
  ArrowRightLeft,
  BookOpen,
  CalendarCheck,
  ChevronRight,
  Clock3,
  ExternalLink,
  Pin,
  X,
} from "lucide-react";
import { plannedAttempts } from "./gpaModel";
import { RegistrationProof } from "./RegistrationProof";
import { Requirement, requirementGroups } from "./Audit";
import {
  activeTerms,
  changes,
  identity,
  move,
  type Inputs,
  type Plan,
  type Placement,
} from "./planModel";
import { planningTerms, type Settings } from "./settings";
import type { Schema } from "./profile";

const offeringNames = {
  scheduled: "Section listed",
  forecast: "Forecast",
  unknown: "Unknown",
  assumed: "Assumed",
  not_expected: "Not expected",
};
type BoardProps = {
  plan: Plan;
  inputs: Inputs;
  baseline?: Plan;
  degree: Schema["Edition"];
  change?: (s: Settings) => void;
  select?: (code: string) => void;
  mobileTerm?: string;
  setMobileTerm: (term: string) => void;
};
function Detail({
  item,
  inputs,
  plan,
  degree,
  close,
  select,
}: { item: Placement; close: () => void } & Pick<
  BoardProps,
  "inputs" | "plan" | "degree" | "select"
>) {
  const row = item.attempt;
  const rules =
    plan.audit?.progress.filter((p) => item.requirements.includes(p.rule.id)) ??
    [];
  const proof = item.enrollment;
  const attempts = plannedAttempts(inputs, plan.assignments ?? []);
  const section = plan.weeks
    ?.find((w) => w.term === row.term)
    ?.sections.find((s) => s.crn === item.crn);
  return (
    <dialog
      className="course-detail"
      ref={(d) => {
        if (d && !d.open) d.showModal();
      }}
      onClose={close}
      aria-labelledby="placement-title"
    >
      <div className="row">
        <b>
          {row.term} · {row.credits} credits
        </b>
        <button
          aria-label="Close course details"
          className="plain"
          onClick={close}
        >
          <X />
        </button>
      </div>
      <h2 id="placement-title">
        {row.course} · {item.title}
      </h2>
      {row.topic && <p>Topic · {row.topic}</p>}
      <p>
        {item.reason}. Projected grade {row.grade}.
      </p>
      <h3>
        <BookOpen size={16} /> Degree credit
      </h3>
      {rules.length ? (
        rules.map((p) => (
          <Requirement
            key={p.rule.id}
            item={p}
            sources={degree.sources}
            attempts={attempts}
          />
        ))
      ) : (
        <p>Additional enrollment with no hours applied to this degree.</p>
      )}
      <h3>Why this term?</h3>
      <p>
        {proof.condition}
        {proof.condition.endsWith(".") ? "" : "."}
      </p>
      <RegistrationProof proof={proof} record={inputs.record} />
      <small>
        {proof.rule_id} · {proof.coverage.replaceAll("_", " ")}
      </small>
      {proof.source && (
        <p>
          <a href={proof.source.url} target="_blank" rel="noreferrer">
            {proof.source.edition} catalog · {proof.source.locator}{" "}
            <ExternalLink size={14} />
          </a>
        </p>
      )}
      {proof.supplemental?.map((source) => (
        <p key={source.source_id}>
          <a href={source.url} target="_blank" rel="noreferrer">
            {source.locator} <ExternalLink size={14} />
          </a>
          {source.source_id.startsWith("owl.") && (
            <small>{source.finding}</small>
          )}
        </p>
      ))}
      {select && (
        <button
          className="line-btn"
          onClick={() => {
            select(row.course);
            close();
          }}
        >
          View dependency graph
        </button>
      )}
      <h3>
        <Clock3 size={16} /> Offering and registration
      </h3>
      <p>
        <b>
          {offeringNames[item.offering.state]}
          {section ? " · " + section.crn + " · " + section.status : ""}
        </b>
        <br />
        {item.offering.source} {item.offering.snapshot_date}
        <br />
        {item.offering.detail}
      </p>
      {item.section_approval && (
        <p>Section permission · Approval {item.section_approval}</p>
      )}
      {!!item.offering.formats?.length && (
        <small>
          {item.offering.formats
            .map((f) => f.replaceAll("_", " "))
            .join(" or ")}
        </small>
      )}
      {item.warnings
        .filter((x) => x !== item.offering.detail)
        .map((w) => (
          <p className="notice" key={w}>
            {w}
          </p>
        ))}
    </dialog>
  );
}
export function TermBoard({
  plan,
  inputs,
  baseline,
  degree,
  change,
  select,
  mobileTerm,
  setMobileTerm,
}: BoardProps) {
  const [focus, setFocus] = useState<string>();
  const [held, setHeld] = useState<string>();
  const [message, setMessage] = useState("");
  const settings = inputs.settings,
    periods = activeTerms(settings, plan);
  const active =
    mobileTerm && periods.includes(mobileTerm) ? mobileTerm : periods[0];
  const rows = plan.assignments ?? [];
  const detail = rows.find((x) => x.attempt.id === focus);
  const changesById = new Map(
    (baseline ? changes(baseline, plan) : []).map((c) => [c.key, c]),
  );
  function place(course: string, next: string | null) {
    if (!change) return;
    if (
      settings.section_locks[course] &&
      !window.confirm(
        "This change will also release the section lock for " +
          course +
          ". Continue?",
      )
    )
      return;
    if (
      !settings.pins[course] &&
      next &&
      Object.keys(settings.pins).length >= 80
    ) {
      setMessage("Remove a pin before adding another.");
      return;
    }
    setHeld(undefined);
    if (next) setMobileTerm(next);
    change(move(settings, course, next));
  }
  function drop(e: DragEvent, term: string) {
    e.preventDefault();
    if (
      held &&
      rows.some((a) => a.attempt.course === held && a.attempt.term !== term)
    )
      place(held, term);
    setHeld(undefined);
  }
  if (!rows.length)
    return (
      <div className="panel">
        <h2>
          {plan.finish
            ? "Waiting for a degree decision to take effect"
            : "All course slots covered"}
        </h2>
        <p>Review outstanding graduation checks before applying to graduate.</p>
      </div>
    );
  return (
    <section className="board" aria-label="Terms">
      <div className="row board-label">
        <h2>Course plan</h2>
        <small>
          {change ? "Move a course to test a term." : "Frozen comparison"}
        </small>
      </div>
      <label className="mobile-term">
        Term to display
        <select value={active} onChange={(e) => setMobileTerm(e.target.value)}>
          {periods.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
      </label>
      {message && <p role="status">{message}</p>}
      <div className="degree-terms">
        {periods.map((term) => {
          const items = rows.filter((a) => a.attempt.term === term);
          const checked = plan.complete_weeks?.includes(term);
          const unavailable =
            settings.blocked.includes(term) || settings.caps[term] === 0;
          return (
            <section
              key={term}
              aria-label={term}
              className={
                "term" +
                (active === term ? " visible" : "") +
                (held ? " dropping" : "")
              }
              onDragOver={(e) => {
                if (held) e.preventDefault();
              }}
              onDrop={(e) => drop(e, term)}
            >
              <h3>{term}</h3>
              <small>
                {plan.loads?.[term] ?? 0} credits{" "}
                {checked ? (
                  <>
                    <CalendarCheck size={14} /> Timed
                  </>
                ) : items.length ? (
                  "· Conditional"
                ) : (
                  ""
                )}
              </small>
              {!items.length && (
                <div className="empty">
                  {term === plan.finish
                    ? "Degree decision takes effect"
                    : unavailable
                      ? "Skipped"
                      : plan.finish_index != null &&
                          planningTerms(settings).indexOf(term) >
                            plan.finish_index
                        ? "After finish"
                        : "No courses"}
                </div>
              )}
              {items.map((item) => {
                const row = item.attempt;
                const delta = changesById.get(identity(item));
                const fixed = inputs.record.attempts.some(
                  (a) => a.id === row.id,
                );
                const canMove = !!change && !fixed;
                const rule = plan.audit?.progress.find(
                  (p) => p.rule.id === item.requirements[0],
                );
                return (
                  <article
                    className={"course" + (delta ? " moved" : "")}
                    key={row.id}
                    draggable={canMove}
                    onDragStart={(e) => {
                      if (canMove) {
                        e.dataTransfer.effectAllowed = "move";
                        e.dataTransfer.setData("text/plain", row.course);
                        setHeld(row.course);
                      }
                    }}
                    onDragEnd={() => setHeld(undefined)}
                  >
                    {delta && (
                      <small className="delta">
                        {delta.before
                          ? delta.before.attempt.term !== term
                            ? "From " + delta.before.attempt.term
                            : "Changed"
                          : "Added"}
                      </small>
                    )}
                    <button
                      className="course-main plain"
                      aria-label={`Details for ${row.course} ${item.title}${row.topic ? " · " + row.topic : ""}`}
                      onClick={() => setFocus(row.id)}
                    >
                      <span className="row">
                        <b>
                          {row.course}{" "}
                          {settings.pins[row.course] && <Pin size={13} />}
                        </b>
                        <ChevronRight size={15} />
                      </span>
                      <span>{row.topic || item.title}</span>
                    </button>
                    <small>
                      {row.credits} cr ·{" "}
                      {rule?.rule.title.startsWith(row.course + " ·")
                        ? requirementGroups[rule.rule.group]
                        : (rule?.rule.title ?? item.reason)}
                    </small>
                    <small className={"evidence-" + item.offering.state}>
                      {offeringNames[item.offering.state]}
                      {item.crn ? " · " + item.crn : ""}
                    </small>
                    {item.enrollment.coverage !== "current" && (
                      <small>
                        {row.origin === "transfer"
                          ? "Verify transfer and times"
                          : "Check prerequisites"}
                      </small>
                    )}
                    {canMove && (
                      <details className="move">
                        <summary aria-label={"Move " + row.course}>
                          <ArrowRightLeft size={13} /> Move
                        </summary>
                        {periods
                          .filter((t) => t !== term)
                          .map((t) => (
                            <button
                              className="plain"
                              key={t}
                              onClick={() => place(row.course, t)}
                            >
                              {t}
                            </button>
                          ))}
                        {settings.pins[row.course] && (
                          <button
                            className="plain"
                            onClick={() => place(row.course, null)}
                          >
                            Release pin
                          </button>
                        )}
                      </details>
                    )}
                    {fixed && <small>Fixed in record</small>}
                  </article>
                );
              })}
            </section>
          );
        })}
      </div>
      {detail && (
        <Detail
          item={detail}
          inputs={inputs}
          plan={plan}
          degree={degree}
          close={() => setFocus(undefined)}
          select={select}
        />
      )}
    </section>
  );
}
