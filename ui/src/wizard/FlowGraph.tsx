/**
 * The eight stages as a directed graph (FR-UI-77, rebuild plan B.6). The ordered list *is* the
 * graph: eight `li.stage > a.stage-row`, placed by CSS grid into four phase columns (Prepare ·
 * Read · Grade · Deliver). Prepare runs two lanes, Class (1) and Test (2 → 3 → 4), and they
 * join at Upload the papers (5). Export is the Results screen's button, not a node. A screen
 * reader and the tests read an ordinary eight-item list; only the edges `<svg>` is decorative
 * (`aria-hidden`).
 *
 * Edges are measured from the laid-out nodes, so the same paths follow the graph when it turns
 * top-to-bottom below 1024 px; below 640 px it is a plain vertical stepper and the edges hide.
 */

import { useLayoutEffect, useRef, useState } from "react";
import { Flag } from "lucide-react";
import type { StageRow } from "./derivation";
import { STAGE_ROUTES } from "./derivation";
import { StageBadge } from "./StateBadge";
import { stageStateLabel } from "./vocabulary";

/** Every edge of the graph: from → to, by stage number. Stage 5 needs a class (1) and a
 * published test (4); everything after it follows the run in order. */
export const FLOW_EDGES: ReadonlyArray<readonly [number, number]> = [
  [1, 5],
  [2, 3],
  [3, 4],
  [4, 5],
  [5, 6],
  [6, 7],
  [7, 8],
];

/** The four phases, in column order, and the stages each holds. */
const PHASES: ReadonlyArray<{ name: string; className: string }> = [
  { name: "Prepare", className: "flow-phase-prepare" },
  { name: "Read", className: "flow-phase-read" },
  { name: "Grade", className: "flow-phase-grade" },
  { name: "Deliver", className: "flow-phase-deliver" },
];

interface EdgePath {
  key: string;
  d: string;
  tone: "done" | "pending" | "current";
}

/** A cubic path from one node to the next: sideways when the target sits to the right,
 * downwards otherwise (the turned layout). Coordinates are relative to the graph box. */
function edgePath(from: DOMRect, to: DOMRect, box: DOMRect): string {
  const sideways = to.left >= from.right - 1;
  if (sideways) {
    const x1 = from.right - box.left;
    const y1 = from.top + from.height / 2 - box.top;
    const x2 = to.left - box.left;
    const y2 = to.top + to.height / 2 - box.top;
    const mid = (x1 + x2) / 2;
    return `M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`;
  }
  const x1 = from.left + from.width / 2 - box.left;
  const y1 = from.bottom - box.top;
  const x2 = to.left + to.width / 2 - box.left;
  const y2 = to.top - box.top;
  const mid = (y1 + y2) / 2;
  return `M ${x1} ${y1} C ${x1} ${mid}, ${x2} ${mid}, ${x2} ${y2}`;
}

export function FlowGraph({
  rows,
  current,
  stageHref,
}: {
  rows: StageRow[];
  /** The stage the hero names (1-based), or null once every stage is done. */
  current: number | null;
  stageHref: (stageRoute: string) => string;
}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState<EdgePath[]>([]);
  const [size, setSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });
  const stateOf = (index: number): string => rows[index - 1]?.state ?? "not_started";
  const signature = rows.map((row) => row.state).join(",") + `|${current ?? ""}`;

  useLayoutEffect(() => {
    const box = boxRef.current;
    if (box === null) return undefined;
    const measure = (): void => {
      const frame = box.getBoundingClientRect();
      const node = (n: number): DOMRect | null =>
        box.querySelector<HTMLElement>(`li.flow-s${n}`)?.getBoundingClientRect() ?? null;
      const next: EdgePath[] = [];
      for (const [from, to] of FLOW_EDGES) {
        const a = node(from);
        const b = node(to);
        if (a === null || b === null || a.width === 0 || b.width === 0) continue;
        const tone: EdgePath["tone"] =
          to === current ? "current" : stateOf(from) === "done" ? "done" : "pending";
        next.push({ key: `${from}-${to}`, d: edgePath(a, b, frame), tone });
      }
      setEdges(next);
      setSize({ w: frame.width, h: frame.height });
    };
    measure();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(box);
    window.addEventListener("resize", measure);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", measure);
    };
    // `signature` captures every input the paths depend on.
  }, [signature]);

  return (
    <div className="flow-graph" ref={boxRef}>
      <div className="flow-phases">
        {PHASES.map((phase) => (
          <span key={phase.name} className={`flow-phase ${phase.className}`}>
            {phase.name}
          </span>
        ))}
      </div>
      <svg
        className="flow-edges"
        aria-hidden="true"
        focusable="false"
        width={size.w}
        height={size.h}
        viewBox={`0 0 ${size.w} ${size.h}`}
      >
        {edges.map((edge) => (
          <path key={edge.key} d={edge.d} className={`flow-edge flow-edge-${edge.tone}`} />
        ))}
      </svg>
      <ol className="steps flow-nodes" aria-label="The eight stages">
        {rows.map((row) => {
          const target = row.actionRoute ?? STAGE_ROUTES[row.index - 1] ?? "/";
          const here = row.index === current;
          // A Done stage offers no action (VI-042); the derivation already drops it, and the
          // graph never renders one either way.
          const action = row.state === "done" ? null : row.action;
          return (
            <li
              key={row.index}
              className={`stage stage-${row.state} flow-s${row.index}${here ? " is-current" : ""}`}
              title={row.state === "needs_attention" && row.detail !== "" ? row.detail : undefined}
            >
              {here && (
                <span className="flow-flag">
                  <Flag size={12} aria-hidden="true" />
                  You are here
                </span>
              )}
              <a
                className="stage-row"
                href={stageHref(target)}
                aria-current={here ? "step" : undefined}
                aria-label={`Stage ${row.index}: ${row.label}, ${stageStateLabel(row.state)}${
                  row.detail === "" ? "" : `. ${row.detail}`
                }`}
              >
                <span className="stage-head">
                  <span className="stage-num" aria-hidden="true">
                    {row.index}
                  </span>
                  <span className="stage-label">{row.label}</span>
                </span>
                <StageBadge state={row.state} />
                <span className="stage-detail" data-field={`home.stage${row.index}_detail`}>
                  {row.detail}
                </span>
                {action !== null && (
                  <span className="stage-action">
                    <span className="visually-hidden">Next action: </span>
                    {action}
                  </span>
                )}
              </a>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
