import { useContext, useMemo, useState } from "react";
import type { PastTestRun, PastTestsDoc } from "../api";
import { PackageRecord } from "../components/Agreement";
import { ContextDocContext } from "../components/GradeFooter";
import { ReadScreen } from "../components/ReadScreen";
import { DataTable, StatusPill, type Column } from "../components/ui";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { entityStateLabel, entityTone, versionName } from "../wizard/vocabulary";
import { ledgerEntries } from "../wizard/derivation";
import { formatDate, plural } from "../components/ui/format";
import "../styles/screens/past-tests.css";

/**
 * Past tests (FR-CONSOLE-70, FR-UI-92): every grading run the console holds, newest first —
 * its class, the test it graded, when it ran and how it ended — so a teacher asked about a
 * test weeks later finds it without guessing runs one by one. The table is filtered by the
 * class the header shows, and "All classes" widens it to every class; there is no second
 * class picker (VI-223). Each row's Open link opens the run's results.
 */

/** A date the teacher reads ("14 Mar 2026"), or a dash for a run that never started. */
export function shortDate(at: string | null | undefined): string {
  if (!at) return "—";
  const when = new Date(at);
  if (Number.isNaN(when.getTime())) return at;
  return formatDate(when, { dateOnly: true });
}

/** One run in words: "7b-english · physics-v2 · 14 Mar 2026". */
export function runLabel(run: {
  cohort_id: string;
  package_version_id: string;
  started_at: string | null;
}): string {
  return `${run.cohort_id} · ${versionName(run.package_version_id)} · ${shortDate(run.started_at)}`;
}

type RunFilter = "all" | "done" | "running";

const FILTERS: ReadonlyArray<{ id: RunFilter; label: string }> = [
  { id: "all", label: "All" },
  { id: "done", label: "Done" },
  { id: "running", label: "Running" },
];

function matchesFilter(run: PastTestRun, filter: RunFilter): boolean {
  if (filter === "all") return true;
  if (filter === "done") return run.status === "complete" || run.status === "results_ready";
  return run.status === "running";
}

export function PastTests({ classId }: { classId: string | null }) {
  const read = useScreenRead<PastTestsDoc>("/api/v1/past-tests");
  const navigate = useNavigate();
  const context = useContext(ContextDocContext);
  const [allClasses, setAllClasses] = useState(false);
  const [filter, setFilter] = useState<RunFilter>("all");

  const classLabels = useMemo(
    () => new Map((context === null ? [] : ledgerEntries(context)).map((entry) => [entry.cohort_id, entry.label])),
    [context],
  );
  const headerClassLabel = classId === null ? null : classLabels.get(classId) ?? null;

  return (
    <ReadScreen title="Past tests" read={read}>
      {(doc) => {
        const scoped = allClasses || classId === null
          ? doc.runs
          : doc.runs.filter((run) => run.cohort_id === classId);
        const runs = scoped.filter((run) => matchesFilter(run, filter));
        const empty = doc.runs.length === 0
          ? "No test has been graded yet. Past tests appear here once a grading run starts."
          : scoped.length === 0
            ? "No grading run for this class yet."
            : "No grading run matches this filter.";
        const columns: Column<PastTestRun>[] = [
          {
            key: "class",
            header: "Class",
            cell: (run) => classLabels.get(run.cohort_id) ?? "This class",
          },
          { key: "test", header: "Test", cell: (run) => versionName(run.package_version_id) },
          {
            key: "dates",
            header: "Dates",
            cell: (run) => run.completed_at === null
              ? shortDate(run.started_at)
              : `${shortDate(run.started_at)} – ${shortDate(run.completed_at)}`,
          },
          {
            key: "state",
            header: "State",
            cell: (run) => (
              <StatusPill tone={entityTone(run.status)} label={entityStateLabel(run.status)} size="sm" />
            ),
          },
          {
            key: "students",
            header: "Students",
            numeric: true,
            cell: (run) => run.students.length,
          },
        ];

        return (
          <>
            <p className="page-subtitle">
              Every grading run for your classes, newest first. Open one to see its results,
              reports and downloads.
            </p>
            <div className="past-filters">
              <div className="past-filter-group" role="group" aria-label="Filter by run state">
                {FILTERS.map((option) => (
                  <button
                    key={option.id}
                    type="button"
                    className={`button button-sm${filter === option.id ? " button-secondary" : " button-tertiary"}`}
                    aria-pressed={filter === option.id}
                    onClick={() => setFilter(option.id)}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                className={`button button-sm${allClasses ? " button-secondary" : " button-tertiary"}`}
                aria-pressed={allClasses}
                onClick={() => setAllClasses(!allClasses)}
              >
                All classes
              </button>
              <span className="past-scope">
                {allClasses || classId === null
                  ? "Showing every class."
                  : `Showing ${headerClassLabel ?? "the class in the header"}.`}
              </span>
            </div>
            <div
              role="region"
              aria-label="Every grading run, newest first"
              data-field="past.runs"
            >
              <DataTable
                columns={columns}
                rows={runs}
                rowKey={(run) => run.run_id}
                empty={empty}
                actions={(run) => (
                  <a
                    className="past-open"
                    href="#/results"
                    onClick={(event) => {
                      event.preventDefault();
                      navigate("/results", { class: run.cohort_id, run: run.run_id });
                    }}
                  >
                    Open
                  </a>
                )}
              />
            </div>
            {/* FR-UI-43: each test version these runs graded, once, with its record. */}
            {[...new Set(runs.map((run) => run.package_version_id))].map((versionId) => (
              <PackageRecord key={versionId} versionId={versionId} name={versionName(versionId)} />
            ))}
            {doc.unreadable_runs > 0 && (
              <p className="step-note">
                The grades of {plural(doc.unreadable_runs, "run")} could not be read; they are listed without
                their students.
              </p>
            )}
          </>
        );
      }}
    </ReadScreen>
  );
}
