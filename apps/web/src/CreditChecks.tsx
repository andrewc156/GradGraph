import { Fragment, useState } from "react";
import { useApi } from "./client";
import type { Schema } from "./profile";
import { printedHours } from "./recordTypes";

type Comparison = Schema["CreditComparison"];

function GradeComparison({ item }: { item: Schema["CourseCheck"] }) {
  const grades = item.programming;
  if (!grades || !item.semester) return null;
  const { applies_to, degree_minimum, stated_in_course, listings } = grades;
  const terms = [item.semester, ...(item.later_terms ?? [])];
  const levels = Object.values(listings);
  const mismatch =
    stated_in_course && levels.some((g) => g !== stated_in_course);
  return (
    <div>
      <b>Grades for {applies_to.join(" and ")}</b>
      <ul>
        <li>BSCS requirement · {degree_minimum} or better</li>
        <li>
          {item.course.code} course entry ·{" "}
          {stated_in_course
            ? stated_in_course + " or better"
            : "No grade specified for this route"}
        </li>
        {terms.map(({ effective_from: term }) => (
          <li key={term}>
            {term} registration listing · {listings[term]} or better
          </li>
        ))}
      </ul>
      {mismatch && (
        <p className="note">
          The course entry and registration listing disagree. Ask CCSE which
          minimum applied to your enrollment.
        </p>
      )}
      {new Set(levels).size > 1 && (
        <p className="note">
          The listed grade changed during this academic year. Check the term you
          took {item.course.code}.
        </p>
      )}
      {levels.some((g) => g !== degree_minimum) && (
        <p>
          A registration minimum cannot change the degree requirement. Confirm
          any progression exception with advising.
        </p>
      )}
      <small>
        These grades describe this edition and its semesters. Check Graph for
        registration in a planned term.
      </small>
    </div>
  );
}

function CourseHours({ item }: { item: Schema["CourseCheck"] }) {
  const { course, captured, semester } = item;
  const publication = course.detail_url;
  const terms: NonNullable<Schema["CourseCheck"]["later_terms"]> = semester
    ? [semester, ...(item.later_terms ?? [])]
    : [];
  const sameFinding = terms.every((row) => row.finding === semester?.finding);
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
          {terms.map((row, i) => (
            <Fragment key={row.source_id}>
              <p>
                {row.effective_from} ·{" "}
                {"hours" in row ? row.hours.join(", ") + " cr" : "No listing"}{" "}
                <a
                  href={row.url}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={`Owl Express · ${course.code} · ${row.effective_from}`}
                >
                  Owl Express
                </a>{" "}
                {row.retrieved_at && (
                  <time dateTime={row.retrieved_at}>
                    Captured {row.retrieved_at.slice(0, 10)}
                  </time>
                )}
              </p>
              {(!sameFinding || i === terms.length - 1) && (
                <p
                  className={
                    row.review_state === "checked" ? undefined : "note"
                  }
                >
                  {row.finding}
                </p>
              )}
            </Fragment>
          ))}
          <GradeComparison item={item} />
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
  const gradeConflicts = codes.filter((c) => {
    const g = data.courses[c].programming;
    return (
      g?.stated_in_course &&
      Object.values(g.listings).some((grade) => grade !== g.stated_in_course)
    );
  });
  const [code, setCode] = useState(
    conflicts[0] ?? missing[0] ?? gradeConflicts[0] ?? matched[0] ?? codes[0],
  );
  return (
    <>
      <p>
        {matched.length} of {codes.length} course entries match on fall hours
        {conflicts.length > 0 && (
          <> · {conflicts.length} with different hours</>
        )}
        {missing.length > 0 && <> · {missing.length} without a fall listing</>}
        {unchecked > 0 && <> · {unchecked} unchecked</>}
        {!!gradeConflicts.length && (
          <> · Check grades for {gradeConflicts.join(", ")}</>
        )}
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
                {data.courses[c].programming ? " · Grades" : ""}
              </option>
            );
          })}
        </select>
      </label>
      {data.courses[code] && <CourseHours item={data.courses[code]} />}
      <small>
        Counts use the opening fall. Later listings appear when checked. These
        descriptions cannot confirm a scheduled section, a transfer award or
        permission to register.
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
      <summary>Check {year} course hours and programming grades</summary>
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
