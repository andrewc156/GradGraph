import { useEffect, useRef, useState } from "react";
import { FileUp, ListChecks } from "lucide-react";
import { api } from "./client";
import type { Snapshot } from "./planModel";

async function parseSections(
  format: "csv" | "json",
  content: string,
  signal?: AbortSignal,
) {
  return api<Snapshot>("/sections/import", { format, content }, signal);
}
function Description({ data }: { data: Snapshot }) {
  const sections = data.sections ?? [];
  const coverage = data.coverage ?? [];
  return (
    <div className="snapshot-summary">
      <b>
        {data.synthetic ? "Synthetic · " : ""}
        {data.source}
      </b>
      <small>
        {data.snapshot_date} · {sections.length} sections
      </small>
      <small>
        {[...new Set([...sections, ...coverage].map((s) => s.term))].join(", ")}
      </small>
      <small>
        {coverage.filter((c) => c.complete).length} complete coverage
        declarations. Other missing entries remain uncertain.
      </small>
      <details>
        <summary>Check entries</summary>
        <ul>
          {coverage.map((c) => (
            <li key={c.term + (c.course || c.subject)}>
              {c.term} · {c.course || c.subject} ·{" "}
              {c.complete ? "complete" : "partial"}
            </li>
          ))}
          {sections.map((s) => (
            <li key={s.term + s.crn}>
              {s.term} · {s.course} · {s.crn} · {s.status} ·{" "}
              {s.delivery.replaceAll("_", " ")}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
export function SectionImport({
  snapshot,
  onChange,
}: {
  snapshot: Snapshot | null;
  onChange: (data: Snapshot | null) => void;
}) {
  const [review, setReview] = useState<Snapshot>();
  const [message, setMessage] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  async function read(file: File) {
    active.current?.abort();
    const task = new AbortController();
    active.current = task;
    setReview(undefined);
    setMessage("Reading sections…");
    const ext = file.name.toLowerCase().split(".").pop();
    if ((ext !== "csv" && ext !== "json") || file.size > 1_000_000)
      return setMessage("Choose a CSV or JSON section file up to 1 MB.");
    try {
      const data = await parseSections(ext, await file.text(), task.signal);
      if (!task.signal.aborted) {
        setReview(data);
        setMessage("");
      }
    } catch (error) {
      if (!task.signal.aborted)
        setMessage(
          error instanceof Error
            ? error.message
            : "Cannot read this section file.",
        );
    }
  }
  return (
    <details className="section-import">
      <summary>
        <FileUp size={16} /> Section data {snapshot && <ListChecks size={16} />}
      </summary>
      <p>
        Use a dated public schedule. Do not include a student record or login
        information.
      </p>
      {snapshot && (
        <>
          <Description data={snapshot} />
          <button className="line-btn" onClick={() => onChange(null)}>
            Remove schedule
          </button>
        </>
      )}
      <label className="stack">
        Import sections
        <input
          type="file"
          accept=".csv,.json"
          onChange={(e) => {
            const file = e.currentTarget.files?.[0];
            e.currentTarget.value = "";
            if (file) void read(file);
          }}
        />
      </label>
      <a
        href={new URL("../../../fixtures/sections.json", import.meta.url).href}
        download="sections.json"
      >
        Example JSON
      </a>
      {" · "}
      <a
        href={new URL("../../../fixtures/sections.csv", import.meta.url).href}
        download="sections.csv"
      >
        CSV template
      </a>
      {message && <p role="status">{message}</p>}
      {review && (
        <div>
          <h3>Review before applying</h3>
          <Description data={review} />
          <button
            className="dark-btn"
            onClick={() => {
              onChange(review);
              setReview(undefined);
            }}
          >
            {snapshot ? "Replace schedule" : "Apply schedule"}
          </button>
          <button className="line-btn" onClick={() => setReview(undefined)}>
            Discard
          </button>
        </div>
      )}
    </details>
  );
}
