import { ExternalLink } from "lucide-react";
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
            : record.approvals[number - 1]?.kind === "repeat"
              ? "Additional topic override"
              : "Department permission"}
        </li>
      ))}
    </ul>
  );
}

export function RegistrationSources({ proof }: { proof: Schema["Evidence"] }) {
  return (
    <>
      {proof.notes.map((note) => (
        <p className="notice" key={note}>
          {note}
        </p>
      ))}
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
        <div className="registration-source" key={source.source_id}>
          <a href={source.url} target="_blank" rel="noreferrer">
            {source.locator} <ExternalLink size={14} />
          </a>
          {source.source_id.startsWith("owl.") &&
            !proof.notes.includes(source.finding) &&
            (source.review_state === "conflict" ? (
              <details>
                <summary>What differs in {source.effective_from}?</summary>
                <p>{source.finding}</p>
              </details>
            ) : (
              <small>{source.finding}</small>
            ))}
        </div>
      ))}
    </>
  );
}
