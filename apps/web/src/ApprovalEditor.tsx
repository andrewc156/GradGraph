import { useState, type FormEvent } from "react";
import {
  approvalSchema,
  duplicateProblem,
  readApproval,
  type Approval,
} from "./approvals";
import type { Attempt } from "./recordTypes";
import type { Profile, Schema } from "./profile";
import "./approvals.css";

type Props = {
  attempts: Attempt[];
  approvals: Approval[];
  pins: Record<string, string>;
  degree: Schema["Edition"];
  branch: Profile["branch"];
  onChange: (approvals: Approval[], pins: Record<string, string>) => void;
};

const kinds = {
  degree: "Degree substitution",
  prerequisite: "Prerequisite substitution",
  waiver: "Requirement waiver",
  overload: "Credit overload",
  repeat: "Repeat permission",
  permission: "Course permission",
  topic: "Concentration topic",
  duplicate: "Duplicate credit",
  pairing: "Lecture and lab pairing exception",
  progression: "Progression grade exception",
} satisfies Record<Approval["kind"], string>;

const statuses = {
  pending: "Pending",
  documented: "Documented",
  hypothetical: "Hypothetical",
};

function requirementOptions(rules: Schema["Rule"][]) {
  return rules.map((rule) => (
    <option key={rule.id} value={rule.id}>
      {rule.title} · {rule.hours} cr
    </option>
  ));
}

