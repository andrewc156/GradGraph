import { useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  GitBranch,
  CalendarDays,
  Pin,
  RotateCcw,
  SlidersHorizontal,
  ArrowRightLeft,
} from "lucide-react";
import { useApi } from "./client";
import type { components } from "./api.generated";
import fixture from "../../../fixtures/sample.json";
import { changes, terms, termName } from "./sampleModel";

type Request = Required<components["schemas"]["SamplePlan"]>;
type Result = components["schemas"]["SampleResult"];
const initial: Request = {
  kind: "sample",
  summer: true,
  hard_mornings: false,
  work: true,
  pins: {},
  deadline: null,
  caps: fixture.caps,
};
const codes = Object.keys(fixture.courses);
const weekdays = ["M", "Tu", "W", "Th", "F"];
function Week({ plan, work }: { plan: Result; work: boolean }) {
  const section = fixture.sections.find((s) =>
    plan.assignments?.some((a) => a.section === s.id),
  );
  return (
    <section className="panel week">
      <div className="row">
        <h2>
          <CalendarDays /> Spring 2027
        </h2>
        <small>Marietta · Eastern time</small>
      </div>
      <div className="week-grid">
        {weekdays.map((day, i) => (
          <div key={day}>
            <strong>
              {["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"][i]}
            </strong>
            {section?.days.includes(day) && (
              <div className="class-block">
                CS 3305
                <br />
                {section.start} to {section.end}
              </div>
            )}
            {work && fixture.work.days.includes(day) && (
              <div className="work-block">
                Work
                <br />
                12:00 to 17:00
              </div>
            )}
          </div>
        ))}
      </div>
      <small>
        Only CS 3305 has sample sections. Later terms depend on future
        schedules.
      </small>
    </section>
  );
}

