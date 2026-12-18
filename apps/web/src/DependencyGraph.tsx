import { useState } from "react";
import {
  Controls,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import {
  buildGraph,
  layoutGraph,
  timingLabel,
  type Dependency,
} from "./graphModel";
import { RegistrationProof } from "./RegistrationProof";
import type { Inputs, Plan } from "./planModel";
import type { Schema } from "./profile";
import { planningTerms } from "./settings";
import "@xyflow/react/dist/style.css";
import "./graph.css";

type Props = {
  inputs: Inputs;
  plan: Plan;
  book: Schema["Rulebook"];
  selected: string;
  onSelect: (code: string) => void;
  chain: Schema["Link"][];
};

function status(link: Dependency) {
  return link.used ? "Used" : "Possible";
}

function edge(link: Dependency, index: number): Edge {
  const { source, target, timing, delay, used } = link;
  const stroke = delay ? "#ab6700" : used ? "#245e47" : "#767d77";
  return {
    id: String(index),
    source,
    target,
    markerEnd: {
      type: MarkerType.ArrowClosed,
      color: stroke,
      markerUnits: "userSpaceOnUse",
      width: 15,
      height: 15,
    },
    style: {
      stroke,
      strokeWidth: delay ? 4 : used ? 2.6 : 1.5,
      strokeDasharray:
        timing === "same_term"
          ? "2 4"
          : timing === "prior_or_same"
            ? "8 5"
            : timing === "prior"
              ? undefined
              : "8 3 2 3",
    },
    zIndex: delay ? 2 : used ? 1 : 0,
    ariaLabel: `${source} to ${target}. ${timingLabel(timing)}. ${status(link)} in baseline.${delay ? " Measured delay." : ""}`,
  };
}

function SemesterListings({
  course,
  sources,
}: {
  course: string;
  sources: Schema["Rulebook"]["sources"];
}) {
  const key = "." + course.replace(" ", "");
  const rows = Object.values(sources)
    .filter((s) => s.source_id.startsWith("owl.") && s.source_id.endsWith(key))
    .sort((a, b) => a.source_id.localeCompare(b.source_id));
  if (!rows.length) return null;
  const groups = new Map<string, Schema["Source"][]>();
  for (const row of rows) {
    const group = groups.get(row.finding);
    if (group) group.push(row);
    else groups.set(row.finding, [row]);
  }
  return (
    <details>
      <summary>Owl Express listings for {course}</summary>
      <p>
        Check the semester you intend to take the course. A listing cannot
        confirm an offered section or an approved substitution.
      </p>
      {Array.from(groups, ([finding, records]) => (
        <p key={records[0].source_id}>
          {records.map((s, i) => (
            <span key={s.source_id}>
              {i > 0 && " · "}
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.effective_from}
              </a>
            </span>
          ))}
          <br />
          {finding}
        </p>
      ))}
    </details>
  );
}

function PlacementGuide({
  course,
  profile,
  sources,
}: {
  course: string;
  profile: Schema["MathPlacement"];
  sources: Schema["Rulebook"]["sources"];
}) {
  return (
    <details>
      <summary>Math placement for {course}</summary>
      <p>
        Either route can clear the prerequisite after KSU confirms placement.
      </p>
      <ul>
        <li>
          High school GPA of at least{" "}
          {(profile.high_school_gpa / 100).toFixed(2)} and either ACT Math{" "}
          {profile.act}+ or SAT Math {profile.sat}+ ({profile.earlier_sat}+
          before March 2016).
        </li>
        <li>
          {profile.aleks ? (
            <>
              ALEKS {profile.aleks} or higher. Results are valid for six months.
              Ask about retesting if you haven’t started college math.
            </>
          ) : (
            <>
              A qualifying placement exam. Confirm with eCore because the KSU
              ALEKS table does not name {course}.
            </>
          )}
        </li>
      </ul>
      <p>
        In Record, use Course permission for the confirmed course and term.
        Leave personal scores out of the evidence. Placement adds no credit.
      </p>
      <ul>
        {["math.placement", "math.start", "math.results"].map((key) => {
          const source = sources[key];
          return (
            source && (
              <li key={key}>
                <a href={source.url} target="_blank" rel="noreferrer">
                  {source.locator}
                </a>
              </li>
            )
          );
        })}
      </ul>
    </details>
  );
}

