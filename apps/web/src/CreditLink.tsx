import type { Schema } from "./profile";

export type CreditSources = ReadonlyMap<string, Schema["CreditCitation"]>;

export function CreditLink({ entry }: { entry?: Schema["CreditCitation"] }) {
  if (!entry) return null;
  return (
    <small>
      <a href={entry.url} target="_blank" rel="noreferrer">
        {entry.title} · KSU course entry
      </a>
      {" · "}
      {entry.edition} ·{" "}
      {entry.hours.length
        ? "Published hours " + entry.hours.join(", ")
        : "Confirm the credit amount with KSU"}
    </small>
  );
}