export function Sample({ moved }: { moved: boolean }) {
  const [request, setRequest] = useState<Request>(
    moved ? { ...initial, pins: { "CS 3305": 1 } } : initial,
  );
  const [mobileTerm, setMobileTerm] = useState(moved ? 1 : 0);
  const [original, setOriginal] = useState(false);
  const comparing = JSON.stringify(request) !== JSON.stringify(initial);
  const baseline = useApi<Result>("/plans", initial);
  const changedPlan = useApi<Result>("/plans", request, comparing);
  const scenario = comparing ? changedPlan : baseline;
  const result = original ? baseline : scenario;
  const plan = result.state === "ready" ? result.value : null;
  const preview = scenario.state === "ready" ? scenario.value : null;
  const base = baseline.state === "ready" ? baseline.value : null;
  const changed = changes(base?.assignments ?? [], preview?.assignments ?? []);
  const edit = (options: Partial<Request>) => {
    setOriginal(false);
    setRequest({ ...request, ...options });
  };
  function pin(c: string, target: string) {
    const pins = { ...request.pins };
    if (target === "") delete pins[c];
    else {
      pins[c] = Number(target);
      setMobileTerm(Number(target));
    }
    edit({ pins });
  }
  return (
    <main className="workspace">
      <div className="heading">
        <div>
          <div className="eyebrow">Sample student · Synthetic data</div>
          <h1>Semester plan</h1>
        </div>
        <div className="actions">
          {comparing && (
            <button
              className="line-btn"
              onClick={() => {
                setRequest(initial);
                setOriginal(false);
                setMobileTerm(0);
              }}
            >
              <RotateCcw size={16} />
              Restore original
            </button>
          )}
          <button
            className="primary"
            disabled={request.pins["CS 3305"] === 1 && !original}
            onClick={() => pin("CS 3305", "1")}
          >
            Move CS 3305 to summer <ArrowRight size={17} />
          </button>
        </div>
      </div>
      {comparing && (
        <div className="compare-switch" aria-label="Compare plans">
          <button onClick={() => setOriginal(true)} aria-pressed={original}>
            Original <b>{base && termName(base.finish ?? null)}</b>
          </button>
          <ArrowRightLeft size={17} />
          <button onClick={() => setOriginal(false)} aria-pressed={!original}>
            What if <b>{preview && termName(preview.finish ?? null)}</b>
          </button>
          {preview?.validated && <small>{changed.length} courses moved</small>}
        </div>
      )}
      <div className="dashboard">
        <aside className="panel settings">
          <h2>
            <SlidersHorizontal /> Plan settings
          </h2>
          <fieldset disabled={original}>
            <legend>Preferences</legend>
            <label>
              <input
                type="checkbox"
                checked={request.summer}
                onChange={(e) => edit({ summer: e.target.checked })}
              />
              Allow summer courses
            </label>
            <label>
              <input
                type="checkbox"
                checked={request.work}
                onChange={(e) => edit({ work: e.target.checked })}
              />
              Keep 10 hours of work
            </label>
            <label>
              <input
                type="checkbox"
                checked={request.hard_mornings}
                onChange={(e) => edit({ hard_mornings: e.target.checked })}
              />
              Require starts at 10:00 or later
            </label>
            <small>When off, late starts are a preference.</small>
            <label className="stack">
              Finish by
              <select
                value={request.deadline ?? ""}
                onChange={(e) =>
                  edit({
                    deadline:
                      e.target.value === "" ? null : Number(e.target.value),
                  })
                }
              >
                <option value="">No deadline</option>
                {terms.map((t, i) => (
                  <option key={t} value={i}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
          </fieldset>
          <details>
            <summary>Term credit limits</summary>
            {terms.map((t, i) => (
              <label key={t} className="row">
                {t}
                <input
                  type="number"
                  min="0"
                  max="18"
                  disabled={original}
                  value={request.caps[i]}
                  onChange={(e) =>
                    edit({
                      caps: request.caps.map((c, j) =>
                        i === j
                          ? Math.min(
                              18,
                              Math.max(0, Math.trunc(Number(e.target.value))),
                            )
                          : c,
                      ),
                    })
                  }
                />
              </label>
            ))}
          </details>
          {Object.keys(request.pins).length > 0 && (
            <div>
              <h3>Locked courses</h3>
              {Object.entries(request.pins).map(([c, t]) => (
                <button
                  key={c}
                  disabled={original}
                  className="plain unpin"
                  onClick={() => pin(c, "")}
                >
                  <Pin size={14} />
                  Unlock {c} · {terms[t]}
                </button>
              ))}
            </div>
          )}
          <small>
            102 credits assumed complete. The six remaining courses total 18
            credits.
          </small>
        </aside>
        <div className="results">
          <section className="panel outcome" aria-live="polite">
            {result.state === "loading" ? (
              <p>Checking placements…</p>
            ) : result.state === "error" ? (
              <p role="alert">{result.message}</p>
            ) : (
              plan && (
                <>
                  <div className="row">
                    <div>
                      <small>
                        {plan.status === "optimal"
                          ? "Earliest finish under sample assumptions"
                          : "Plan result"}
                      </small>
                      <h2 data-testid="finish">
                        {plan.validated
                          ? termName(plan.finish ?? null)
                          : plan.status === "infeasible"
                            ? "No feasible plan"
                            : "No verified result"}
                      </h2>
                    </div>
                    {plan.validated ? (
                      <span className="tag verified">
                        <CheckCircle2 size={15} />
                        Checked
                      </span>
                    ) : (
                      <CircleAlert size={24} />
                    )}
                  </div>
                  <p>{plan.explanation}</p>
                  {!!plan.conflicts?.length && (
                    <p>
                      <b>Conflicting constraints</b> ·{" "}
                      {plan.conflicts.join(" · ")}
                    </p>
                  )}
                  {plan.repair_finish != null && (
                    <button
                      className="line-btn"
                      onClick={() => edit({ hard_mornings: false })}
                    >
                      Allow early starts
                    </button>
                  )}
                  <details>
                    <summary>
                      <GitBranch size={15} /> Prerequisites and evidence
                    </summary>
                    {codes.map((code) => (
                      <p key={code}>
                        <b>{code}</b> needs{" "}
                        {fixture.rules
                          .filter((r) => r.course === code)
                          .map(
                            (r) =>
                              r.before +
                              (fixture.satisfied.includes(r.before)
                                ? " (complete)"
                                : r.kind === "by"
                                  ? " (earlier or same term)"
                                  : " (earlier)"),
                          )
                          .join(", ")}
                        .
                      </p>
                    ))}
                    <small>
                      {plan.fixture_version} · {plan.rule_ids?.join(" · ")}
                    </small>
                  </details>
                </>
              )
            )}
          </section>
          {plan?.validated && (
            <>
              <label className="mobile-term">
                Term{" "}
                <select
                  value={mobileTerm}
                  onChange={(e) => setMobileTerm(Number(e.target.value))}
                >
                  {terms.map((t, i) => (
                    <option value={i} key={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <div className="term-grid">
                {terms.map((t, i) => {
                  const rows =
                    plan.assignments?.filter((a) => a.term === i) ?? [];
                  const settings = original ? initial : request;
                  return (
                    <section
                      key={t}
                      className={"term " + (i === mobileTerm ? "visible" : "")}
                    >
                      <h3>{t}</h3>
                      <small>
                        {rows.reduce((n, a) => n + a.credits, 0)} /{" "}
                        {settings.caps[i]} credits
                      </small>
                      {rows.map((row) => {
                        const moved = !original && changed.includes(row.course);
                        return (
                          <article
                            className={"course " + (moved ? "moved" : "")}
                            key={row.course}
                          >
                            <strong>{row.course}</strong>
                            <span>{row.title}</span>
                            <small>{row.credits} cr · Major</small>
                            <small>{row.section ?? "Conditional"}</small>
                            {moved && (
                              <small className="delta">
                                Was{" "}
                                {termName(
                                  base?.assignments?.find(
                                    (a) => a.course === row.course,
                                  )?.term ?? null,
                                )}
                              </small>
                            )}
                            {!original && (
                              <details className="move">
                                <summary aria-label={"Move " + row.course}>
                                  Move {row.course}
                                </summary>
                                {terms.map((term, j) => (
                                  <button
                                    className="plain"
                                    key={term}
                                    onClick={() => pin(row.course, String(j))}
                                  >
                                    {term}
                                  </button>
                                ))}
                                <button
                                  className="plain"
                                  onClick={() => pin(row.course, "")}
                                >
                                  Choose automatically
                                </button>
                              </details>
                            )}
                          </article>
                        );
                      })}
                      {!rows.length && (
                        <div className="empty">
                          {i === 1 && !settings.summer
                            ? "Summer off"
                            : "No courses"}
                        </div>
                      )}
                    </section>
                  );
                })}
              </div>
              <Week plan={plan} work={original || request.work} />
            </>
          )}
        </div>
      </div>
    </main>
  );
}
