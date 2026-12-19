import { lazy, Suspense, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  CircleHelp,
  GitBranch,
  GraduationCap,
  FolderOpen,
  LockKeyhole,
  Network,
  X,
} from "lucide-react";
import { Sample } from "./Sample";
import { closePlanner, useStartingPlanner } from "./pages";
import { useApi } from "./client";
import type { components } from "./api.generated";
import { termName } from "./sampleModel";

const Workspace = lazy(() =>
  import("./Workspace").then((module) => ({ default: module.Workspace })),
);

function Brand({ home }: { home: () => void }) {
  return (
    <button className="brand plain" onClick={home} aria-label="GradGraph home">
      <img src={import.meta.env.BASE_URL + "mark.svg"} alt="" />
      GradGraph
    </button>
  );
}

function Sequence({ move }: { move: () => void }) {
  const base = useApi<components["schemas"]["SampleResult"]>("/plans", {
    kind: "sample",
  });
  const assignments = base.state === "ready" ? base.value.assignments : [];
  return (
    <div className="preview">
      <div className="preview-title">
        <span>
          <GitBranch size={17} /> Prerequisite path
        </span>
        <span className="tag">Sample</span>
      </div>
      <div className="path-diagram">
        <svg
          className="connectors"
          viewBox="0 0 500 342"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <path className="shadowpath" d="M56 0 V292 Q56 312 76 312 H500" />
          <path d="M56 68 V148 Q56 170 78 170 H244 M180 170 V252 Q180 274 202 274 H396" />
          <circle cx="56" cy="68" r="7" />
          <circle cx="180" cy="170" r="7" />
          <circle cx="305" cy="274" r="7" />
        </svg>
        {["CS 3305", "CS 3502", "CS 4850"].map((code, i) => {
          const row = assignments?.find((a) => a.course === code);
          return (
            <div className={"node node" + i} key={code}>
              <div className="node-title">
                <b>{code}</b>
                <span>{row ? termName(row.term) : "…"}</span>
              </div>
              <strong>{row?.title}</strong>
            </div>
          );
        })}
      </div>
      <button className="preview-switch plain" onClick={move}>
        <ArrowRight size={16} />
        Move CS 3305 to summer
        <b className="path-finish">
          {base.state === "ready"
            ? termName(base.value.finish ?? null)
            : "Sample"}{" "}
          <GraduationCap size={19} />
        </b>
      </button>
    </div>
  );
}

function Start({
  start,
  move,
  open,
}: {
  start: () => void;
  move: () => void;
  open: () => void;
}) {
  return (
    <main className="welcome">
      <div className="intro">
        <div className="eyebrow">
          <span className="gold-line" /> KSU · B.S. in Computer Science
        </div>
        <h1>
          Move one class.
          <br />
          See what{" "}
          <span>
            changes.
            <svg
              viewBox="0 0 221 16"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path
                d="M4 12 Q88 -1 216 7"
                fill="none"
                stroke="currentColor"
                strokeWidth="6"
                strokeLinecap="round"
              />
            </svg>
          </span>
        </h1>
        <p>
          Find your earliest finish, see which courses are holding it up, and
          build a schedule around work.
        </p>
        <div className="actions">
          <button className="primary" onClick={start}>
            Try a sample student <ArrowRight size={19} />
          </button>
          <button className="plain open-file" onClick={open}>
            <FolderOpen size={17} /> Open plan
          </button>
        </div>
        <small>
          <LockKeyhole size={14} /> No sign-in. Your plan stays on this device.
        </small>
      </div>
      <Sequence move={move} />
    </main>
  );
}

function PlannerStatus() {
  const starting = useStartingPlanner();
  return starting ? (
    <p className="notice" role="status">
      Loading the planner in your browser. The first calculation downloads the
      solver and catalogs. Your records stay on this device.
    </p>
  ) : null;
}

export function App() {
  const [sample, setSample] = useState<
    "baseline" | "move" | "personal" | "open" | null
  >(null);
  const [info, setInfo] = useState(false);
  const [storageBlocked, setStorageBlocked] = useState(false);
  const personal = sample === "personal" || sample === "open";
  function home() {
    if (
      !personal ||
      window.confirm(
        "Leave this plan? Unsaved changes will be lost. A saved browser copy will stay on this device.",
      )
    ) {
      if (import.meta.env.MODE === "pages") closePlanner();
      setSample(null);
    }
  }
  return (
    <>
      <header className="site">
        <div className="wrap">
          <Brand home={home} />
          <nav aria-label="Main">
            <button className="plain" onClick={() => setInfo(true)}>
              <CircleHelp size={17} />
              How it works
            </button>
            {!sample && (
              <button
                className="dark-btn"
                onClick={() => setSample("personal")}
              >
                New plan <ArrowRight size={16} />
              </button>
            )}
            {sample && (
              <button className="line-btn" onClick={home}>
                Start over
              </button>
            )}
          </nav>
        </div>
      </header>
      <div className="wrap">
        {import.meta.env.MODE === "pages" && <PlannerStatus />}
        {!sample && storageBlocked && (
          <p className="notice" role="alert">
            This session was cleared. Browser storage was blocked, so a saved
            browser copy may remain. Clear site data for this address in your
            browser settings to remove it.
          </p>
        )}
        {personal ? (
          <Suspense fallback={<main role="status">Opening planner…</main>}>
            <Workspace
              opening={sample === "open"}
              clear={(status) => {
                if (import.meta.env.MODE === "pages") closePlanner();
                setStorageBlocked(status === "blocked");
                setSample(null);
              }}
            />
          </Suspense>
        ) : sample ? (
          <Sample moved={sample === "move"} />
        ) : (
          <Start
            open={() => setSample("open")}
            start={() => setSample("baseline")}
            move={() => setSample("move")}
          />
        )}
      </div>
      <footer className="wrap">
        <span>
          GradGraph is an independent planner. Confirm requirements with your
          KSU advisor.
        </span>
        <a
          href="https://catalog.kennesaw.edu/"
          target="_blank"
          rel="noreferrer"
        >
          KSU Catalog <ArrowUpRight size={14} />
        </a>
      </footer>
      {info && (
        <dialog
          ref={(node) => {
            if (node && !node.open) node.showModal();
          }}
          onClose={() => setInfo(false)}
          aria-labelledby="how-title"
        >
          <div className="row">
            <h2 id="how-title">How it works</h2>
            <button
              className="plain"
              aria-label="Close"
              onClick={() => setInfo(false)}
            >
              <X />
            </button>
          </div>
          <p>
            <BookOpen /> Start with the sample student's six remaining courses.
            The sample uses synthetic sections, work hours and prerequisites.
          </p>
          <p>
            <Network /> Move a course or change a constraint. The planner
            searches the calendar and checks each assignment against the rules.
          </p>
          <p>
            <Check /> Compare the result with the original. Future terms depend
            on offerings. Verify eligibility and seats with KSU before you
            register.
          </p>
        </dialog>
      )}
    </>
  );
}
