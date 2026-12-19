import { useEffect, useMemo, useRef, useState, type ComponentType, type ReactElement } from "react";
import { flushSync } from "react-dom";
import type { ContextDoc } from "./api";
import { ContextDocContext } from "./components/GradeFooter";
import { HelpPanel } from "./components/HelpPanel";
import { Navigate, type SelectionPatch } from "./navigate";
import { SelectionContext } from "./selection";
import { BlindSample } from "./screens/BlindSample";
import { ClassSetup } from "./screens/ClassSetup";
import { DraftEditor } from "./screens/DraftEditor";
import { Help } from "./screens/Help";
import { Issues } from "./screens/Issues";
import { Jobs } from "./screens/Jobs";
import { Logs } from "./screens/Logs";
import { MarkedExamples } from "./screens/MarkedExamples";
import { Monitor } from "./screens/Monitor";
import { PackageSetup } from "./screens/PackageSetup";
import { PackageAuthor } from "./screens/PackageAuthor";
import { Parked } from "./screens/Parked";
import { PastTests } from "./screens/PastTests";
import { Papers } from "./screens/Papers";
import { Results } from "./screens/Results";
import { GradesByQuestion } from "./screens/GradesByQuestion";
import { Drawer } from "./components/ui/Dialog";
import { Review } from "./screens/Review";
import { ReviewDraft } from "./screens/ReviewDraft";
import { RunStart } from "./screens/RunStart";
import { Settings } from "./screens/Settings";
import { StudentDetail } from "./screens/StudentDetail";
import { SystemStatus } from "./screens/SystemStatus";
import { TestRubrics } from "./screens/TestRubrics";
import { WholeGradeSample } from "./screens/WholeGradeSample";
import { NotFound } from "./screens/screens";
import { useContextPoll } from "./useContextPoll";
import { ContextHeader } from "./wizard/ContextHeader";
import {
  deriveWizard,
  impactLine,
  nextLine,
  resolveSelection,
  type Selection,
} from "./wizard/derivation";
import { Sidebar } from "./wizard/Sidebar";
import { WizardHome } from "./wizard/WizardHome";
import { useWizardReads } from "./wizard/useWizardReads";
import { ToastHost, Skeleton } from "./state/StateDisplay";
import { OutcomeHost } from "./components/Outcome";

/**
 * The console's shell (FR-CONSOLE-47). Hash-based routing: the server answers only `/` and
 * `/assets/…` and owes an unknown path a 404, so the routes live in the fragment and
 * navigation never leaves the origin. The wizard is the hub — the wizard home at `/`, the
 * context header and the sidebar ride every screen, and the address carries the teacher's
 * selection (class, package, run) as opaque refs in the fragment's query, never anything
 * stored (`CT-UI-07`).
 */

/** The lifecycle screens the redesign keeps; later stories fill the remaining routes. */
const ROUTES: Record<string, ComponentType> = {
  "/monitor": Monitor,
  "/review": Review,
  "/results": Results,
  "/status": SystemStatus,
};

/**
 * FR-UI-74: every route declares one page width — `narrow` 720 (focused forms and tasks),
 * `default` 1040, or `wide` 1280 (tables and editors). The container sits left-aligned beside
 * the sidebar, so the h1 starts at the same x on every route.
 */
type PageWidth = "narrow" | "default" | "wide";

const WIDE = new Set(["/results", "/results/questions", "/jobs", "/logs", "/past", "/package/edit", "/review", "/papers"]);
const NARROW = new Set(["/review/blind", "/run", "/package/author"]);

function widthOf(path: string): PageWidth {
  if (path.startsWith("/results/students/")) return "wide";
  if (WIDE.has(path)) return "wide";
  if (NARROW.has(path)) return "narrow";
  return "default";
}

/** FR-UI-74: nested screens show their parent as a breadcrumb. */
function parentOf(path: string): { label: string; path: string } | null {
  if (path.startsWith("/results/")) return { label: "Results", path: "/results" };
  if (path === "/review/blind") return { label: "Review", path: "/review" };
  if (path.startsWith("/package/") && path !== "/package/view") {
    return { label: "Test package", path: "/package" };
  }
  return null;
}

