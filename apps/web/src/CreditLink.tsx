import type { Schema } from "./profile";

export type CreditSources = ReadonlyMap<string, Schema["CreditCitation"]>;

export function CreditLimits({
  entry,
}: {
  entry: { business_url?: string | null; non_stem_url?: string | null };
}) {
  const url = entry.non_stem_url ?? entry.business_url;
  if (!url) return null;
  return (
    <>
      {" · "}
      <a href={url} target="_blank" rel="noreferrer">
        {entry.non_stem_url
          ? "Excludes STEM majors"
          : "Limited to BBA business electives"}
      </a>
    </>
  );
}

export function TopicCreditLink({
  listing,
}: {
  listing: Schema["TopicHours"];
}) {
  return (
    <a href={listing.url} target="_blank" rel="noreferrer">
      Owl Express · {listing.hours.join(", ")} hours
    </a>
  );
}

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
      {entry.semester && (
        <>
          {" · "}
          <TopicCreditLink listing={entry.semester} />
        </>
      )}
      <CreditLimits entry={entry} />
    </small>
  );
}