export function DependencyGraph({
  inputs,
  plan,
  book,
  selected,
  onSelect,
  chain,
}: Props) {
  const [full, setFull] = useState(false);
  const [outside, setOutside] = useState(false);
  const [text, setText] = useState(
    () =>
      typeof window !== "undefined" &&
      window.matchMedia("(max-width: 640px)").matches,
  );
  const placements = plan.assignments ?? [];
  const graph = buildGraph({
    courses: book.courses,
    enrollments: placements.map((p) => ({
      ...p.enrollment,
      transfer: p.attempt.origin === "transfer",
    })),
    selected,
    full,
    includeOutside: outside,
    chain,
  });
  const { links, planned, rules } = graph;
  const entry = book.courses[selected];
  const attempts = inputs.record.attempts.filter((a) => a.course === selected);
  const assigned = placements.filter((p) => p.attempt.course === selected);
  const positions = layoutGraph(graph, planningTerms(inputs.settings));
  const rowPositions = positions.map(({ y }) => y);
  const span = Math.max(0, ...rowPositions) - Math.min(0, ...rowPositions);
  const recorded = new Set(inputs.record.attempts.map((a) => a.course));
  function context(code: string) {
    return (
      planned.get(code) ?? (recorded.has(code) ? "On record" : "Outside plan")
    );
  }
  const nodes: Node[] = positions.map(({ code, x, y }) => {
    const current = code === selected;
    const related =
      links.find((l) => l.used && l.source === code && l.target === selected) ??
      links.find((l) => l.source === code && l.target === selected) ??
      links.find((l) => l.source === selected && l.target === code);
    const step = chain.findIndex((l) => l.target === code);
    let badge = "Course";
    if (related) {
      badge = status(related);
      if (related.approval) badge += ` · Approval ${related.approval}`;
      else if (related.option)
        badge +=
          related.target === selected
            ? ` · Option ${related.option}`
            : " · Alternative";
    }
    if (step >= 0) badge = `Delay · step ${step + 1}`;
    if (current) badge = "Selected";
    return {
      id: code,
      position: { x, y },
      zIndex: 3,
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      className:
        "dependency-card" +
        (current ? " current" : step >= 0 ? " delayed" : ""),
      ariaRole: "group",
      data: {
        label: (
          <>
            <span>{badge}</span>
            <strong>{code}</strong>
            <span>{context(code)}</span>
            {related && (
              <span>
                {related.timing === "prior_or_same" && related.minimum
                  ? `Prior ≥ ${related.minimum} or same term`
                  : timingLabel(related.timing) +
                    (related.minimum ? ` · ≥ ${related.minimum}` : "")}
              </span>
            )}
          </>
        ),
      },
    };
  });

  return (
    <div className="dependency-graph">
      {chain.length > 0 && (
        <div className="notice">
          <b>Measured delay chain</b>
          <ol>
            {chain.map((link) => (
              <li key={link.target}>
                {link.source} → {link.target} · {timingLabel(link.timing)} ·{" "}
                {link.target} moves from {link.before} to {link.after}
              </li>
            ))}
          </ol>
        </div>
      )}
      <div className="actions" id="graph-tools" tabIndex={-1}>
        <button
          type="button"
          className="line-btn"
          aria-pressed={full}
          onClick={() => setFull(!full)}
        >
          Full plan graph
        </button>
        {graph.outside > 0 && (
          <button
            type="button"
            className="line-btn"
            aria-pressed={outside}
            onClick={() => setOutside(!outside)}
          >
            {outside ? "Hide" : "Show"} {graph.outside}{" "}
            {graph.outside === 1 ? "successor" : "successors"} outside plan
          </button>
        )}
        <button
          type="button"
          className="line-btn"
          aria-pressed={text}
          onClick={() => setText(!text)}
        >
          Text view
        </button>
        <a href="#registration-evidence">Registration evidence</a>
        <small role="status">
          {full ? "Full plan" : "Direct links"} · {graph.codes.length} courses ·{" "}
          {links.length} links
        </small>
      </div>
      {!links.length && (
        <small>No course dependencies found in this view.</small>
      )}
      {text ? (
        <ul className="dependency-list">
          {graph.codes.map((code) => {
            const incoming = links.filter((l) => l.target === code);
            return (
              <li key={code}>
                <button
                  type="button"
                  className="plain"
                  aria-current={code === selected}
                  onClick={() => onSelect(code)}
                >
                  {code}
                </button>{" "}
                {context(code)}
                {incoming.length > 0 && (
                  <ul>
                    {incoming.map((link, i) => (
                      <li key={i}>
                        {link.source} · {timingLabel(link.timing)}
                        {link.minimum &&
                          ` · ${link.minimum} or better${link.timing === "prior_or_same" ? " if prior" : ""}`}{" "}
                        · {status(link)} in baseline
                        {link.approval &&
                          ` · Approval ${link.approval} for ${link.replaces}`}
                        {link.delay && " · Measured delay"}
                      </li>
                    ))}
                  </ul>
                )}
                {code !== selected && incoming.length > 0 && (
                  <small>{rules.get(code)}</small>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <>
          <div className="dependency-key">
            <span>Prior term</span>
            <span>Prior or same term</span>
            <span>Same term only</span>
            {links.some((l) => !l.timing) && <span>Timing unconfirmed</span>}
          </div>
          <div
            className="dependency-map"
            style={{ height: `calc(${span}px + var(--card-height) + 4rem)` }}
          >
            <ReactFlow
              key={JSON.stringify([selected, full, chain, outside])}
              aria-label="Course dependencies. Use Text view for keyboard navigation."
              nodes={nodes}
              edges={links.map(edge)}
              onNodeClick={(_, node) => onSelect(node.id)}
              nodesConnectable={false}
              nodesDraggable={false}
              nodesFocusable={false}
              edgesFocusable={false}
              elementsSelectable={false}
              deleteKeyCode={null}
              zoomOnScroll={false}
              preventScrolling={false}
              minZoom={0.05}
              fitView
              fitViewOptions={
                full || chain.length
                  ? {
                      maxZoom: 1,
                      nodes: full
                        ? undefined
                        : nodes.filter(
                            (n) =>
                              n.id === selected ||
                              chain.some((step) => step.target === n.id),
                          ),
                    }
                  : {
                      minZoom: 0.8,
                      maxZoom: 1,
                      padding: 0.08,
                    }
              }
            >
              <Controls showInteractive={false} />
            </ReactFlow>
          </div>
          <small>
            Select a course to inspect it or drag to pan. Matching option
            numbers belong together. Text view lists every link.
          </small>
        </>
      )}
      <div className="stack" id="registration-evidence" tabIndex={-1}>
        <h3>
          {selected} ·{" "}
          {entry?.title ?? assigned[0]?.title ?? "Course details unavailable"}
        </h3>
        {!attempts.length && <small>No attempt on record</small>}
        {attempts.map((a) => (
          <small key={a.id}>
            Record · {a.term} · {a.status.replace("_", " ")}
            {a.grade && ` · ${a.grade}`}
            {a.topic && ` · ${a.topic}`}
          </small>
        ))}
        {assigned.map(({ attempt, enrollment }) => (
          <div key={attempt.id}>
            <small>
              Plan · {attempt.term}
              {attempt.topic && ` · ${attempt.topic}`} ·{" "}
              {attempt.origin === "transfer"
                ? "Conditional transfer credit"
                : enrollment.coverage === "unconfirmed"
                  ? "Registration unconfirmed"
                  : enrollment.coverage === "prior_edition"
                    ? "Earlier requirements only"
                    : enrollment.qualified
                      ? "Registration conditions met"
                      : "Check registration conditions"}
            </small>
            <RegistrationProof proof={enrollment} record={inputs.record} />
          </div>
        ))}
        {!assigned.length && <small>No placement in this plan</small>}
        <div>{rules.get(selected) ?? "Registration rule unavailable."}</div>
        {entry?.placement && (
          <PlacementGuide
            key={selected}
            course={selected}
            profile={entry.placement}
            sources={book.sources}
          />
        )}
        <SemesterListings
          key={"semester-" + selected}
          course={selected}
          sources={book.sources}
        />
        {entry && entry.coverage !== "current" && (
          <small>
            Confirm this{" "}
            {entry.coverage === "prior_edition"
              ? "prior edition"
              : "unconfirmed"}{" "}
            rule before registering.
          </small>
        )}
      </div>
      <a href="#graph-tools">Back to dependencies</a>
    </div>
  );
}
