import { useContext, useMemo, useState } from "react";
import { ClipboardCopy, RefreshCw } from "lucide-react";
import { type SystemStatus as StatusDoc } from "../api";
import { GradersBlock } from "../components/GradersBlock";
import { ContextDocContext } from "../components/GradeFooter";
import { ReadScreen } from "../components/ReadScreen";
import { useSelection } from "../selection";
import { Button, Card, DataTable, KeyValueList, type Column } from "../components/ui";
import { entityStateLabel, versionName } from "../wizard/vocabulary";
import { ledgerEntries } from "../wizard/derivation";
import { formatDate } from "../components/ui/format";
import { useScreenRead } from "../useScreenRead";
import "../styles/screens/system-status.css";

/**
 * The system status screen (FR-UI-03, FR-UI-92): health at a glance. The subtitle names the
 * class and run the header shows (VI-225) — never "the console serves no run" while one is
 * in view — and the tiles and checks table report the state the status read answered. The
 * graders' measurements stay below, unchanged (FR-UI-46).
 */

type HealthState = "success" | "warning" | "danger" | "info" | "neutral";

const STATE_WORD: Record<HealthState, string> = {
  success: "Fine",
  warning: "Watch",
  danger: "Needs attention",
  info: "In progress",
  neutral: "Not checked",
};

interface HealthCheck {
  key: string;
  label: string;
  state: HealthState;
  detail: string;
}

interface HealthTile {
  key: string;
  label: string;
  value: string;
  sub: string;
  state: HealthState;
  field: string;
}

/** The lifecycle states the console can report, grouped by what the teacher should read:
 * finished, needing attention, moving, or not started yet. Unknown states stay neutral
 * (CT-CONSOLE-38). */
function runHealth(state: string | null, present: boolean): HealthState {
  if (!present) {
    return "warning";
  }
  switch (state) {
    case "complete":
    case "results_ready":
      return "success";
    case "failed":
    case "blocked":
    case "interrupted":
    case "status_unavailable":
    case "unavailable":
      return "danger";
    case "stopped":
    case "cancelled":
    case "paused":
    case "pausing":
      return "warning";
    case "pending":
    case "queued":
    case "not_started":
      return "neutral";
    default:
      return "info";
  }
}

function runDetail(state: string | null, present: boolean): string {
  if (!present) {
    return "No grading run has started yet.";
  }
  switch (state) {
    case "complete":
    case "results_ready":
      return "Every paper in the run has a grade.";
    case "failed":
      return "The run stopped before it finished; open Monitor for the reason.";
    case "blocked":
    case "interrupted":
      return "The run needs you before it can continue; open Monitor.";
    case "status_unavailable":
    case "unavailable":
      return "The console cannot read the run's state; open Monitor.";
    case "stopped":
    case "cancelled":
      return "The run was stopped before it finished.";
    case "paused":
      return "The run is paused.";
    case "running":
    case "finishing":
      return "The run is working through the papers.";
    case "pending":
    case "queued":
    case "not_started":
      return "The run has not started yet.";
    default:
      return state === null ? "The run's state is not known yet." : entityStateLabel(state);
  }
}

function shortDate(at: string | null): string {
  if (at === null) {
    return "—";
  }
  const when = new Date(at);
  return Number.isNaN(when.getTime()) ? at : formatDate(when, { dateOnly: true });
}

function HealthDot({ state }: { state: HealthState }) {
  return <span className={`health-dot health-dot-${state}`} data-check-state={state} aria-hidden="true" />;
}

/** The four tiles at the top: each one summarises a check, so its dot is that check's colour. */
function HealthTileView({ tile }: { tile: HealthTile }) {
  return (
    <div className="health-tile">
      <span className="health-tile-label">
        <HealthDot state={tile.state} />
        {tile.label}
      </span>
      <span className="health-tile-value" data-field={tile.field}>
        {tile.value}
      </span>
      <span className="health-tile-sub">{tile.sub}</span>
    </div>
  );
}