function ApprovalForm({
  row,
  rules,
  year,
  save,
  cancel,
}: {
  row?: Approval;
  year: string;
  rules: Schema["Rule"][];
  save: (next: Approval) => string | undefined;
  cancel: () => void;
}) {
  const [kind, setKind] = useState<Approval["kind"]>(row?.kind ?? "degree");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const overload = kind === "overload";
  const substitution = kind === "degree" || kind === "prerequisite";
  const topic = kind === "topic";
  const duplicate = kind === "duplicate";
  const degreeRule =
    kind === "degree" || kind === "waiver" || kind === "progression" || topic;
  const choices = topic ? rules.filter((r) => r.topic_for?.length) : rules;
  const initial = row?.kind === kind ? row : undefined;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const result = readApproval(new FormData(event.currentTarget));
    if (result.success) {
      const input = result.data;
      if (
        topic &&
        !choices.some(
          (r) => r.id === input.rule && r.topic_for?.includes(input.courses[0]),
        )
      ) {
        setErrors({
          courses: "Choose a topic course listed for this concentration.",
        });
        event.currentTarget
          .querySelector<HTMLInputElement>('[name="courses"]')
          ?.focus();
        return;
      }
      const problem = save(input);
      if (problem) {
        setErrors({ courses: problem });
        event.currentTarget
          .querySelector<HTMLInputElement>('[name="courses"]')
          ?.focus();
      }
      return;
    }
    const messages: Record<string, string> = {};
    for (const issue of result.error.issues)
      messages[String(issue.path[0])] ??= issue.message;
    setErrors(messages);
    event.currentTarget
      .querySelector<HTMLElement>(`[name="${Object.keys(messages)[0]}"]`)
      ?.focus();
  }

  function field(name: keyof Approval, label: string, placeholder?: string) {
    const shared = name === "start" || name === "until" || name === "evidence";
    const value = (shared ? row : initial)?.[name];
    return (
      <label className="stack">
        {label}
        <input
          name={name}
          defaultValue={Array.isArray(value) ? value.join(", ") : (value ?? "")}
          placeholder={placeholder}
          aria-invalid={!!errors[name]}
          {...(name === "credits" && { type: "number", min: 1, max: 30 })}
          {...(name === "evidence" && { maxLength: 300 })}
        />
        {errors[name] && <span role="alert">{errors[name]}</span>}
      </label>
    );
  }

  return (
    <form className="approval-fields" onSubmit={submit}>
      <label className="stack">
        Approval type
        <select
          autoFocus
          name="kind"
          value={kind}
          onChange={(e) => {
            setKind(approvalSchema.shape.kind.parse(e.target.value));
            setErrors({});
          }}
        >
          {Object.entries(kinds).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="stack">
        Status
        <select name="status" defaultValue={row?.status ?? "pending"}>
          {Object.entries(statuses).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {!duplicate &&
        field(
          "start",
          overload ? "Term" : "First term (optional)",
          "Fall 2026",
        )}
      {!duplicate &&
        !overload &&
        field("until", "Last term (optional)", "Spring 2027")}
      <div className="approval-scope" key={kind}>
        {degreeRule && (
          <label className="stack">
            Catalog covered
            <select
              name="catalog_year"
              defaultValue={initial ? (initial.catalog_year ?? "") : year}
            >
              <option value={year}>{year} only</option>
              {initial?.catalog_year && initial.catalog_year !== year && (
                <option value={initial.catalog_year}>
                  {initial.catalog_year} only
                </option>
              )}
              <option value="">All catalogs covered by one decision</option>
            </select>
            <small>
              Use all catalogs only if the decision explicitly covers every
              edition.
            </small>
          </label>
        )}
        {kind === "progression" && (
          <small>
            For a published B, this exception permits C for the selected degree
            requirement. Registration minimums still apply.
          </small>
        )}
        {duplicate && (
          <>
            <small>
              List the code KSU retains first, then the duplicate. When both
              earn credit, only the first counts toward hours. Both grades stay
              on the record. Enter any substitution or prerequisite approval
              separately.
            </small>
            {field(
              "courses",
              "Retained code, duplicate code",
              "AI 3642, CS 3642",
            )}
          </>
        )}
        {kind !== "waiver" && !overload && !duplicate && (
          <>
            {topic ? (
              <small>
                {choices.length
                  ? "Use one of " +
                    choices.flatMap((r) => r.topic_for).join(", ") +
                    "."
                  : "Select a concentration with a topic requirement first."}{" "}
                Match the topic on the record or section. The classification
                must cover the audit or finish term. Add course permission
                separately for enrollment.
              </small>
            ) : (
              <small>
                Separate course codes with commas. Leave optional limits blank
                only if the decision has no such restriction.
              </small>
            )}
            {kind === "repeat" && (
              <small>
                For two special topics under the same code, confirm distinct
                credit on each attempt in Record. Document the department repeat
                override for each additional topic here. Enter that topic, one
                course code and the same semester in both term fields.
              </small>
            )}
            {kind === "permission" && (
              <>
                <small>
                  For a single section, enter one course, the first term and its
                  CRN. Leave the last term blank. A section clearance cannot
                  satisfy a prerequisite. Leave the CRN blank only for
                  permission covering the course. For CS 4491, include the topic
                  and evidence of its prerequisite clearance. A major, minor or
                  standing restriction still applies. For CYBR 4490, document
                  the Cybersecurity major and clearance for the specific topic.
                  For IS 3397, put the field experience in Specific topic and
                  document the Career and Internship Advisor’s approval.
                </small>
                {field("crn", "Section CRN (optional)", "12345")}
                <label className="stack">
                  GPA confirmed by department (optional)
                  <select
                    name="gpa_basis"
                    defaultValue={initial?.gpa_basis ?? ""}
                    aria-invalid={!!errors.gpa_basis}
                  >
                    <option value="">No basis confirmed</option>
                    <option value="institutional">Institutional GPA</option>
                    <option value="cumulative">Cumulative GPA</option>
                  </select>
                  <small>
                    For CS 4493 and CSE 4983, the planner checks both GPAs until
                    the department identifies one. A permission cannot waive the
                    minimum.
                  </small>
                  {errors.gpa_basis && (
                    <span role="alert">{errors.gpa_basis}</span>
                  )}
                </label>
              </>
            )}
            {substitution && (
              <small>
                KSU allows at most one course level of difference. All courses
                in one substitution must qualify together.
                {kind === "degree" && " Their excess hours stay unused."} Enter
                separate decisions for independent replacements.
              </small>
            )}
            {field(
              "courses",
              topic
                ? "Topic course"
                : substitution
                  ? "Courses to use"
                  : "Courses covered",
              topic
                ? "CS 4491"
                : substitution
                  ? "CS 1301"
                  : "CSE 1321, CSE 1321L",
            )}
            {substitution &&
              field(
                "substitutes_for",
                "Courses replaced",
                "CSE 1321, CSE 1321L",
              )}
            {substitution && (
              <small>
                For multiple postings with the same T00 code, enter a distinct
                topic on the intended award in Record and match that topic here.
              </small>
            )}
            {kind !== "progression" &&
              field(
                "topic",
                topic ? "Specific topic" : "Specific topic (optional)",
              )}
          </>
        )}
        {degreeRule && (
          <label className="stack">
            Degree requirement
            <select
              name="rule"
              defaultValue={initial?.rule ?? ""}
              required={kind === "waiver" || topic}
              aria-invalid={!!errors.rule}
            >
              <option value="">
                {kind === "waiver" || topic
                  ? "Choose a requirement"
                  : "All matching requirements"}
              </option>
              {initial?.rule && !choices.some((r) => r.id === initial.rule) && (
                <option value={initial.rule}>
                  Outside this pathway · {initial.rule}
                </option>
              )}
              {requirementOptions(choices)}
            </select>
            {errors.rule && <span role="alert">{errors.rule}</span>}
          </label>
        )}
        {kind === "prerequisite" &&
          field(
            "rule",
            "Target course or registration rule ID (optional)",
            "CS 4504",
          )}
        {(kind === "pairing" || kind === "permission") &&
          field(
            "rule",
            "Registration rule ID (optional)",
            "registration.2026-27.CS4504",
          )}
        {(substitution || overload) &&
          field(
            "credits",
            overload
              ? "Term credit limit"
              : kind === "degree"
                ? "Maximum credits (optional)"
                : "Minimum credits (optional)",
          )}
        {overload && (
          <small>
            Enter an approved limit for this term. The usual route requires a
            3.50 institutional GPA. Above 21 credits, or 15 in summer, confirm
            the chair’s recommendation. Warning and probation limits still
            apply.
          </small>
        )}
        {kind === "waiver" && (
          <small>
            A waiver adds no credit. The total hours for the degree still apply.
          </small>
        )}
      </div>
      {field(
        "evidence",
        "Evidence (required for documented decisions)",
        "Decision date and reference, without names or IDs",
      )}
      <div className="actions">
        <button className="dark-btn">
          {row ? "Save changes" : "Save approval"}
        </button>
        <button type="button" className="plain" onClick={cancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function attemptLabel(row: Attempt) {
  return [
    row.course,
    row.topic,
    row.term,
    row.grade ?? row.status.replace("_", " "),
    row.origin,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function Approvals({
  attempts,
  approvals,
  pins,
  degree,
  branch,
  onChange,
}: Props) {
  const [editing, setEditing] = useState<number | null>(null);
  const rules = [...degree.rules, ...(degree.pathways[branch] ?? [])];
  const pinRules = rules.filter((rule) => rule.operator !== "carryover");
  const entries = Object.entries(pins);
  function save(approval: Approval) {
    if (editing === null) return;
    const next = approvals.slice();
    next[editing] = approval;
    const problem = duplicateProblem(next, attempts);
    if (problem) return problem;
    onChange(next, pins);
    setEditing(null);
  }
  function pin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const attempt = attempts.find((row) => row.id === form.get("attempt"));
    const rule = pinRules.find((r) => r.id === form.get("requirement"));
    if (!attempt || !rule) return;
    onChange(approvals, { ...pins, [attempt.id]: rule.id });
    event.currentTarget.reset();
  }

  return (
    <details className="panel approvals">
      <summary>
        Approvals ({approvals.length}) and degree pins ({entries.length})
      </summary>
      <p>
        Only documented decisions count during their effective terms. Pending
        and hypothetical entries have no effect on eligibility. Saving here
        cannot grant approval or register you.
      </p>
      {editing === null ? (
        <>
          {approvals.map((row, index) => (
            <div className="row" key={index}>
              <div>
                <b>
                  {index + 1}. {kinds[row.kind]} · {statuses[row.status]}
                </b>
                <div>
                  {[
                    row.courses.join(", "),
                    row.substitutes_for.length
                      ? "in place of " + row.substitutes_for.join(", ")
                      : "",
                    rules.find((r) => r.id === row.rule)?.title ?? row.rule,
                    row.topic,
                    row.crn && "CRN " + row.crn,
                    row.gpa_basis && row.gpa_basis + " GPA",
                    row.catalog_year && row.catalog_year + " only",
                    row.credits && row.credits + " cr",
                    row.start && "From " + row.start,
                    row.until && "Through " + row.until,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </div>
                {row.evidence && <small>{row.evidence}</small>}
              </div>
              <div className="actions">
                <button
                  type="button"
                  className="plain"
                  aria-label={`Edit ${kinds[row.kind]} ${index + 1}`}
                  onClick={() => setEditing(index)}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className="plain"
                  aria-label={`Remove ${kinds[row.kind]} ${index + 1}`}
                  onClick={() =>
                    onChange(
                      approvals.filter((_, i) => i !== index),
                      pins,
                    )
                  }
                >
                  Remove
                </button>
              </div>
            </div>
          ))}
          {approvals.length < 100 ? (
            <button
              type="button"
              className="line-btn"
              onClick={() => setEditing(approvals.length)}
            >
              Add approval
            </button>
          ) : (
            <small>Limit of 100 approvals reached.</small>
          )}
        </>
      ) : (
        <ApprovalForm
          key={`decision-${degree.year}-${branch}`}
          row={approvals[editing]}
          rules={rules}
          year={degree.year}
          save={save}
          cancel={() => setEditing(null)}
        />
      )}
      <h3>Degree pins · {degree.year}</h3>
      <p>
        Pin an attempt to one requirement. A pin can delay completion or prevent
        a match, especially if the credit is unposted. Remove it to let the
        audit choose again.
      </p>
      {entries.map(([id, target]) => {
        const attempt = attempts.find((row) => row.id === id);
        const label = attempt
          ? attemptLabel(attempt)
          : "Missing attempt · " + id;
        return (
          <div className="row" key={id}>
            <div>
              {label}
              <br />
              <b>
                {pinRules.find((r) => r.id === target)?.title ??
                  "Unavailable requirement · " + target}
              </b>
            </div>
            <button
              type="button"
              className="plain"
              aria-label={"Unpin " + label}
              onClick={() => {
                const next = { ...pins };
                delete next[id];
                onChange(approvals, next);
              }}
            >
              Unpin
            </button>
          </div>
        );
      })}
      {attempts.length ? (
        <form
          className="approval-fields"
          key={`pins-${degree.year}-${branch}`}
          onSubmit={pin}
        >
          <label className="stack">
            Course attempt
            <select name="attempt" required defaultValue="">
              <option value="">Choose an attempt</option>
              {attempts.map((row, i) => (
                <option key={row.id} value={row.id}>
                  {i + 1}. {attemptLabel(row)}
                </option>
              ))}
            </select>
          </label>
          <label className="stack">
            Apply to requirement
            <select name="requirement" required defaultValue="">
              <option value="">Choose a requirement</option>
              {requirementOptions(pinRules)}
            </select>
          </label>
          <div className="actions">
            <button className="line-btn">Set or replace pin</button>
          </div>
        </form>
      ) : (
        <small>Add a course to your record before pinning it.</small>
      )}
    </details>
  );
}
