/**
 * The sidebar (FR-UI-73, amends FR-CONSOLE-47): Home, then **Grading day** (the eight stages as
 * a labelled vertical mini-stepper with status icons and a connecting line), **Records**,
 * **Operations** (collapsed by default, with count badges) and the footer. The structure is
 * identical on every route — no item moves between screens — and the current screen's item
 * carries the active fill, the left bar and weight 600. Every row links; nothing here posts.
 */

import { useState } from "react";
import {
  BookOpen,
  Boxes,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  FileText,
  History,
  House,
  ListChecks,
  ScrollText,
  Settings,
  Activity,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { STAGE_ROUTES, type StageRow } from "./derivation";
import { StageBadge } from "./StateBadge";
import { STAGE_LABELS } from "./vocabulary";

interface LinkSpec {
  label: string;
  path: string;
  icon: LucideIcon;
}

const RECORD_LINKS: LinkSpec[] = [
  { label: "Results", path: "/results", icon: ListChecks },
  // FR-CONSOLE-70: every test graded before, findable by class or by a student's name.
  { label: "Past tests", path: "/past", icon: History },
  // FR-CONSOLE-104: the loaded test and its rubrics, always one click away.
  { label: "Test & rubrics", path: "/package/view", icon: FileText },
];

const OPERATION_LINKS: LinkSpec[] = [
  { label: "Parked", path: "/parked", icon: TriangleAlert },
  { label: "Issues", path: "/issues", icon: ClipboardList },
  { label: "Jobs", path: "/jobs", icon: Boxes },
  { label: "Logs", path: "/logs", icon: ScrollText },
];

const FOOTER_LINKS: LinkSpec[] = [
  { label: "Settings", path: "/settings", icon: Settings },
  { label: "System status", path: "/status", icon: Activity },
  { label: "Manuals & help", path: "/help", icon: BookOpen },
];

const OPERATIONS_KEY = "daymark.sidebar.operations";

function readOpen(): boolean {
  try {
    return window.localStorage.getItem(OPERATIONS_KEY) === "open";
  } catch {
    return false;
  }
}

function writeOpen(open: boolean): void {
  try {
    window.localStorage.setItem(OPERATIONS_KEY, open ? "open" : "closed");
  } catch {
    // Storage refused (private mode, a locked-down profile): the state just does not persist.
  }
}

export interface SidebarProps {
  /** The derived stages, or null while the context read has not landed. */
  rows: StageRow[] | null;
  route: string;
  /** The view a route carries in its query (Results' `tab`), so Downloads can own the view. */
  tab?: string | null;
  /** Builds a stage link with the current selection threaded through the address. */
  stageHref: (stageRoute: string) => string;
  /** Count badges for the Operations items, by path; zero or absent shows none. */
  counts?: Partial<Record<string, number>>;
}

/** The screen a route belongs to in the sidebar: every Results view lights Records → Results
 * (the sidebar has no separate entry for the nested views). */
function activePath(route: string): string {
  if (route.startsWith("/results")) return "/results";
  return route;
}

/** The stage (0-based) whose screen a route is, or -1. */
const STAGE_FOR: Record<string, number> = {
  "/class": 0,
  "/package": 1,
  "/package/author": 1,
  "/package/examples": 1,
  "/package/edit": 2,
  "/package/review": 2,
  "/papers": 4,
  "/run": 6,
  "/monitor": 6,
  "/review": 7,
  "/review/blind": 7,
};

function stageFor(route: string): number {
  return STAGE_FOR[route] ?? -1;
}

function NavLink({
  spec,
  href,
  active,
  count,
}: {
  spec: LinkSpec;
  href: string;
  active: boolean;
  count?: number;
}) {
  const Icon = spec.icon;
  return (
    <a className={`side-link${active ? " is-active" : ""}`} href={href} aria-current={active ? "page" : undefined}>
      <Icon size={16} aria-hidden="true" />
      <span className="side-link-label">{spec.label}</span>
      {count !== undefined && count > 0 && (
        <span className="count-badge" data-field={`sidebar.counts.${spec.label.toLowerCase()}`}>
          {count}
        </span>
      )}
    </a>
  );
}

export function Sidebar({ rows, route, tab = null, stageHref, counts = {} }: SidebarProps) {
  // Stage 9 owns Results' Downloads view; Records → Results owns every other Results view.
  // Without this split the two entries name the same place and both light up.
  const exportView = route === "/results" && tab === "downloads";
  const active = exportView ? "" : activePath(route);
  // Exactly one item is active: a Records, Operations or footer link wins; otherwise the
  // first stage whose screen this is (stages 3/4, 6/7 and 8/9 share a screen).
  const linked = [...RECORD_LINKS, ...OPERATION_LINKS, ...FOOTER_LINKS].some((link) => link.path === active);
  const activeStage = exportView ? 8 : route === "/" || linked ? -1 : stageFor(route);
  const inOperations = OPERATION_LINKS.some((link) => link.path === active);
  const [operationsOpen, setOperationsOpen] = useState<boolean>(readOpen);
  // The group never opens by itself on its own routes: that would push the footer down and
  // break "the same items in the same places" (FR-UI-73, TC-UI-68). While it is closed the
  // toggle carries the you-are-here mark instead.
  const showOperations = operationsOpen;
  const operationsTotal = OPERATION_LINKS.reduce((sum, link) => sum + (counts[link.path] ?? 0), 0);

  const toggle = (): void => {
    const next = !operationsOpen;
    setOperationsOpen(next);
    writeOpen(next);
  };

  return (
    <nav className="sidebar" aria-label="Console navigation" data-field="sidebar.counts">
      <a
        className={`side-link side-home${route === "/" ? " is-active" : ""}`}
        href={stageHref("/")}
        aria-current={route === "/" ? "page" : undefined}
      >
        <House size={16} aria-hidden="true" />
        <span className="side-link-label">Home</span>
      </a>

      {/* ADR-72: the home's old "Go to" card is gone; its "Destinations" landmark is this
       * group, whose eight stage links reach every lifecycle screen. */}
      <nav className="side-destinations" aria-label="Destinations">
      <p className="side-group" id="side-grading-day">Grading day</p>
      <ol className="strip" aria-label="The eight stages">
        {STAGE_ROUTES.map((stageRoute, offset) => {
          const index = offset + 1;
          const row = rows?.[offset] ?? null;
          const label = row?.label ?? STAGE_LABELS[offset] ?? `Stage ${index}`;
          const target = row?.actionRoute ?? stageRoute;
          const here = offset === activeStage;
          return (
            <li key={index} className="strip-step">
              <a
                className={`strip-row${here ? " is-active" : ""}`}
                href={stageHref(target)}
                aria-label={`Stage ${index}: ${label}`}
                aria-current={here ? "page" : undefined}
              >
                <span className="stage-num" aria-hidden="true">
                  {index}
                </span>
                <span className="strip-label">{label}</span>
                {row !== null && <StageBadge state={row.state} compact />}
              </a>
            </li>
          );
        })}
      </ol>
      </nav>

      <p className="side-group">Records</p>
      <ul className="side-links" aria-label="Screens">
        {RECORD_LINKS.map((link) => (
          <li key={link.path}>
            <NavLink spec={link} href={stageHref(link.path)} active={active === link.path} />
          </li>
        ))}
      </ul>

      <button
        type="button"
        className={`side-group side-group-toggle${inOperations && !showOperations ? " has-active" : ""}`}
        aria-expanded={showOperations}
        aria-label="Operations"
        aria-controls="side-operations"
        onClick={toggle}
      >
        {showOperations ? <ChevronDown size={14} aria-hidden="true" /> : <ChevronRight size={14} aria-hidden="true" />}
        Operations
        {inOperations && !showOperations && (
          <span className="side-group-current"> · {OPERATION_LINKS.find((link) => link.path === active)?.label}</span>
        )}
        {!showOperations && operationsTotal > 0 && <span className="count-badge">{operationsTotal}</span>}
      </button>
      <ul className="side-links" id="side-operations" aria-label="Operations" hidden={!showOperations}>
        {OPERATION_LINKS.map((link) => (
          <li key={link.path}>
            <NavLink spec={link} href={stageHref(link.path)} active={active === link.path} count={counts[link.path]} />
          </li>
        ))}
      </ul>

      <ul className="side-links side-footer" aria-label="More">
        {FOOTER_LINKS.map((link) => (
          <li key={link.path}>
            <NavLink spec={link} href={stageHref(link.path)} active={active === link.path} />
          </li>
        ))}
      </ul>
    </nav>
  );
}