function checkColumns(): Column<HealthCheck>[] {
  return [
    {
      key: "state",
      header: "State",
      cell: (row) => (
        <span className="health-state">
          <HealthDot state={row.state} />
          <span>{STATE_WORD[row.state]}</span>
        </span>
      ),
    },
    { key: "check", header: "Check", cell: (row) => row.label },
    { key: "detail", header: "Detail", cell: (row) => row.detail },
  ];
}

export function SystemStatus() {
  const selection = useSelection();
  const context = useContext(ContextDocContext);
  const read = useScreenRead<StatusDoc>(
    "/api/v1/system-status",
    selection.runId === null ? undefined : { run_id: selection.runId },
  );
  const [copied, setCopied] = useState<"idle" | "copied" | "failed">("idle");

  const contextRun = useMemo(
    () => context?.runs.find((run) => run.run_id === selection.runId) ?? null,
    [context, selection.runId],
  );
  const classLabel = useMemo(() => {
    const cohortId = contextRun?.cohort_id ?? selection.classId;
    if (context === null || cohortId === null) {
      return null;
    }
    return ledgerEntries(context).find((entry) => entry.cohort_id === cohortId)?.label ?? null;
  }, [context, contextRun, selection.classId]);

  return (
    <ReadScreen title="System status" read={read}>
      {(data) => {
        const runPresent = data.run_id !== null;
        const runState = runHealth(data.run_status, runPresent);
        const engineOn = data.engine === "jev";
        const checks: HealthCheck[] = [
          {
            key: "run",
            label: "A grading run is in view",
            state: runPresent ? "success" : "warning",
            detail: runPresent
              ? "The console can describe a grading run."
              : "Start a run to grade papers.",
          },
          {
            key: "run-state",
            label: "The grading run's state",
            state: runState,
            detail: runDetail(data.run_status, runPresent),
          },
          {
            key: "engine",
            label: "A decision model is chosen",
            state: engineOn ? "success" : "neutral",
            detail: engineOn
              ? "A confident answer confirmed by one grader is final."
              : "Every answer is settled by the graders alone.",
          },
          {
            key: "cohorts",
            label: "Class records are readable",
            state: data.cohorts > 0 ? "success" : "warning",
            detail: data.cohorts === 0
              ? "No class record is stored yet."
              : `${data.cohorts} class ${data.cohorts === 1 ? "record" : "records"} readable.`,
          },
          {
            key: "packages",
            label: "Published tests are present",
            state: data.packages > 0 ? "success" : "warning",
            detail: data.packages === 0
              ? "No published test file is stored yet."
              : `${data.packages} published test ${data.packages === 1 ? "file" : "files"} present.`,
          },
        ];
        const graders = data.graders;
        if (graders !== undefined) {
          const measured = graders.criteria.filter(
            (criterion) => criterion.per_engine.decision.status === "measured",
          ).length;
          checks.push({
            key: "graders",
            label: "The graders are measured",
            state: measured > 0 ? "success" : "neutral",
            detail: measured > 0
              ? `${measured} ${measured === 1 ? "question has" : "questions have"} enough blind answers.`
              : "Not measured yet.",
          });
          const report = graders.consistency_report;
          const moved = report === null
            ? 0
            : Object.values(report.criteria).reduce((total, item) => total + item.moved, 0);
          const examples = report === null
            ? 0
            : Object.values(report.criteria).reduce((total, item) => total + item.examples, 0);
          checks.push({
            key: "examples",
            label: "Your marked examples still match",
            state: report === null
              ? "neutral"
              : report.outcome === "refused" || moved > 0
                ? "warning"
                : "success",
            detail: report === null
              ? "Not checked yet."
              : report.outcome === "refused"
                ? "The marked examples could not be marked again after the models changed."
                : moved > 0
                  ? `${moved} of ${examples} examples moved to a different level.`
                  : `Checked on ${shortDate(report.recorded_at)}; no example changed level.`,
          });
          const mvvp = graders.mvvp;
          checks.push({
            key: "validation",
            label: "The validation checks ran",
            state: mvvp === null ? "neutral" : mvvp.outcome === "ran" ? "success" : "warning",
            detail: mvvp === null
              ? "Not run yet."
              : mvvp.outcome === "ran"
                ? `Last run on ${shortDate(mvvp.recorded_at)}.`
                : "Not run: the checks would cost more than the run limit.",
          });
        }

        const runWords = runPresent && data.run_status !== null
          ? entityStateLabel(data.run_status)
          : "Not started";
        const runSub = runPresent
          ? `${versionName(data.package_version_id)}.`
          : "No run has started yet.";
        const tiles: HealthTile[] = [
          {
            key: "run",
            label: "Grading run",
            value: runWords,
            sub: runSub,
            state: runState,
            field: "status.run",
          },
          {
            key: "engine",
            label: "Decision model",
            value: engineOn ? "On" : "Off",
            sub: engineOn ? "Confident answers can be final." : "Every answer is settled by the panel.",
            state: engineOn ? "success" : "neutral",
            field: "status.engine",
          },
          {
            key: "cohorts",
            label: "Class records",
            value: String(data.cohorts),
            sub: "Class records this console serves.",
            state: data.cohorts > 0 ? "success" : "warning",
            field: "status.cohorts",
          },
          {
            key: "packages",
            label: "Published tests",
            value: String(data.packages),
            sub: "Test files this console serves.",
            state: data.packages > 0 ? "success" : "warning",
            field: "status.packages",
          },
        ];

        const subtitle = contextRun === null
          ? `Everything this computer needs to grade ${classLabel === null ? "tonight" : `${classLabel} tonight`}.`
          : `Everything this computer needs to grade ${classLabel ?? "your class"} — ` +
            `${versionName(contextRun.package_version_id)}, ${shortDate(contextRun.started_at)}.`;

        const copyForSupport = (): void => {
          const lines = [
            "System status",
            subtitle,
            ...tiles.map((tile) => `${tile.label}: ${tile.value} — ${tile.sub}`),
            "",
            ...checks.map((check) => `${STATE_WORD[check.state]} — ${check.label}: ${check.detail}`),
          ];
          if (navigator.clipboard === undefined) {
            setCopied("failed");
            return;
          }
          void navigator.clipboard.writeText(lines.join("\n")).then(
            () => setCopied("copied"),
            () => setCopied("failed"),
          );
        };

        return (
          <>
            <div className="status-head">
              <p className="page-subtitle">{subtitle}</p>
              <div className="status-head-actions">
                <Button variant="secondary" icon={<RefreshCw size={14} aria-hidden="true" />} onClick={read.retry}>
                  Check again
                </Button>
                <Button variant="secondary" icon={<ClipboardCopy size={14} aria-hidden="true" />} onClick={copyForSupport}>
                  Copy for support
                </Button>
              </div>
            </div>
            <div className="status-tiles">
              {tiles.map((tile) => (
                <HealthTileView key={tile.key} tile={tile} />
              ))}
            </div>
            {copied !== "idle" && (
              <p className={copied === "copied" ? "status-copied" : "status-copy-failed"} role="status">
                {copied === "copied"
                  ? "Copied. Paste it into your support message."
                  : "The console could not copy. Select the text on this page and copy it by hand."}
              </p>
            )}
            <div className="status-layout">
              <Card title="Checks" data-field="status.checks">
                <DataTable
                  columns={checkColumns()}
                  rows={checks}
                  rowKey={(row) => row.key}
                />
              </Card>
              <Card title="This console">
                <KeyValueList
                  rows={[
                    { key: "Serving", value: classLabel ?? (selection.classId === null ? "No class selected" : "This class") },
                    { key: "Grading run", value: runWords },
                    { key: "Decision model", value: engineOn ? "On" : "Off" },
                    { key: "Class records", value: String(data.cohorts) },
                    { key: "Published tests", value: String(data.packages) },
                  ]}
                />
              </Card>
            </div>
            {data.graders && <GradersBlock graders={data.graders} />}
          </>
        );
      }}
    </ReadScreen>
  );
}
