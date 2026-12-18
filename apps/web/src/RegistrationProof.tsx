import { timingLabel } from "./graphModel";
import type { Profile, Schema } from "./profile";

export function RegistrationProof({
  proof,
  record,
}: {
  proof: Schema["Evidence"];
  record: Profile;
}) {
  const matches = proof.matches ?? [];
  const clearances = proof.clearances ?? [];
  if (!matches.length && !clearances.length) {
    return proof.used.length ? (
      <small>Used {proof.used.join(", ")}</small>
    ) : null;
  }
  return (
    <ul aria-label="Registration evidence">
      {matches.map((m, index) => {
        const posted = record.attempts.some(
          (a) => a.id === m.attempt_id && a.status === "completed",
        );
        return (
          <li key={index}>
            <b>{m.course}</b> · {m.term} · {m.grade ?? "Grade pending"} ·{" "}
            {posted ? "Posted" : "Projected"} ·{" "}
            {m.term === proof.term
              ? "Same-term enrollment"
              : `${timingLabel(m.timing)} · ${m.minimum_grade} minimum`}
            {m.approval && ` · Approval ${m.approval} for ${m.required}`}
          </li>
        );
      })}
      {clearances.map((number) => (
        <li key={"approval-" + number}>
          Approval {number} ·{" "}
          {record.approvals[number - 1]?.kind === "pairing"
            ? "Paired registration exception"
            : "Department permission"}
        </li>
      ))}
    </ul>
  );
}
