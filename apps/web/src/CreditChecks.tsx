import { useState } from "react";
import { useApi } from "./client";
import type { Schema } from "./profile";
import { printedHours } from "./recordTypes";

type Comparison = Schema["CreditComparison"];

function CourseHours({ item }: { item: Schema["CourseCheck"] }) {
  const { course, captured, semester } = item;
  const publication = course.detail_url;
  return (
    <div aria-live="polite" aria-atomic="true">
      <p>
        <strong>
          {course.code} · {course.title}
        </strong>
        <br />
        Catalog · {printedHours(course).join(", ")} cr{" "}
        {publication && captured ? (
          <a href={publication} target="_blank" rel="noreferrer">
            Course entry · {captured.slice(0, 10)}
          </a>
        ) : (
          "· Course entry pending review"
        )}
      </p>
      {semester ? (
        <>
          <p>
            {semester.effective_from} ·{" "}
            {"hours" in semester
              ? semester.hours.join(", ") + " cr"
              : "No listing"}{" "}
            <a href={semester.url} target="_blank" rel="noreferrer">
              Owl Express · {semester.retrieved_at?.slice(0, 10)}
            </a>
          </p>
          <p
            className={semester.review_state === "checked" ? undefined : "note"}
          >
            {semester.finding}
          </p>
        </>
      ) : (
        <p>Fall hours have not been checked for this course.</p>
      )}
    </div>
  );
}

function CourseSelector({ data }: { data: Comparison }) {
  const codes = Object.keys(data.courses);
  const conflicts = codes.filter(
    (code) => data.courses[code].semester?.review_state === "conflict",
  );
  const missing = codes.filter(
    (code) => data.courses[code].semester?.review_state === "unavailable",
  );
  const matched = codes.filter(
    (code) => data.courses[code].semester?.review_state === "checked",
  );
  const unchecked =
    codes.length - conflicts.length - missing.length - matched.length;
  const [code, setCode] = useState(
    conflicts[0] ?? missing[0] ?? matched[0] ?? codes[0],
  );
  return (
    <>
      <p>
        {matched.length} of {codes.length} course entries match
        {conflicts.length > 0 && (
          <> · {conflicts.length} with different hours</>
        )}
        {missing.length > 0 && <> · {missing.length} without a fall listing</>}
        {unchecked > 0 && <> · {unchecked} unchecked</>}
      </p>
      <label className="stack">
        Degree or core course
        <select value={code} onChange={(e) => setCode(e.target.value)}>
          {codes.map((c) => {
            const state = data.courses[c].semester?.review_state;
            return (
              <option key={c} value={c}>
                {c}
                {state === "unavailable"
                  ? " · No listing"
                  : state === "conflict"
                    ? " · Different hours"
                    : !state
                      ? " · Unchecked"
                      : ""}
              </option>
            );
          })}
        </select>
      </label>
      {data.courses[code] && <CourseHours item={data.courses[code]} />}
      <small>
        The comparison uses fall course descriptions. It cannot confirm a
        scheduled section, a transfer award or permission to register.
        {data.semester_version && <> Revision {data.semester_version}.</>}
      </small>
    </>
  );
}

export function CreditChecks({
  year,
  version,
}: {
  year: string;
  version: string;
}) {
  const [open, setOpen] = useState(false);
  const query = useApi<Comparison>(
    "/catalogs/" + year + "/credit-checks",
    undefined,
    open,
  );
  return (
    <details
      className="requirement"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>Check {year} course hours</summary>
      {open && (
        <div className="trace">
          {query.state === "loading" ? (
            <p role="status">Loading local course sources…</p>
          ) : query.state === "ready" &&
            query.value.year === year &&
            query.value.degree_version === version ? (
            <CourseSelector key={version} data={query.value} />
          ) : (
            <p role="alert">
              The comparison for this revision is unavailable. Check the
              original catalog below.
            </p>
          )}
        </div>
      )}
    </details>
  );
}
