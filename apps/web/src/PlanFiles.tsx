import { useState, useEffect, useRef } from "react";
import {
  Download,
  FolderOpen,
  HardDrive,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import {
  encode,
  maxBytes,
  preview,
  readFile,
  storageKey,
  type Saved,
} from "./archive";

function available() {
  try {
    return localStorage.getItem(storageKey) !== null;
  } catch {
    return false;
  }
}

export type ClearSession = (storage: "cleared" | "blocked") => void;

type Props = {
  data: Saved;
  onLoad: (data: Saved, notices: string[]) => void;
  clear: ClearSession;
  busy: boolean;
  setBusy: (busy: boolean) => void;
  openOnly?: boolean;
};
export function PlanFiles({
  data,
  onLoad,
  clear,
  busy,
  setBusy,
  openOnly = false,
}: Props) {
  const [saved, setSaved] = useState(available);
  const [candidate, setCandidate] = useState<ReturnType<typeof preview>>();
  const [status, setStatus] = useState("");
  const operation = useRef<AbortController | null>(null);
  useEffect(() => () => operation.current?.abort(), []);
  function save(local: boolean) {
    try {
      const text = encode(data);
      if (local) {
        if (
          available() &&
          !confirm("Replace the previously saved plan in this browser?")
        )
          return;
        localStorage.setItem(storageKey, text);
        setSaved(true);
        setStatus(
          "Saved on this browser. Further edits are private to this session until you save again.",
        );
      } else {
        const url = URL.createObjectURL(
          new Blob([text], { type: "application/json" }),
        );
        const a = document.createElement("a");
        a.href = url;
        a.download = "gradgraph-private.json";
        a.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
        setStatus(
          "Downloaded a private JSON file with your record and plan settings.",
        );
      }
    } catch (error) {
      setStatus(
        error instanceof Error ? error.message : "Could not save the plan.",
      );
    }
  }
  function review(text: string | null) {
    operation.current?.abort();
    setStatus("");
    setCandidate(undefined);
    try {
      setCandidate(preview(text ?? ""));
    } catch {
      setStatus(
        "Could not open this file. Choose an unmodified GradGraph JSON plan up to 12 MB.",
      );
    }
  }
  async function importFile(file: File) {
    if (!file.name.toLowerCase().endsWith(".json") || file.size > maxBytes)
      return review(null);
    const controller = new AbortController();
    operation.current?.abort();
    operation.current = controller;
    setCandidate(undefined);
    setStatus("Reading the selected plan…");
    try {
      const text = await file.text();
      if (!controller.signal.aborted) review(text);
    } catch {
      if (!controller.signal.aborted) review(null);
    }
  }
  async function load() {
    if (!candidate) return;
    const controller = new AbortController();
    operation.current?.abort();
    operation.current = controller;
    setBusy(true);
    setStatus("Checking the record, source revisions and saved assignments…");
    try {
      const { loaded, notices } = await readFile(
        candidate.text,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      if (
        !confirm(
          [
            "Replace this session with the checked plan? This leaves any saved browser copy untouched.",
            ...notices,
          ].join("\n\n"),
        )
      ) {
        setStatus("Current session unchanged.");
        return;
      }
      onLoad(loaded, notices);
    } catch (error) {
      if (!controller.signal.aborted)
        setStatus(
          "Current session unchanged. " +
            (error instanceof Error
              ? error.message
              : "This plan could not be checked."),
        );
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return (
    <section className="panel plan-files" aria-label="Private plan files">
      <h2>
        <ShieldCheck />
        {openOnly ? "Open a plan" : "Private plan files"}
      </h2>
      <p>
        {import.meta.env.MODE === "pages"
          ? "GradGraph calculates in this browser. Your records are never uploaded."
          : "GradGraph computes on your device using the local server."}{" "}
        Private files include grades, notes, approvals, schedules and work
        hours. Store them only on a device you trust.
      </p>
      {!openOnly && (
        <>
          <div className="actions">
            <button
              className="line-btn"
              disabled={busy}
              onClick={() => save(false)}
            >
              <Download size={16} />
              Download private JSON
            </button>
            <button
              className="line-btn"
              disabled={busy}
              onClick={() => save(true)}
            >
              <HardDrive size={16} />
              Save in this browser
            </button>
          </div>
          <p>
            <small>
              {data.result?.validated
                ? "Includes the checked plan and evidence."
                : "Saves the inputs only. There is no current validated result."}{" "}
              Browser storage is unencrypted and available to other users of
              this browser profile.
              {import.meta.env.MODE === "pages" &&
                " Other sites hosted at the same origin can also read saved plans."}
            </small>
          </p>
        </>
      )}
      <div className="actions">
        <label className="stack">
          Import plan JSON
          <input
            type="file"
            disabled={busy}
            accept=".json,application/json"
            onChange={(e) => {
              const f = e.currentTarget.files?.[0];
              e.currentTarget.value = "";
              if (f) void importFile(f);
            }}
          />
        </label>
        {saved && (
          <button
            className="dark-btn"
            disabled={busy}
            onClick={() => {
              try {
                review(localStorage.getItem(storageKey));
              } catch {
                review(null);
              }
            }}
          >
            <FolderOpen size={16} />
            Open browser copy
          </button>
        )}
      </div>
      {candidate && (
        <div className="notice">
          <p>
            <b>
              {candidate.info.record.synthetic && "Synthetic record · "}
              {candidate.info.record.year} ·{" "}
              {candidate.info.record.attempts.length} attempts
            </b>{" "}
            · Starts {candidate.info.settings.start}
          </p>
          <div className="actions">
            <button className="dark-btn" disabled={busy} onClick={load}>
              Check and open plan
            </button>
            <button
              className="line-btn"
              onClick={() => {
                operation.current?.abort();
                setCandidate(undefined);
                setBusy(false);
                setStatus("");
              }}
            >
              Cancel import
            </button>
          </div>
        </div>
      )}
      {status && <p role="status">{status}</p>}
      <p>
        <button
          disabled={busy}
          className="plain"
          onClick={() => {
            if (
              !confirm(
                "Clear this session and delete the GradGraph plan saved in this browser? Downloaded files stay on disk.",
              )
            )
              return;
            try {
              localStorage.removeItem(storageKey);
            } catch {
              clear("blocked");
              return;
            }
            clear("cleared");
          }}
        >
          <Trash2 size={16} />
          Clear plan data
        </button>
      </p>
    </section>
  );
}
