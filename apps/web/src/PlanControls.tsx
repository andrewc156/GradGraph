import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Pencil, Trash2 } from "lucide-react";
import { matches } from "./recordImport";
import { move } from "./planModel";
import { releaseSection } from "./weekModel";
import { seasons } from "./timeline";
import { normalizeCode, type Courses } from "./recordTypes";
import {
  planningTerms,
  settingsSchema,
  standingSchema,
  standingNames,
  type Settings,
} from "./settings";
import "./controls.css";

type Props = {
  settings: Settings;
  onChange: (value: Settings) => void;
  courses: Courses;
  registration?: string;
  hasGuidance?: boolean;
};
type EditorProps = Pick<Props, "settings" | "onChange"> & { terms: string[] };

const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const objectives = {
  earliest: "Earliest finish",
  balanced: "Balanced",
  trips: "Fewer trips",
};
const formats = {
  in_person: "In person",
  hybrid: "Hybrid",
  synchronous: "Live online",
  asynchronous: "Asynchronous",
  online: "Online, time unspecified",
  unknown: "Unknown format",
};

function Group({
  title,
  children,
  open,
  count,
}: {
  title: string;
  children: ReactNode;
  open?: boolean;
  count?: number;
}) {
  return (
    <details open={open}>
      <summary>
        {title}
        {!!count && <span className="tag">{count}</span>}
      </summary>
      <fieldset aria-label={title}>{children}</fieldset>
    </details>
  );
}

function Check({
  label,
  checked,
  change,
}: {
  label: string;
  checked: boolean;
  change: (value: boolean) => void;
}) {
  return (
    <label>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => change(e.target.checked)}
      />
      {label}
    </label>
  );
}

