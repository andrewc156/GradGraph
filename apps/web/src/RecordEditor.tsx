import { useState } from "react";
import { duplicateProblem, type Approval } from "./approvals";
import {
  CreditLimits,
  CreditLink,
  TopicCreditLink,
  type CreditSources,
} from "./CreditLink";
import {
  BookOpen,
  Download,
  FileUp,
  Pencil,
  Plus,
  Trash2,
  Undo2,
} from "lucide-react";
import {
  attemptSchema,
  documentedMinimum,
  nonletterPass,
  learningSupport,
  transferElective,
  zeroOption,
  grades,
  normalizeCode,
  printedHours,
  repeatPolicy,
  origins,
  statuses,
  type Attempt,
  type Courses,
} from "./recordTypes";
import {
  draft,
  importRows,
  inCatalogYear,
  matches,
  suggestedCredit,
  maxAttempts,
  readCSV,
  review,
  template,
  type Draft,
} from "./recordImport";
import "./record.css";

export { attemptSchema, type Attempt } from "./recordTypes";

type Props = {
  attempts: Attempt[];
  onChange: (next: Attempt[]) => void;
  courses: Courses;
  notes?: Record<string, string>;
  approvals?: Approval[];
  sources?: CreditSources;
};

type Editor =
  { kind: "import" } | { kind: "add" | "edit" | "review"; rows: Draft[] };

function display(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1).replaceAll("_", " ");
}

function ImportSource({
  courses,
  preview,
}: {
  courses: Courses;
  preview: (rows: Draft[]) => void;
}) {
  const [text, setText] = useState("");
  const [term, setTerm] = useState("");
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  async function load(file?: File) {
    setReading(true);
    try {
      if (file) preview(importRows(await readCSV(file), courses, "csv"));
      else
        preview(
          importRows(text, courses, text.includes(",") ? "csv" : "codes", term),
        );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read the courses.");
    } finally {
      setReading(false);
    }
  }
  return (
    <>
      <div className="record-import">
        <div className="stack">
          <label className="stack">
            Paste course codes or CSV
            <textarea
              autoFocus
              rows={3}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={"CSE 1321\nCSE 1321L"}
            />
          </label>
          <div className="actions">
            {!text.includes(",") && (
              <label>
                Term for pasted codes
                <input
                  placeholder="Fall 2026"
                  value={term}
                  onChange={(e) => setTerm(e.target.value)}
                />
              </label>
            )}
            <button
              className="dark-btn"
              disabled={reading || !text.trim()}
              onClick={() => load()}
            >
              Review courses
            </button>
          </div>
        </div>
        <div className="stack">
          <label className="stack">
            Import a CSV file
            <input
              type="file"
              accept=".csv,text/csv"
              disabled={reading}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) load(file);
              }}
            />
          </label>
          <a
            download="gradgraph-courses.csv"
            href={"data:text/csv;charset=utf-8," + encodeURIComponent(template)}
          >
            <Download size={15} />
            Download CSV template
          </a>
          <small>
            Use one course per line or the template. Limit 300 rows and 256 KiB.
            Leave out names and student IDs.
          </small>
        </div>
      </div>
      {error && (
        <p role="alert" className="record-error">
          {error}
        </p>
      )}
    </>
  );
}

function CatalogEntry({ course }: { course: Courses[string] }) {
  return (
    <small>
      {course.detail_url ? (
        <a href={course.detail_url} target="_blank" rel="noreferrer">
          {course.title} · KSU course entry
        </a>
      ) : (
        <>{course.title} · Confirm credits with KSU</>
      )}
      {course.hours_year && <> · {course.hours_year} title and hours only</>}
      {course.variable?.length || course.hours_year
        ? " · Allowed hours " + printedHours(course).join(", ")
        : ""}
      <CreditLimits entry={course} />
      {course.listed_title && (
        <span> · Listed elsewhere as {course.listed_title}</span>
      )}
    </small>
  );
}

type FieldsProps = {
  row: Draft;
  courses: Courses;
  errors: Record<string, string>;
  update: (change: Partial<Draft>) => void;
};