/** A results row's student link: `#/results/students/<submission id>`. */
const STUDENT_ROUTE = /^\/results\/students\/([^/]+)$/;

/** The selection keys the address carries (`CT-UI-07`: opaque refs, nothing else). */
const SELECTION_KEYS = ["class", "package", "run"] as const;

interface Address {
  path: string;
  params: URLSearchParams;
}

/** An empty document: what the wizard derives from before the context read has answered. */
const EMPTY_CONTEXT: ContextDoc = { classes: [], cohorts: [], packages: [], runs: [] };

function addressOf(hash: string): Address {
  const raw = hash.replace(/^#/, "");
  if (!raw.startsWith("/")) {
    return { path: "/", params: new URLSearchParams() };
  }
  const mark = raw.indexOf("?");
  if (mark === -1) {
    return { path: raw, params: new URLSearchParams() };
  }
  return { path: raw.slice(0, mark), params: new URLSearchParams(raw.slice(mark + 1)) };
}

export function App() {
  const [address, setAddress] = useState<Address>(() => addressOf(window.location.hash));
  const [helpOpen, setHelpOpen] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const { context, failed, retry } = useContextPoll();
  /** True once the current click has navigated through `goTo`. */
  const navigated = useRef(false);

  useEffect(() => {
    const follow = (): void => {
      // Commit the new screen inside the hashchange event: the heading, the container and the
      // screen's own read must all be in place before the navigation returns, so a client that
      // waits for the address to change then reads the DOM never sees the previous screen
      // (CT-UI-04's "one click loads the screen").
      flushSync(() => {
        setAddress(addressOf(window.location.hash));
        setNavOpen(false);
      });
    };
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);

  // The selection: the address's explicit refs win when they still name something; the
  // rest falls back to what the context read can stand behind (a lone entity selects
  // itself, a selected run names its package, the class's newest run is in focus).
  const selection = useMemo<Selection>(
    () =>
      resolveSelection(context ?? EMPTY_CONTEXT, {
        class: address.params.get("class") ?? undefined,
        package: address.params.get("package") ?? undefined,
        run: address.params.get("run") ?? undefined,
      }),
    [context, address],
  );

  // The supplemental reads live in the shell, not on the wizard home: the compact strip on
  // every secondary page and the full stepper derive from the same answered reads, so no
  // stage state is ever rendered from the absence of a read.
  const reads = useWizardReads(context, selection);

  // One derivation, feeding both the wizard home's full rows and the sidebar's strip.
  const rows = useMemo(
    () =>
      deriveWizard(context ?? EMPTY_CONTEXT, selection, {
        papers: reads.papers.data,
        parked: reads.parked.data,
        jobs: reads.jobs.data,
        impact: reads.impact.data,
      }),
    [context, selection, reads],
  );
  const next = useMemo(() => nextLine(rows), [rows]);
  // The IMPACT line: the impact read's own wording; with no published version to read, the
  // context alone answers — nothing unpublished can have anything downstream.
  const impact =
    reads.impact.data !== null
      ? impactLine(reads.impact.data)
      : context !== null && reads.publishedVersion === null
        ? "Nothing downstream yet."
        : null;
  const readsFailed =
    failed ||
    reads.papers.error !== null ||
    reads.parked.error !== null ||
    reads.jobs.error !== null ||
    reads.impact.error !== null;
  const retryAll = (): void => {
    retry();
    reads.papers.retry();
    reads.parked.retry();
    reads.jobs.retry();
    reads.impact.retry();
  };

  // A route may carry its own query (Results' Downloads view is `#/results?tab=downloads`), so build the
  // params from that query and merge the selection's keys in — never append a second `?`.
  const stageHref = useMemo(
    () => (stageRoute: string) => {
      const mark = stageRoute.indexOf("?");
      const base = mark === -1 ? stageRoute : stageRoute.slice(0, mark);
      const params = new URLSearchParams(mark === -1 ? "" : stageRoute.slice(mark + 1));
      for (const key of SELECTION_KEYS) {
        const value = address.params.get(key);
        if (value !== null) params.set(key, value);
      }
      const query = params.toString();
      return `#${base}${query === "" ? "" : `?${query}`}`;
    },
    [address],
  );

  /** One navigation: set the fragment, keeping the selection threaded through it. A
   * route string may carry its own query (" /logs?tab=ai-calls&student=…") — those keys
   * merge over the selection's, so a screen can open another at a filtered view while
   * the class/package/run refs thread as always (`CT-UI-07`: opaque refs, nothing else). */
  const goTo = (path: string, patch?: SelectionPatch): void => {
    const mark = path.indexOf("?");
    const base = mark === -1 ? path : path.slice(0, mark);
    // Another screen keeps the selection and nothing else: this screen's own view (its tab, its
    // filters) means nothing there. The same screen keeps its view, unless it is asked for by its
    // bare route, which is its first view.
    const sameView = base === address.path && (mark !== -1 || patch !== undefined);
    const params = new URLSearchParams(
      [...address.params].filter(([key]) =>
        sameView || (SELECTION_KEYS as readonly string[]).includes(key)));
    if (mark !== -1) {
      for (const [key, value] of new URLSearchParams(path.slice(mark + 1))) {
        params.set(key, value);
      }
    }
    if (patch !== undefined) {
      for (const key of SELECTION_KEYS) {
        const value = patch[key];
        if (value === undefined) continue;
        if (value === null) {
          params.delete(key);
        } else {
          params.set(key, value);
        }
      }
    }
    const query = params.toString();
    navigated.current = true;
    window.location.hash = `#${base}${query === "" ? "" : `?${query}`}`;
  };

  // A plain click on an in-app link keeps the chosen class, test and run. Without this the
  // browser follows the link's bare address after the screen's own navigation and drops them:
  // the next screen then shows whichever run is newest, not the one the teacher was reading.
  useEffect(() => {
    const begin = (): void => {
      navigated.current = false;
    };
    const follow = (event: MouseEvent): void => {
      const link = event.target instanceof Element ? event.target.closest("a[href^='#/']") : null;
      if (link === null || event.defaultPrevented || event.button !== 0
        || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
        return;
      }
      event.preventDefault();
      if (!navigated.current) {
        window.location.hash = stageHref((link.getAttribute("href") ?? "#/").slice(1));
      }
    };
    document.addEventListener("click", begin, true);
    document.addEventListener("click", follow);
    return () => {
      document.removeEventListener("click", begin, true);
      document.removeEventListener("click", follow);
    };
  }, [stageHref]);

  const student = STUDENT_ROUTE.exec(address.path);
  let screen: ReactElement;
  if (student !== null) {
    screen = <StudentDetail submissionId={student[1] ?? ""} />;
  } else if (address.path === "/review/blind") {
    screen = <BlindSample />;
  } else if (address.path === "/results/questions") {
    screen = <GradesByQuestion />;
  } else if (address.path === "/results/whole-grade") {
    screen = <WholeGradeSample />;
  } else if (address.path === "/help") {
    // The help screen reads nothing of its own (TC-REQ-129), so its degradation
    // (FR-UI-07) rides the shell's context read's failure: a named message and the
    // context read's retry, the same recoverable shape every other screen renders.
    screen = <Help failed={failed} onRetry={retry} />;
  } else if (address.path === "/") {
    screen = (
      <WizardHome
        rows={rows}
        next={next}
        impact={impact}
        stageHref={stageHref}
        failed={readsFailed}
        retry={retryAll}
        papers={reads.papers.data}
        parked={reads.parked.data}
      />
    );
  } else if (address.path === "/package") {
    screen = <PackageSetup context={context} />;
  } else if (address.path === "/class") {
    screen = <ClassSetup classId={selection.classId} />;
  } else if (address.path === "/papers") {
    screen = <Papers context={context} selection={selection} />;
  } else if (address.path === "/run") {
    screen = <RunStart context={context} selection={selection} />;
  } else if (address.path === "/issues") {
    screen = <Issues runId={selection.runId} />;
  } else if (address.path === "/logs") {
    screen = <Logs runId={selection.runId} params={address.params} />;
  } else if (address.path === "/parked") {
    screen = <Parked />;
  } else if (address.path === "/past") {
    screen = <PastTests classId={selection.classId} />;
  } else if (address.path === "/jobs") {
    screen = <Jobs />;
  } else if (address.path === "/settings") {
    screen = <Settings />;
  } else if (address.path === "/package/view") {
    // FR-CONSOLE-104 / FR-UI-61: the loaded test and its rubrics, read-only. The address
    // may carry the exact version Results links; otherwise the screen asks by the selected
    // package and the server resolves its published version.
    screen = <TestRubrics params={address.params} />;
  } else if (address.path === "/package/author") {
    screen = <PackageAuthor upload={address.params.get("view") === "upload"} />;
  } else if (address.path === "/package/examples") {
    screen = <MarkedExamples context={context} />;
  } else if (address.path === "/package/review") {
    screen = <ReviewDraft packageId={selection.packageId} />;
  } else if (address.path === "/package/edit") {
    screen = (
      <DraftEditor
        packageId={selection.packageId}
        publishedVersion={reads.publishedVersion}
        impact={reads.impact}
      />
    );
  } else {
    const Route = ROUTES[address.path];
    if (Route !== undefined) {
      screen = <Route />;
    } else {
      screen = <NotFound />;
    }
  }

  const runningJobs =
    reads.jobs.data === null ? null : reads.jobs.data.jobs.filter((job) => job.state === "running").length;
  const counts: Partial<Record<string, number>> = {
    "/parked": reads.parked.data?.counts.total ?? 0,
    "/jobs": runningJobs ?? 0,
  };
  const width = widthOf(address.path);
  const parent = parentOf(address.path);
  const sidebar = (
    <Sidebar
      rows={context === null ? null : rows}
      route={address.path}
      tab={address.params.get("tab")}
      stageHref={stageHref}
      counts={counts}
    />
  );

  return (
    <Navigate.Provider value={goTo}>
      <ContextDocContext.Provider value={context}>
      <SelectionContext.Provider value={selection}>
      <ToastHost>
      <OutcomeHost route={address.path}>
        <div className="shell">
          <ContextHeader
            context={context}
            selection={selection}
            onSelection={(patch) => goTo(address.path, patch)}
            onHelp={() => setHelpOpen(!helpOpen)}
            helpOpen={helpOpen}
            runningJobs={runningJobs}
            onNav={() => setNavOpen(true)}
          />
          <div className="shell-body">
            <div className="sidebar-rail">{sidebar}</div>
            {/* `tabIndex={-1}`: the fallback focus target when a screen carries no heading
             * and the toast stack's last dismissal orphans the focus (FR-UI-57). */}
            <main className={`screen screen-${width}`} data-width={width} tabIndex={-1}>
              {context === null && !failed ? (
                // The context read names the class, test and run every screen reads by
                // (FR-UI-72). Waiting for it before mounting the screen means a screen's
                // read is issued once, for the right subject, and the `main` heading keeps
                // meaning "this screen is loaded" rather than "the shell mounted".
                <Skeleton />
              ) : (
                <>
                  {parent !== null && (
                    <nav className="breadcrumbs" aria-label="Breadcrumb">
                      <a href={stageHref(parent.path)}>{parent.label}</a>
                      <span aria-hidden="true"> › </span>
                    </nav>
                  )}
                  {screen}
                </>
              )}
            </main>
          </div>
          {navOpen && (
            <Drawer title="Navigation" side="left" className="nav-drawer" onClose={() => setNavOpen(false)}>
              {sidebar}
            </Drawer>
          )}
          {helpOpen && (
            <HelpPanel
              route={address.path}
              refs={[
                selection.classId,
                selection.packageId,
                selection.runId,
              ].filter((ref): ref is string => ref !== null)}
              onClose={() => setHelpOpen(false)}
            />
          )}
        </div>
      </OutcomeHost>
      </ToastHost>
      </SelectionContext.Provider>
      </ContextDocContext.Provider>
    </Navigate.Provider>
  );
}
