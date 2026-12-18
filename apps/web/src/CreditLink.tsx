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
      {entry.edition} · Published hours {entry.hours.join(", ")}
    </small>
  );
}
