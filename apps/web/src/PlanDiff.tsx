import { changes, type Placement, type Plan } from "./planModel";
function line(a: Placement | undefined, showCode: boolean) {
  return a
    ? [
        showCode && a.attempt.course,
        a.attempt.topic,
        a.attempt.term,
        a.crn,
        a.attempt.credits + " cr",
      ]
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
          <b>{x.after?.attempt.course ?? x.before?.attempt.course}</b>{" "}
          {line(
            x.before,
            Boolean(
              x.after && x.before?.attempt.course !== x.after.attempt.course,
            ),
          )}{" "}
          → {line(x.after, false)}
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