function Select({
  label,
  value,
  options,
  change,
  empty,
  names,
  autoFocus,
}: {
  label: string;
  value: string | null;
  options: string[];
  change: (value: string) => void;
  empty?: string;
  names?: Record<string, string>;
  autoFocus?: boolean;
}) {
  return (
    <label className="stack">
      {label}
      <select
        autoFocus={autoFocus}
        value={value ?? ""}
        onChange={(e) => change(e.target.value)}
      >
        {empty && <option value="">{empty}</option>}
        {options.map((option) => (
          <option key={option} value={option}>
            {names?.[option] ?? option}
          </option>
        ))}
      </select>
    </label>
  );
}
function range(first: number, last: number) {
  return Array.from({ length: last - first + 1 }, (_, i) => String(i + first));
}
function Numeric({
  label,
  value,
  min,
  max,
  change,
  step = 1,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  change: (value: number) => void;
  step?: number | "any";
}) {
  const [draft, setDraft] = useState<string>();
  const invalid = draft !== undefined;
  return (
    <label className="stack">
      {label}
      <input
        type="number"
        required
        min={min}
        max={max}
        step={step}
        value={draft ?? value}
        aria-invalid={invalid}
        onChange={(e) => {
          if (!e.target.validity.valid) return setDraft(e.target.value);
          setDraft(undefined);
          change(e.target.valueAsNumber);
        }}
        onBlur={() => setDraft(undefined)}
      />
      {invalid && (
        <small role="alert">
          Use {min} to {max}. The plan still uses {value}.
        </small>
      )}
    </label>
  );
}
function toggle<T>(values: T[], value: T) {
  return values.includes(value)
    ? values.filter((v) => v !== value)
    : [...new Set([...values, value])];
}
function clock(minutes: number) {
  return [Math.floor(minutes / 60), minutes % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
function minutes(time: string) {
  const [h, m] = time.split(":").map(Number);
  return h * 60 + m;
}

function TermRules({ settings: s, terms, onChange }: EditorProps) {
  const [selected, setSelected] = useState(terms[0]);
  const term = terms.includes(selected) ? selected : terms[0];
  const changed = terms.filter(
    (t) =>
      s.blocked.includes(t) ||
      s.strict_terms.includes(t) ||
      t in s.caps ||
      t in s.standing,
  );
  const summerOff = !s.summer && term.startsWith("Summer");
  const usual = term.startsWith("Summer") ? s.summer_cap : s.cap;
  return (
    <Group title="Term overrides" count={changed.length}>
      <Select
        label="Term to adjust"
        options={terms}
        value={term}
        change={setSelected}
      />
      <Select
        label="Credit cap for this term"
        options={range(0, 30)}
        empty={`Use default (${usual})`}
        value={s.caps[term]?.toString() ?? null}
        change={(v) => {
          const caps = { ...s.caps };
          if (v === "") delete caps[term];
          else caps[term] = Number(v);
          onChange({ ...s, caps });
        }}
      />
      <Select
        label="Academic standing for this term"
        options={standingSchema.options}
        names={standingNames}
        empty="Use planning assumption"
        value={s.standing[term] ?? null}
        change={(v) => {
          const standing = { ...s.standing };
          if (v === "") delete standing[term];
          else standing[term] = standingSchema.parse(v);
          onChange({ ...s, standing });
        }}
      />
      <small>
        Warning or probation limits enrollment to 13 credits, or 9 in summer. An
        institutional GPA below 2.00 applies this limit to the first term. Set
        each later restricted term separately. Dismissal blocks enrollment until
        you enter a return status after approved readmission.
      </small>
      <Check
        label="Skip this term"
        checked={s.blocked.includes(term)}
        change={() => onChange({ ...s, blocked: toggle(s.blocked, term) })}
      />
      {summerOff && (
        <small>
          Summer enrollment is off. Your overrides still apply if you turn it
          back on.
        </small>
      )}
      <Check
        label="Require verified sections"
        checked={s.strict_terms.includes(term)}
        change={() =>
          onChange({ ...s, strict_terms: toggle(s.strict_terms, term) })
        }
      />
      <small>
        Verified sections need known meeting times or confirmed asynchronous
        delivery.
      </small>
      {changed.map((t) => (
        <button
          key={t}
          type="button"
          className="line-btn"
          aria-pressed={t === term}
          onClick={() => setSelected(t)}
        >
          {[
            t,
            s.blocked.includes(t) && "Skipped",
            t in s.caps && s.caps[t] + " cr",
            t in s.standing && standingNames[s.standing[t]],
            s.strict_terms.includes(t) && "Verified only",
          ]
            .filter(Boolean)
            .join(" · ")}
        </button>
      ))}
    </Group>
  );
}

type WorkKind = "fixed" | "flexible";
type WorkEdit = { kind: WorkKind; index: number };

function WorkForm({
  settings,
  terms,
  onChange,
  edit,
  close,
}: EditorProps & { edit: WorkEdit; close: () => void }) {
  const { kind, index } = edit;
  const fixed = kind === "fixed";
  const shift = fixed ? settings.fixed[index] : undefined;
  const job = fixed ? undefined : settings.flexible[index];
  const pattern = shift?.meeting ?? job;
  const [term, setTerm] = useState(shift?.term ?? job?.term ?? terms[0]);
  const [error, setError] = useState("");
  const [exceptions, setExceptions] = useState(pattern?.exceptions ?? []);
  const [off, setOff] = useState("");
  const year = term.slice(-4);

  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const field = (name: string) => String(form.get(name));
    const dates = {
      first: field("first"),
      last: field("last"),
      campus: field("campus"),
      days: form.getAll("days").map(Number),
      exceptions:
        off && !exceptions.includes(off) ? [...exceptions, off] : exceptions,
    };
    const start = minutes(field("start"));
    const end = minutes(field("end")) || 1440;
    const value = fixed
      ? { term, label: field("label"), meeting: { ...dates, start, end } }
      : {
          ...dates,
          term,
          earliest: start,
          latest: end,
          target_minutes: Number(field("target_minutes")),
          min_minutes: Number(field("min_minutes")),
          max_minutes: Number(field("max_minutes")),
          max_days: Number(field("max_days")),
          grid: Number(field("grid")),
        };
    const entries = [
      ...settings[kind].slice(0, index),
      value,
      ...settings[kind].slice(index + 1),
    ];
    const result = settingsSchema.safeParse({ ...settings, [kind]: entries });
    if (!result.success) return setError(result.error.issues[0].message);
    onChange(result.data);
    close();
  }
  return (
    <form className="work-editor" onSubmit={save}>
      <strong>{fixed ? "Fixed shift" : "Flexible job"}</strong>
      <small>Save this entry to include it in the plan.</small>
      <Select
        autoFocus
        label="Work term"
        value={term}
        options={terms.includes(term) ? terms : [term, ...terms]}
        change={setTerm}
      />
      {fixed && (
        <label className="stack">
          Shift label
          <input
            required
            name="label"
            maxLength={48}
            pattern=".*\S.*"
            defaultValue={shift?.label ?? "Work"}
          />
        </label>
      )}
      <label className="stack">
        Location
        <select name="campus" defaultValue={pattern?.campus ?? "Marietta"}>
          <option>Kennesaw</option>
          <option>Marietta</option>
          <option>Online</option>
          {fixed && (
            <>
              <option>Other</option>
              <option>TBA</option>
            </>
          )}
        </select>
      </label>
      <label className="stack">
        First date
        <input
          type="date"
          name="first"
          required
          min={year + "-01-01"}
          max={year + "-12-31"}
          defaultValue={pattern?.first}
        />
      </label>
      <label className="stack">
        Last date
        <input type="date" name="last" required defaultValue={pattern?.last} />
      </label>
      <fieldset className="plan-days">
        <legend>Work days</legend>
        {weekdays.map((day, i) => (
          <label key={day}>
            <input
              type="checkbox"
              name="days"
              value={i}
              aria-label={day}
              defaultChecked={pattern?.days.includes(i) ?? (!fixed && i < 5)}
            />
            {day.slice(0, 3)}
          </label>
        ))}
      </fieldset>
      <label className="stack">
        {fixed ? "Start time" : "Earliest start"}
        <input
          type="time"
          name="start"
          required
          defaultValue={clock(shift?.meeting.start ?? job?.earliest ?? 720)}
        />
      </label>
      <label className="stack">
        {fixed ? "End time" : "Latest end"}
        <input
          type="time"
          name="end"
          required
          defaultValue={clock(
            (shift?.meeting.end ?? job?.latest ?? 1020) % 1440,
          )}
        />
      </label>
      <small>Eastern time. A midnight end means the end of that day.</small>
      {!fixed && (
        <>
          <label className="stack">
            Weekly target (minutes)
            <input
              type="number"
              name="target_minutes"
              required
              min={1}
              max={10080}
              defaultValue={job?.target_minutes ?? 600}
            />
          </label>
          <label className="stack">
            Shortest shift (minutes)
            <input
              type="number"
              name="min_minutes"
              required
              min={15}
              max={1440}
              defaultValue={job?.min_minutes ?? 120}
            />
          </label>
          <label className="stack">
            Longest shift (minutes)
            <input
              type="number"
              name="max_minutes"
              required
              min={15}
              max={1440}
              defaultValue={job?.max_minutes ?? 240}
            />
          </label>
          <label className="stack">
            Maximum days per week
            <input
              type="number"
              name="max_days"
              required
              min={1}
              max={7}
              defaultValue={job?.max_days ?? 3}
            />
          </label>
          <label className="stack">
            Time grid (minutes)
            <select name="grid" defaultValue={job?.grid ?? 30}>
              {[15, 20, 30, 60].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        </>
      )}
      <label className="stack">
        Day off (optional)
        <input
          type="date"
          value={off}
          onChange={(e) => setOff(e.target.value)}
        />
      </label>
      <button
        type="button"
        className="line-btn"
        disabled={!off || exceptions.includes(off)}
        onClick={() => {
          setExceptions([...exceptions, off]);
          setOff("");
        }}
      >
        Add day off
      </button>
      {exceptions.map((day, i) => (
        <button
          className="plain"
          type="button"
          key={i}
          onClick={() => setExceptions(exceptions.filter((_, n) => i !== n))}
        >
          Remove {day}
        </button>
      ))}
      {error && <small role="alert">Work unchanged. {error}</small>}
      <div className="actions">
        <button className="primary">Save work</button>
        <button className="plain" type="button" onClick={close}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function Work(props: EditorProps) {
  const { settings: s, onChange } = props;
  const [edit, setEdit] = useState<WorkEdit>();
  return (
    <Group title="Work schedule" count={s.fixed.length + s.flexible.length}>
      {(["fixed", "flexible"] as const).map((kind) =>
        s[kind].map((row, index) => {
          const dates = "meeting" in row ? row.meeting : row;
          const label =
            "meeting" in row
              ? row.label
              : `Flexible · ${row.target_minutes} min/week`;
          const times =
            "meeting" in row
              ? row.meeting
              : { start: row.earliest, end: row.latest };
          return (
            <div className="work-item" key={kind + index}>
              <strong>
                {row.term} · {label}
              </strong>
              <small>
                {dates.campus} ·{" "}
                {dates.days.map((i) => weekdays[i].slice(0, 3)).join(", ")}
              </small>
              <small>
                {clock(times.start)} to {clock(times.end)}
              </small>
              <small>
                {dates.first} to {dates.last}
              </small>
              {dates.exceptions.length > 0 && (
                <small>Days off · {dates.exceptions.join(", ")}</small>
              )}
              <div className="actions">
                <button
                  type="button"
                  className="plain"
                  disabled={!!edit}
                  aria-label={`Edit ${label} in ${row.term}`}
                  onClick={() => setEdit({ kind, index })}
                >
                  <Pencil size={14} />
                  Edit
                </button>
                <button
                  type="button"
                  className="plain"
                  disabled={!!edit}
                  aria-label={`Remove ${label} in ${row.term}`}
                  onClick={() =>
                    onChange({
                      ...s,
                      [kind]: s[kind].filter((_, n) => n !== index),
                    })
                  }
                >
                  <Trash2 size={14} />
                  Remove
                </button>
              </div>
            </div>
          );
        }),
      )}
      {edit ? (
        <WorkForm {...props} edit={edit} close={() => setEdit(undefined)} />
      ) : (
        <>
          <button
            type="button"
            className="line-btn"
            onClick={() => setEdit({ kind: "fixed", index: s.fixed.length })}
          >
            Add fixed shift
          </button>
          <button
            type="button"
            className="line-btn"
            onClick={() =>
              setEdit({ kind: "flexible", index: s.flexible.length })
            }
          >
            Add flexible job
          </button>
        </>
      )}
    </Group>
  );
}

function CourseRules({
  settings: s,
  terms,
  courses,
  onChange,
}: Props & { terms: string[] }) {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(terms[0]);
  const [error, setError] = useState("");
  const term = terms.includes(selected) ? selected : terms[0];
  const code = normalizeCode(query);
  const course = Object.hasOwn(courses, code) ? courses[code] : undefined;
  const id = useId();
  function add(key: "requested" | "excluded" | "assume_offered") {
    if (!course) return setError("Choose a course in this catalog.");
    if (key === "excluded" && (s.requested.includes(code) || s.pins[code]))
      return setError(
        `Remove the request or pin for ${code} before excluding it.`,
      );
    if (key === "requested" && s.excluded.includes(code))
      return setError(`Remove the exclusion for ${code} before requesting it.`);
    if (
      key === "assume_offered"
        ? s.assume_offered.some((x) => x.term === term && x.course === code)
        : s[key].includes(code)
    )
      return setError("That choice is already saved.");
    const value = key === "assume_offered" ? { course: code, term } : code;
    const result = settingsSchema.safeParse({
      ...s,
      [key]: [...s[key], value],
    });
    if (!result.success) return setError(result.error.issues[0].message);
    onChange(result.data);
    setError("");
    setQuery("");
  }
  return (
    <Group
      title="Course choices"
      count={
        s.requested.length +
        s.excluded.length +
        s.assume_offered.length +
        s.forbidden.length
      }
    >
      <label className="stack">
        Course code or title
        <input
          list={id}
          value={query}
          placeholder="CSE 1321L"
          onChange={(e) => {
            setQuery(e.target.value);
            setError("");
          }}
        />
      </label>
      <datalist id={id}>
        {query &&
          !course &&
          matches(query, courses)
            .slice(0, 20)
            .map((c) => (
              <option key={c.code} value={c.code}>
                {c.title}
              </option>
            ))}
      </datalist>
      {course && (
        <small>
          {course.title} · {course.credits} cr
        </small>
      )}
      <div className="actions">
        <button
          type="button"
          className="line-btn"
          onClick={() => add("requested")}
        >
          Request
        </button>
        <button
          type="button"
          className="line-btn"
          onClick={() => add("excluded")}
        >
          Exclude
        </button>
      </div>
      <Select
        label="Assumed offering term"
        value={term}
        options={terms}
        change={setSelected}
      />
      <button
        type="button"
        className="line-btn"
        onClick={() => add("assume_offered")}
      >
        Assume offered
      </button>
      <small>
        An assumption gives no proof of a section, seat or meeting time.
      </small>
      {error && <small role="alert">{error}</small>}
      {(["requested", "excluded", "assume_offered", "forbidden"] as const).map(
        (key) =>
          s[key].map((row, i) => {
            let label;
            if (typeof row === "string") {
              const after = s.requested_after[row];
              label =
                key === "requested"
                  ? "Request " + row + (after ? " after " + after : "")
                  : "Exclude " + row;
            } else {
              label =
                key === "forbidden"
                  ? `Forbid ${row.course} in ${row.term}`
                  : `Assume ${row.course} · ${row.term}`;
            }
            return (
              <button
                key={key + i}
                className="plain"
                type="button"
                aria-label={"Remove choice · " + label}
                onClick={() => {
                  setError("");
                  const requested_after = { ...s.requested_after };
                  if (key === "requested" && typeof row === "string")
                    delete requested_after[row];
                  onChange({
                    ...s,
                    requested_after,
                    [key]: s[key].filter((_, n) => n !== i),
                  });
                }}
              >
                <Trash2 size={14} />
                {label}
              </button>
            );
          }),
      )}
    </Group>
  );
}

export function PlanControls({
  settings: s,
  onChange,
  courses,
  hasGuidance,
  registration,
}: Props) {
  const terms = planningTerms(s);
  const [season, year] = s.start.split(" ");
  const first = Number(registration?.split("-")[0]);
  const [error, setError] = useState("");
  const editor = { settings: s, terms, onChange };
  function pinConflict(code: string, term: string) {
    if (s.excluded.includes(code))
      return "Remove the course exclusion or unpin it.";
    if (s.blocked.includes(term)) return "Unskip this term or move the course.";
    if (s.caps[term] === 0)
      return "Raise this term's credit cap or move the course.";
    if (!s.summer && term.startsWith("Summer"))
      return "Allow summer classes or move the course.";
    if (s.deadline && terms.indexOf(term) > terms.indexOf(s.deadline))
      return "Extend the deadline or move the course.";
    if (s.forbidden.some((row) => row.course === code && row.term === term))
      return "Remove the term restriction or move the course.";
  }
  function update(patch: Partial<Settings>) {
    onChange({ ...s, ...patch });
  }
  function validateChange(
    patch: Partial<
      Record<
        | "start"
        | "terms"
        | "objective"
        | "deadline"
        | "preferred_campus"
        | "preferred_delivery",
        string | number | null
      >
    >,
  ) {
    const result = settingsSchema.safeParse({ ...s, ...patch });
    if (!result.success) return setError(result.error.issues[0].message);
    setError("");
    onChange(result.data);
  }
  return (
    <div className="plan-controls">
      {Object.keys(s.pins).length > 0 && (
        <Group title="Pinned courses" count={Object.keys(s.pins).length} open>
          {Object.entries(s.pins).map(([code, term]) => {
            const message = pinConflict(code, term);
            const lock = s.section_locks[code];
            return (
              <div className="stack" key={code}>
                <b>
                  {code} · {term}
                </b>
                {message && (
                  <small role="status">
                    {code} is pinned to {term}. {message}
                  </small>
                )}
                {lock && (
                  <button
                    type="button"
                    className="line-btn"
                    aria-label={`Release section ${lock} for ${code}`}
                    onClick={() => onChange(releaseSection(s, code))}
                  >
                    Release section {lock}
                  </button>
                )}
                <button
                  type="button"
                  className="line-btn"
                  aria-label={`Release ${lock ? "section and term" : "term"} for ${code}`}
                  onClick={() => onChange(move(s, code, null))}
                >
                  {lock ? "Release section and term" : "Release term"}
                </button>
              </div>
            );
          })}
        </Group>
      )}
      <Group title="Plan and deadline" open>
        <div className="plan-pair">
          <Select
            label="Start term"
            options={seasons}
            value={season}
            change={(v) => validateChange({ start: v + " " + year })}
          />
          <Select
            label="Start year"
            options={range(first ? Math.min(Number(year), first) : 1900, 2099)}
            value={year}
            change={(v) => validateChange({ start: season + " " + v })}
          />
        </div>
        {first > 0 && (
          <small>
            Registration rules start in Fall {first}. Use Record for earlier
            coursework.
          </small>
        )}
        <Select
          label="Horizon (terms)"
          options={range(1, 21)}
          value={String(s.terms)}
          change={(v) => validateChange({ terms: Number(v) })}
        />
        <small>Through {terms.at(-1)}, including skipped terms.</small>
        <Select
          label="Finish by (deadline)"
          options={terms}
          empty="No deadline"
          value={s.deadline}
          change={(v) => validateChange({ deadline: v || null })}
        />
        <Select
          label="Objective"
          options={Object.keys(objectives)}
          names={objectives}
          value={s.objective}
          change={(v) => validateChange({ objective: v })}
        />
        {s.objective === "trips" && (
          <small>
            Fewer trips first minimizes credits without meeting times. It then
            compares known campus weekdays and campus changes.
          </small>
        )}
        {error ? (
          <small role="alert">Plan unchanged. {error}</small>
        ) : (
          !s.deadline && (
            <small>Set a deadline for Balanced or Fewer trips.</small>
          )
        )}
      </Group>
      <Group title="Credit limits">
        <div className="plan-pair">
          <Select
            label="Fall / spring"
            value={String(s.cap)}
            options={range(1, 30)}
            change={(v) => update({ cap: Number(v) })}
          />
          <Select
            label="Summer"
            value={String(s.summer_cap)}
            options={range(1, 30)}
            change={(v) => update({ summer_cap: Number(v) })}
          />
        </div>
        <small>
          More than 18 credits, or 13 in summer, requires overload approval.
        </small>
        <Select
          label="Minimum per active term"
          options={range(0, 30)}
          value={String(s.minimum)}
          change={(v) => update({ minimum: Number(v) })}
        />
        <Check
          label="Allow summer classes"
          checked={s.summer}
          change={(summer) => update({ summer })}
        />
        {s.summer && (
          <Check
            label="Prefer to avoid summer"
            checked={s.avoid_summer}
            change={(avoid_summer) => update({ avoid_summer })}
          />
        )}
        {(s.minimum > s.cap || (s.summer && s.minimum > s.summer_cap)) && (
          <small role="status">
            A term with a cap below the minimum must stay empty.
          </small>
        )}
      </Group>
      <TermRules {...editor} />
      <Work {...editor} />
      <Group title="Travel buffers">
        <Numeric
          label="Between campuses (min)"
          value={s.travel.between}
          min={0}
          max={300}
          change={(between) => update({ travel: { ...s.travel, between } })}
        />
        <Numeric
          label="Local transitions (min)"
          value={s.travel.local}
          min={0}
          max={120}
          change={(local) => update({ travel: { ...s.travel, local } })}
        />
        <Check
          label="Require both buffers"
          checked={s.travel.hard}
          change={(hard) => update({ travel: { ...s.travel, hard } })}
        />
        {!s.travel.hard && <small>The plan may allow less travel time.</small>}
      </Group>
      <Group title="Class preferences">
        {hasGuidance && (
          <>
            <Check
              label="Prefer BSCS math and lab choices"
              checked={s.prefer_program}
              change={(prefer_program) => update({ prefer_program })}
            />
            <small>
              For new core work, favor precalculus or higher, calculus and two
              biology, chemistry or physics labs. Other eligible credits still
              count.
            </small>
          </>
        )}
        <label className="stack">
          Earliest class (Eastern)
          <input
            type="time"
            value={clock(s.earliest_start % 1440)}
            onChange={(e) => {
              if (e.target.value)
                update({ earliest_start: minutes(e.target.value) });
            }}
          />
        </label>
        {s.earliest_start === 1440 && (
          <button
            type="button"
            className="line-btn"
            onClick={() => update({ earliest_start: 0 })}
          >
            Reset end of day to midnight
          </button>
        )}
        <Check
          label="Require this start or later"
          checked={s.hard_start}
          change={(hard_start) => update({ hard_start })}
        />
        <fieldset className="plan-days">
          <legend>Days to avoid</legend>
          {weekdays.map((day, i) => (
            <label key={day}>
              <input
                type="checkbox"
                aria-label={day}
                checked={s.avoid_days.includes(i)}
                onChange={() => update({ avoid_days: toggle(s.avoid_days, i) })}
              />
              {day.slice(0, 3)}
            </label>
          ))}
        </fieldset>
        <Select
          label="Preferred campus"
          value={s.preferred_campus}
          empty="Any campus"
          options={["Kennesaw", "Marietta"]}
          change={(v) => validateChange({ preferred_campus: v || null })}
        />
        <Select
          label="Preferred format"
          value={s.preferred_delivery}
          empty="Any format"
          options={Object.keys(formats)}
          names={formats}
          change={(v) => validateChange({ preferred_delivery: v || null })}
        />
      </Group>
      <CourseRules {...editor} courses={courses} />
      <Group title="Offerings and solver">
        <Check
          label="KSU lists me as an Online Learner"
          checked={s.online_learner}
          change={(online_learner) => update({ online_learner })}
        />
        <small>
          Use your official registration status.{" "}
          <a
            href="https://campus.kennesaw.edu/current-students/registrar/registration/registration-errors.php"
            target="_blank"
            rel="noreferrer"
          >
            KSU limits Online Learners
          </a>{" "}
          to fully online sections. Confirm program eligibility. For a format
          preference, use Class preferences.
        </small>
        <Check
          label="Allow waitlisted sections"
          checked={s.waitlist}
          change={(waitlist) => update({ waitlist })}
        />
        <Check
          label="Allow unknown offerings"
          checked={s.allow_unknown}
          change={(allow_unknown) => update({ allow_unknown })}
        />
        <small>Waitlists and unknown offerings make a plan conditional.</small>
        <Numeric
          label="Solve limit (seconds)"
          min={0.001}
          max={60}
          step="any"
          value={s.time_limit}
          change={(time_limit) => update({ time_limit })}
        />
      </Group>
    </div>
  );
}