function Fields({ row, courses, errors, update }: FieldsProps) {
  const code = normalizeCode(row.course);
  const repeat = repeatPolicy(code, row.term);
  const experience = code === "IS 3397" && !!repeat;
  const listing = courses[code];
  const term = attemptSchema.shape.term.safeParse(row.term);
  const hours =
    term.success && row.origin === "KSU"
      ? listing?.topic_hours?.[term.data]
      : undefined;
  const alternate =
    !!hours &&
    hours.hours.includes(Number(row.credits)) &&
    !printedHours(listing).includes(Number(row.credits));
  const suggestions = matches(row.course, courses);
  const elective = transferElective(code);
  const zero = zeroOption(code, row.term);
  const outside =
    !courses[code] && attemptSchema.shape.course.safeParse(code).success;
  function choose(course: string) {
    const match = courses[normalizeCode(course)];
    update({
      course,
      unmatched: false,
      approved: false,
      credits: match ? suggestedCredit(match, row.term) : row.credits,
    });
  }
  function select(field: "origin" | "grade" | "status", values: string[]) {
    const current = row[field];
    return (
      <label className="stack">
        {display(field)}
        <select
          value={current}
          aria-invalid={!!errors[field]}
          onChange={(e) => {
            const value = e.target.value;
            update(
              field === "origin"
                ? {
                    origin: value,
                    accepted: null,
                    approved: false,
                    original_course: value === "KSU" ? "" : row.original_course,
                  }
                : { [field]: value, approved: false },
            );
          }}
        >
          {field === "grade" && <option value="">No grade</option>}
          {current && !values.includes(current) && (
            <option disabled value={current}>
              {current}
            </option>
          )}
          {values.map((value) => (
            <option key={value} value={value}>
              {display(value)}
            </option>
          ))}
        </select>
      </label>
    );
  }
  return (
    <>
      <div className="record-fields">
        <label className="stack record-course">
          Course code or title
          <input
            autoFocus
            placeholder="Search courses"
            value={row.course}
            aria-invalid={!!errors.course}
            onChange={(e) => choose(e.target.value)}
          />
        </label>
        <label className="stack">
          Term
          <input
            placeholder="Fall 2026"
            value={row.term}
            aria-invalid={!!errors.term}
            onChange={(e) => {
              const term = e.target.value;
              update({
                term,
                credits: row.credits || suggestedCredit(courses[code], term),
              });
            }}
          />
        </label>
        <label className="stack">
          Credits
          <input
            inputMode="numeric"
            value={row.credits}
            aria-invalid={!!errors.credits}
            onChange={(e) => update({ credits: e.target.value })}
          />
        </label>
        {select("grade", grades.options)}
        {select("origin", origins.options)}
        {select("status", statuses.options)}
      </div>
      {courses[code] && <CatalogEntry course={courses[code]} />}
      {hours && (
        <small>
          <TopicCreditLink listing={hours} /> · For a different amount from the
          catalog, enter the topic and KSU evidence, then confirm the hours
          below. Permission to enroll is separate.
        </small>
      )}
      {zero === "only" ? (
        <small>
          This course carries zero academic credit. Keep audit or billing hours
          out of Credits. The entry adds no degree, residence or GPA hours.
        </small>
      ) : zero === "optional" ? (
        <small>
          Enter the posted amount, including 0 if you enrolled without credit.
          Zero hours leave earlier grades in place.
        </small>
      ) : null}
      {learningSupport.has(code) && (
        <small>
          Learning Support counts toward your workload and contributes zero
          degree or GPA hours. Confirm placement and paired sections with your
          advisor.
        </small>
      )}
      {courses[code] && row.term && !inCatalogYear(courses[code], row.term) ? (
        <small>
          Enter the posted hours for this term. The course listing above is from
          another academic year.
        </small>
      ) : (
        courses[code] &&
        row.credits &&
        !alternate &&
        !printedHours(courses[code]).includes(Number(row.credits)) && (
          <small className="record-error">
            Published hours are {printedHours(courses[code]).join(", ")}. You
            can keep the transcript value for review.
          </small>
        )
      )}
      {!!suggestions.length && (
        <div className="record-matches">
          {suggestions.length > 10 && (
            <small>
              Showing 10 of {suggestions.length} matches. Type more to narrow
              the list.
            </small>
          )}
          {suggestions.slice(0, 10).map((course) => (
            <button key={course.code} onClick={() => choose(course.code)}>
              <b>{course.code}</b> {course.title} ·{" "}
              {printedHours(course).join(", ")} cr
            </button>
          ))}
        </div>
      )}
      {elective && (
        <small>
          Transfer elective at the {code.split(" ")[1][0]}000 level. Enter the
          original course or exam, select Accepted and confirm the posted hours
          with evidence. Use the same original name for duplicate records. Named
          requirements need a separate decision.
        </small>
      )}
      {elective && row.accepted === true && !row.credit_confirmed && (
        <small role="status">
          No elective hours will apply yet. Confirm the code and hours below
          after editing the original course or exam.
        </small>
      )}
      {outside && !elective && (
        <label>
          <input
            type="checkbox"
            checked={row.unmatched}
            onChange={(e) => update({ unmatched: e.target.checked })}
          />
          Keep {code} as an unmatched course
        </label>
      )}
      {row.origin !== "KSU" && (
        <div className="record-extra">
          <label className="stack">
            Original course or exam
            <input
              aria-invalid={!!errors.original_course}
              value={row.original_course}
              onChange={(e) => update({ original_course: e.target.value })}
            />
          </label>
          <label className="stack">
            KSU acceptance
            <select
              value={String(row.accepted)}
              onChange={(e) =>
                update({
                  accepted:
                    e.target.value === "null"
                      ? null
                      : e.target.value === "true",
                })
              }
            >
              <option value="null">Unconfirmed</option>
              <option value="true">Accepted</option>
              <option value="false">Not accepted</option>
            </select>
          </label>
          {row.status !== "completed" && (
            <small>
              {row.origin === "transfer"
                ? "Choose Accepted only with a confirmed KSU match. A projected transfer adds to your planning load. Check meeting times with the other school."
                : "Credit stays pending until KSU posts it. Record legislative exemptions separately."}
            </small>
          )}
        </div>
      )}
      <details
        open={
          !!(
            elective ||
            alternate ||
            row.topic ||
            row.evidence ||
            row.credit_confirmed ||
            row.repeatable ||
            row.renewal ||
            row.approved ||
            nonletterPass.has(row.grade) ||
            errors.topic ||
            errors.evidence
          )
        }
      >
        <summary>Topic, evidence and exceptions</summary>
        {repeat && (
          <small>
            {repeat.condition}. Use {repeat.hours.join(" or ")}{" "}
            {repeat.hours.length === 1 && repeat.hours[0] === 1
              ? "credit"
              : "credits"}{" "}
            {experience
              ? "for separate credit. A zero-hour enrollment records attendance only."
              : "per attempt."}{" "}
            {repeat.url ? (
              <a href={repeat.url} target="_blank" rel="noreferrer">
                {repeat.locator}
              </a>
            ) : (
              repeat.locator
            )}
          </small>
        )}
        <div className="record-extra">
          <label className="stack">
            {experience ? "Field experience" : "Topic"}
            <input
              value={row.topic}
              aria-invalid={!!errors.topic}
              onChange={(e) => update({ topic: e.target.value })}
            />
          </label>
          <label className="stack">
            Evidence
            <input
              placeholder="Policy or approval reference"
              value={row.evidence}
              aria-invalid={!!errors.evidence}
              onChange={(e) => update({ evidence: e.target.value })}
            />
          </label>
        </div>
        <div className="actions">
          <label>
            <input
              type="checkbox"
              checked={row.repeatable}
              disabled={
                experience && Number(row.credits) === 0 && !row.repeatable
              }
              onChange={(e) => update({ repeatable: e.target.checked })}
            />
            {experience
              ? "Separate credit for a distinct experience with 150 documented field hours"
              : "Separate credit for documented, distinct topics"}
          </label>
          {(outside || courses[code]?.hours_year || row.credit_confirmed) && (
            <label>
              <input
                type="checkbox"
                checked={row.credit_confirmed}
                onChange={(e) => update({ credit_confirmed: e.target.checked })}
              />
              KSU confirmed the course code and hours for this term.{" "}
              {alternate
                ? "This amount applies only to this KSU topic and term."
                : "This can fill a gap in the index. Published limits still apply."}
            </label>
          )}
          <label>
            <input
              type="checkbox"
              checked={row.renewal}
              onChange={(e) => update({ renewal: e.target.checked })}
            />
            Academic renewal
          </label>
          {nonletterPass.has(row.grade) && (
            <label className="stack">
              Highest grade minimum confirmed by KSU
              <select
                value={row.approved === true ? "C" : row.approved || ""}
                onChange={(e) =>
                  update({
                    approved: e.target.value
                      ? documentedMinimum.parse(e.target.value)
                      : false,
                  })
                }
              >
                <option value="">Unconfirmed</option>
                {documentedMinimum.options.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
              <small>
                Enter the threshold KSU confirmed for this credit. This adds no
                GPA points.
              </small>
            </label>
          )}
        </div>
      </details>
      {!!Object.keys(errors).length && (
        <div role="alert">
          {Object.entries(errors).map(([key, message]) => (
            <div className="record-error" key={key}>
              {display(key)} · {message}
            </div>
          ))}
        </div>
      )}
    </>
  );
}

function Attempts({
  attempts,
  onChange,
  courses,
  notes,
  sources,
  edit,
}: Props & { edit: (row: Attempt) => void }) {
  return (
    <div className="record-list">
      {attempts.map((row) => {
        const citation = sources?.get(row.id);
        const candidate = courses[row.course];
        const course =
          candidate && inCatalogYear(candidate, row.term)
            ? candidate
            : undefined;
        const external = row.origin !== "KSU";
        return (
          <details key={row.id}>
            <summary>
              <span className="record-name">
                <b>{row.course}</b>{" "}
                {transferElective(row.course)
                  ? "Transfer elective"
                  : (citation?.title ?? course?.title ?? "Unmatched course")}
              </span>
              <span>{row.term}</span>
              <span>{row.credits} cr</span>
              <span>{display(row.origin)}</span>
              <span>{display(row.status)}</span>
              <b>{row.grade ?? "—"}</b>
            </summary>
            <div className="record-detail">
              <div className="stack">
                {citation ? (
                  <CreditLink entry={citation} />
                ) : course ? (
                  <CatalogEntry course={course} />
                ) : transferElective(row.course) ? (
                  <a
                    href="https://campus.kennesaw.edu/current-students/registrar/transfer/transfer-credit.php"
                    target="_blank"
                    rel="noreferrer"
                  >
                    KSU transfer elective guidance
                  </a>
                ) : (
                  <strong>Check this course against the catalog.</strong>
                )}
                {external && (
                  <strong>
                    {row.original_course && row.original_course + " · "}
                    {row.accepted === null
                      ? "KSU acceptance unconfirmed"
                      : row.accepted
                        ? "Accepted by KSU"
                        : "Not accepted by KSU"}
                  </strong>
                )}
                {row.topic && (
                  <div>
                    {row.course === "IS 3397" ? "Field experience" : "Topic"} ·{" "}
                    {row.topic}
                  </div>
                )}
                {row.evidence && <div>Evidence · {row.evidence}</div>}
                {row.credit_confirmed && (
                  <div>Reported confirmation of course and hours</div>
                )}
                {row.repeatable && <div>Repeatable credit</div>}
                {row.renewal && <div>Academic renewal</div>}
                {row.approved && (
                  <div>
                    Confirmed grade minimum ·{" "}
                    {row.approved === true ? "C" : row.approved}
                  </div>
                )}
                {external && (
                  <span>
                    External grades add no KSU quality points. A higher transfer
                    grade can change which KSU attempts count.
                  </span>
                )}
                {row.status !== "completed" && (
                  <span>No earned credit or posted GPA yet.</span>
                )}
                <span>
                  {(notes && Object.hasOwn(notes, row.id)
                    ? notes[row.id]
                    : undefined) ??
                    "GPA treatment and credit use await the audit."}
                </span>
              </div>
              <div className="actions">
                <button className="line-btn" onClick={() => edit(row)}>
                  <Pencil size={14} />
                  Edit
                </button>
                <button
                  className="plain"
                  onClick={() =>
                    onChange(attempts.filter((a) => a.id !== row.id))
                  }
                >
                  <Trash2 size={14} />
                  Remove
                </button>
              </div>
            </div>
          </details>
        );
      })}
    </div>
  );
}

export function RecordEditor({
  attempts,
  onChange,
  courses,
  notes,
  sources,
  approvals = [],
}: Props) {
  const [editor, setEditor] = useState<Editor | null>(null);
  const [undo, setUndo] = useState<{ before: Attempt[]; after: Attempt[] }>();
  const [active, setActive] = useState(0);
  const [showErrors, setShowErrors] = useState(false);
  const [problem, setProblem] = useState<string>();
  const close = () => {
    setEditor(null);
    setProblem(undefined);
    setShowErrors(false);
    setActive(0);
  };
  function blocked(next: Attempt[]) {
    const message = duplicateProblem(approvals, next);
    setProblem(message);
    return !!message;
  }
  function commit(next: Attempt[]) {
    if (blocked(next)) return;
    setUndo({ before: attempts, after: next });
    onChange(next);
    close();
  }
  const rows = editor && editor.kind !== "import" ? editor.rows : [];
  const checks = rows.map((row) => review(row, courses));
  const ready = checks.flatMap((check) => check.attempt ?? []);
  const firstIssue = checks.findIndex((check) => !check.attempt);
  const overLimit =
    (editor?.kind === "edit" ? 0 : rows.length) + attempts.length > maxAttempts;
  const reviewing = editor?.kind === "review";
  const current = rows[active];
  function save() {
    if (firstIssue >= 0) {
      setActive(firstIssue);
      setShowErrors(true);
      return;
    }
    commit(
      editor?.kind === "edit"
        ? attempts.map((a) => (a.id === current.id ? ready[0] : a))
        : [...attempts, ...ready],
    );
  }
  return (
    <section className="record-editor panel" aria-label="Academic record">
      {problem && <p role="alert">{problem}</p>}
      <div className="row">
        <h2>
          <BookOpen />
          Academic record <span>{attempts.length}</span>
        </h2>
        {!editor ? (
          <div className="actions">
            <button
              className="plain"
              disabled={undo?.after !== attempts}
              onClick={() => {
                if (undo && !blocked(undo.before)) {
                  onChange(undo.before);
                  setUndo(undefined);
                }
              }}
            >
              <Undo2 size={16} />
              Undo
            </button>
            <button
              className="line-btn"
              onClick={() => setEditor({ kind: "import" })}
            >
              <FileUp size={16} />
              Paste or import CSV
            </button>
            <button
              className="primary"
              onClick={() => setEditor({ kind: "add", rows: [draft()] })}
            >
              <Plus size={17} />
              Add course
            </button>
          </div>
        ) : (
          <button className="plain" onClick={close}>
            Cancel
          </button>
        )}
      </div>
      {!editor && !attempts.length && (
        <p>Add a course or paste your transcript to start your record.</p>
      )}
      {!editor && !!attempts.length && (
        <Attempts
          attempts={attempts}
          courses={courses}
          notes={notes}
          sources={sources}
          onChange={commit}
          edit={(row) => setEditor({ kind: "edit", rows: [draft(row)] })}
        />
      )}
      {editor?.kind === "import" && (
        <ImportSource
          courses={courses}
          preview={(rows) =>
            setEditor((current) =>
              current === editor ? { kind: "review", rows } : current,
            )
          }
        />
      )}
      {editor && editor.kind !== "import" && (
        <div className="record-compose stack">
          {reviewing && (
            <>
              <h3 aria-live="polite">
                Review import · {ready.length} of {rows.length} ready
              </h3>
              <div
                className="record-review"
                aria-label="Imported courses"
                role="group"
              >
                {rows.map((row, i) => (
                  <button
                    key={row.id}
                    aria-pressed={i === active}
                    onClick={() => setActive(i)}
                  >
                    <span>
                      {i + 1}. {row.course || "Missing code"}
                    </span>
                    <span>
                      {row.term} {row.grade} · {row.credits || "?"} cr ·{" "}
                      {display(row.origin)}
                    </span>
                    {checks[i].attempt ? "Ready" : "Needs review"}
                  </button>
                ))}
              </div>
              <div className="row">
                <b>Row {active + 1}</b>
                {rows.length > 1 && (
                  <button
                    className="plain"
                    onClick={() => {
                      setEditor({
                        kind: "review",
                        rows: rows.filter((_, i) => i !== active),
                      });
                      setActive(Math.min(active, rows.length - 2));
                    }}
                  >
                    Skip row
                  </button>
                )}
              </div>
            </>
          )}
          <Fields
            key={current.id}
            row={current}
            courses={courses}
            errors={reviewing || showErrors ? checks[active].errors : {}}
            update={(change) =>
              setEditor({
                ...editor,
                rows: rows.map((row, i) =>
                  i === active
                    ? {
                        ...row,
                        ...change,
                        ...("course" in change ||
                        "credits" in change ||
                        "term" in change ||
                        "topic" in change ||
                        "origin" in change ||
                        "original_course" in change
                          ? { credit_confirmed: false, approved: false }
                          : {}),
                      }
                    : row,
                ),
              })
            }
          />
          {overLimit && (
            <div className="record-error" role="alert">
              Keep at most {maxAttempts} attempts in your record.
            </div>
          )}
          <div className="actions">
            <button
              className="dark-btn"
              disabled={overLimit || (reviewing && firstIssue >= 0)}
              onClick={save}
            >
              {reviewing
                ? "Apply import"
                : editor.kind === "edit"
                  ? "Save changes"
                  : "Save course"}
            </button>
            {reviewing && firstIssue >= 0 && firstIssue !== active && (
              <button className="plain" onClick={() => setActive(firstIssue)}>
                Find first issue
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
