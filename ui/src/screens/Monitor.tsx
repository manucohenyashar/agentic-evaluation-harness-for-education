import {
  CircleAlert,
  CircleCheck,
  Clock,
  LoaderCircle,
  MoreHorizontal,
  Pause,
  Play,
} from "lucide-react";
import {
  type MonitorCriterion,
  type MonitorStage,
  type MonitorState as MonitorDoc,
} from "../api";
import { BLIND_SAMPLE_ROUTE } from "../components/HeldBack";
import { BusyButton, useReportedAction } from "../components/Outcome";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { ElapsedClock, clockPhase } from "../components/Elapsed";
import { ReadScreen } from "../components/ReadScreen";
import {
  runCommandDialog,
  runControlsFor,
  type RunControl,
} from "../components/RunCommands";
import { Button, DataTable, Menu, ProgressBar, StatusPill, type Tone } from "../components/ui";
import { formatMoney } from "../components/ui/format";
import { durationLabel, entityStateLabel } from "../wizard/vocabulary";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { useRunParams } from "../selection";
import "../styles/screens/monitor.css";

/**
 * The monitor screen (FR-UI-87): the run's state in a status header (state pill, elapsed,
 * cost so far, one progress ring), a five-stage pipeline in grading steps, and a per-criterion
 * judges-done table — never a per-student figure (R63). The controls are one contextual
 * primary (Pause or Resume) with Stop and Cancel behind ⋯; Delete appears only once the run
 * is stopped, as the menu's danger item. It is a live screen: the read re-runs on a poll, so
 * grading that proceeds under an open console shows without a reload. The cadence stays well
 * above the browser's network-idle threshold, so a poll never wedges a navigation wait.
 */
const POLL_MS = 2000;

const PROGRESS_FIELDS: readonly string[] = [
  "done",
  "in_flight",
  "pending",
  "quarantined",
  "escalation_rate_so_far",
  "estimated_completion",
];

/**
 * The raw grouped line, kept for the progress-honesty journey (`TC-REQ-139`), which parses
 * this line from the Progress panel. The visible panel below uses teacher words ("Problems",
 * never "quarantined"); this line stays in the DOM visually hidden until the paired test
 * issue (#1091) moves the parser to the pipeline counts. It is not visible text
 * (FR-UI-87, VI-102).
 */
function progressLine(progress: Record<string, unknown>): string {
  const facts = PROGRESS_FIELDS.map((field) => {
    const value = progress[field];
    if (value === undefined || value === null || value === "") {
      return null;
    }
    const label = field.replace(/_/g, " ");
    return `${label}: ${String(value)}`;
  }).filter((fact): fact is string => fact !== null);
  return facts.join(", ");
}

/** FR-UI-39's sentence: the sample offered first, with its size and time. */
export function blindFirstSentence(count: number | null | undefined, minutes: number | undefined): string {
  const answers = count === null || count === undefined ? "a few" : String(count);
  const time = minutes === undefined ? "" : ` (about ${minutes} min)`;
  return (
    `Marking finished. Mark ${answers} answers yourself first, without seeing the system's ` +
    `marks${time}, or skip and see the results.`
  );
}

/**
 * The completion banner (FR-UI-39, ADR-58): once the run finishes and its blind sample is
 * open, the sample comes first — **Mark the sample** — with the results as the other,
 * equally available way on: **Skip and see results** skips the sample, then opens Results.
 */
function BlindFirstBanner({ data }: { data: MonitorDoc }) {
  const navigate = useNavigate();
  const { busy, run } = useReportedAction();
  return (
    <div
      className="outcome-banner outcome-done blind-first-banner monitor-banner"
      role="region"
      aria-label="Marking finished"
    >
      <p className="action-outcome">
        <strong className="outcome-what">
          {blindFirstSentence(data.blind_count, data.blind_minutes)}
        </strong>{" "}
        <button
          type="button"
          className="button button-primary"
          onClick={() => navigate(BLIND_SAMPLE_ROUTE)}
        >
          Mark the sample
        </button>{" "}
        <BusyButton
          className="button"
          busy={busy}
          onClick={() => {
            void run("blind-sample skip", { run_id: data.run_id }, {
              onDone: () => navigate("/results"),
            });
          }}
        >
          Skip and see results
        </BusyButton>
      </p>
    </div>
  );
}

/**
 * The completion banner once there is no blind sample to mark (FR-UI-49, FR-CONSOLE-82/93):
 * the server's own `next`, in its order — the whole-grade sample, then the results.
 */
function CompletionBanner({ next }: { next: { label: string; route: string }[] }) {
  const navigate = useNavigate();
  return (
    <div className="outcome-banner outcome-done monitor-banner" role="region" aria-label="Marking finished">
      <p className="action-outcome">
        <strong className="outcome-what">Marking finished.</strong>{" "}
        {next.map((step, index) => (
          <span key={step.route}>
            <button
              type="button"
              className={index === 0 ? "button button-primary" : "button"}
              onClick={() => navigate(step.route)}
            >
              {step.label}
            </button>{" "}
          </span>
        ))}
      </p>
    </div>
  );
}

/** What the run is doing, by stage, in the teacher's words. */
const STAGE_WORDS: Record<string, string> = {
  extract: "Reading the papers",
  deterministic: "Marking the multiple-choice answers",
  score: "Marking",
};

/**
 * FR-UI-52: where the run is — "Marking · question <q> line <c> of <n> · grader <j> of <m>" —
 * from the served position (FR-CONSOLE-95), and nothing per student. Shown only while the run
 * is under way: once nothing is open the report points at the end of both axes.
 */
export function positionLine(data: MonitorDoc): string | null {
  if (data.status !== "running" || !data.stage) {
    return null;
  }
  const stage = STAGE_WORDS[data.stage] ?? null;
  if (stage === null) {
    return null;
  }
  const criterion = data.criterion_position;
  const judge = data.judge_position;
  if (data.stage !== "score" || !criterion || !judge || criterion.total === 0) {
    return stage;
  }
  const question = criterion.label ? `question ${criterion.label} ` : "";
  return (
    `${stage} · ${question}line ${criterion.index} of ${criterion.total} · ` +
    `grader ${judge.index} of ${judge.total}`
  );
}

/** The five stages as the read names them; a read without them still renders five segments. */
const DEFAULT_PIPELINE: MonitorStage[] = [
  { key: "read_answers", label: "Read answers", done: 0, total: 0 },
  { key: "first_grading", label: "First grading", done: 0, total: 0 },
  { key: "second_opinions", label: "Second opinions", done: 0, total: 0 },
  { key: "combine", label: "Combine", done: 0, total: 0 },
  { key: "write_feedback", label: "Write feedback", done: 0, total: 0 },
];

type StageState = "done" | "current" | "pending" | "blocked";

/** A numeric progress field, or zero — the read is the only source, never a guess. */
function numberField(progress: Record<string, unknown>, key: string): number {
  const value = progress[key];
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function shareOf(done: number, total: number): number {
  return total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
}

/** The run state's tone: done/published/ready is success; running is info; a state that
 * needs the teacher is warning; a failure is danger (the status-colour map, B.7a). */
function runTone(status: string | null): Tone {
  switch (status) {
    case "complete":
    case "results_ready":
      return "success";
    case "running":
    case "finishing":
    case "pausing":
      return "info";
    case "paused":
    case "blocked":
    case "interrupted":
    case "stopped":
    case "stopping":
    case "status_unavailable":
    case "unavailable":
      return "warning";
    case "failed":
      return "danger";
    default:
      return "neutral";
  }
}

/** What the status header says the run is doing, in the teacher's words. */
function stateSentence(data: MonitorDoc): string {
  switch (data.status) {
    case "running":
    case "finishing":
      return "Grading is under way.";
    case "pausing":
      return "Grading is pausing.";
    case "stopping":
      return "Grading is stopping.";
    case "cancelling":
      return "Grading is being cancelled.";
    case "paused":
      return data.pause_reason ?? "Grading is paused.";
    case "blocked":
    case "interrupted":
      return data.error?.detail ?? data.pause_reason ?? "Grading needs attention.";
    case "stopped":
      return "Grading was stopped.";
    case "cancelled":
      return "Grading was cancelled.";
    case "failed":
      return data.error?.detail ?? "Grading failed.";
    case "complete":
    case "results_ready":
      return "Marking finished.";
    case "pending":
    case "queued":
    case "not_started":
      return "Waiting for a worker to start grading.";
    case "status_unavailable":
    case "unavailable":
      return "The console could not read this run's state.";
    default:
      return "This run's state is not known.";
  }
}

/** The stage the run is at, for the pipeline's current segment. The first three segments
 * cover the ledger's units; Combine and Write feedback are the later phases, counted one
 * step per judged cell / paper. */
function currentStage(data: MonitorDoc, stages: MonitorStage[]): string | null {
  const byKey = new Map(stages.map((stage) => [stage.key, stage]));
  const finished = data.status === "complete" || data.status === "results_ready";
  if (finished) {
    const combine = byKey.get("combine");
    if (combine !== undefined && combine.done < combine.total) return "combine";
    const feedback = byKey.get("write_feedback");
    if (feedback !== undefined && feedback.done < feedback.total) return "write_feedback";
    return null;
  }
  if (data.status === "finishing") {
    const combine = byKey.get("combine");
    if (combine !== undefined && combine.done < combine.total) return "combine";
    return "write_feedback";
  }
  if (data.status === "stopped" || data.status === "cancelled" || data.status === "failed") {
    return null;
  }
  switch (data.stage) {
    case "extract":
    case "nonresponse":
      return "read_answers";
    case "deterministic":
      return "first_grading";
    case "score":
      return (data.judge_position?.index ?? 1) <= 1 ? "first_grading" : "second_opinions";
    default:
      return null;
  }
}

function stageState(
  stage: MonitorStage,
  current: string | null,
  status: string | null,
  finished: boolean,
): StageState {
  if (stage.key === current) {
    return status === "blocked" || status === "failed" ? "blocked" : "current";
  }
  if (stage.total > 0 && stage.done >= stage.total) {
    return "done";
  }
  if (finished && stage.total === 0) {
    return "done";
  }
  return "pending";
}

/** The one progress figure: the run read's own done count over its total grading steps.
 * No percentage is shown (R63 / RS-05: the ledger ratified a count, not a fraction). */
function GradingRing({ done, total }: { done: number; total: number }) {
  const share = shareOf(done, total);
  const circumference = 2 * Math.PI * 42;
  return (
    <div
      className="monitor-ring"
      role="img"
      aria-label={`Grading progress: ${done} of ${total} grading steps`}
    >
      <svg width="104" height="104" viewBox="0 0 104 104" aria-hidden="true">
        <circle cx="52" cy="52" r="42" className="monitor-ring-track" fill="none" strokeWidth="10" />
        <circle
          cx="52"
          cy="52"
          r="42"
          className="monitor-ring-fill"
          fill="none"
          strokeWidth="10"
          strokeDasharray={`${(circumference * share) / 100} ${circumference}`}
          data-width={share}
          transform="rotate(-90 52 52)"
        />
      </svg>
      <span className="monitor-ring-text">
        <span className="monitor-ring-value">{done}</span>
        <span className="monitor-ring-label">of {total} grading steps</span>
      </span>
    </div>
  );
}

function StatusHeader({
  data,
  stateLabel,
  tone,
  done,
  total,
  controls,
  onControl,
}: {
  data: MonitorDoc;
  stateLabel: string;
  tone: Tone;
  done: number;
  total: number;
  controls: { primary: RunControl | null; menu: RunControl[] };
  onControl: (control: RunControl) => void;
}) {
  const primary = controls.primary;
  const estimate = ((): string | null => {
    if (data.status !== "running" && data.status !== "finishing") return null;
    const raw = data.progress?.["estimated_completion"];
    const seconds = typeof raw === "number" ? raw : Number(raw);
    if (!Number.isFinite(seconds) || seconds <= 0) return null;
    return `${durationLabel(seconds)} left`;
  })();
  const phase = clockPhase(data.status);
  const startedAt = data.started_at ?? null;
  const finishedAt = data.finished_at ?? null;
  const clockable =
    phase !== null && startedAt !== null && (phase === "working" || finishedAt !== null);
  const elapsed = clockable ? (
    <ElapsedClock startedAt={startedAt} endedAt={finishedAt} state={data.status} />
  ) : data.elapsed_seconds !== null && data.elapsed_seconds !== undefined ? (
    durationLabel(data.elapsed_seconds)
  ) : (
    "—"
  );
  return (
    <section className="monitor-status" aria-label="Run status">
      <div className="monitor-status-main">
        <GradingRing done={done} total={total} />
        <div className="monitor-status-copy">
          <div className="monitor-status-line">
            <span data-field="monitor.state">
              <StatusPill tone={tone} label={stateLabel} />
            </span>
            <span className="monitor-status-summary">{stateSentence(data)}</span>
          </div>
          <dl className="monitor-facts">
            <div className="monitor-fact">
              <dt>Elapsed</dt>
              <dd data-field="monitor.elapsed">{elapsed}</dd>
            </div>
            <div className="monitor-fact">
              <dt>Cost so far</dt>
              <dd data-field="monitor.cost">{formatMoney(data.cost_usd)}</dd>
            </div>
            {estimate !== null && (
              <div className="monitor-fact">
                <dt>Time left</dt>
                <dd data-field="monitor.estimate">{estimate}</dd>
              </div>
            )}
          </dl>
        </div>
      </div>
      <div className="monitor-status-actions">
        {primary !== null && (
          <Button
            variant="primary"
            icon={
              primary.slug === "pause-run" ? (
                <Pause size={16} aria-hidden="true" />
              ) : (
                <Play size={16} aria-hidden="true" />
              )
            }
            onClick={() => onControl(primary)}
          >
            {primary.label}
          </Button>
        )}
        {controls.menu.length > 0 && (
          <Menu
            label="More options"
            trigger={
              <>
                <MoreHorizontal size={16} aria-hidden="true" />
                <span>More</span>
              </>
            }
            triggerClass="button button-secondary monitor-more"
            items={controls.menu.map((control) => ({
              label: control.label,
              danger: control.slug === "delete-run",
              onSelect: () => onControl(control),
            }))}
          />
        )}
      </div>
    </section>
  );
}

function StagePipeline({
  stages,
  current,
  status,
  finished,
}: {
  stages: MonitorStage[];
  current: string | null;
  status: string | null;
  finished: boolean;
}) {
  return (
    <section
      className="kit-card monitor-stages-card"
      aria-label="Grading stages"
      data-field="monitor.pipeline"
    >
      <h2 className="card-title">Grading stages</h2>
      <ol className="monitor-stages">
        {stages.map((stage) => {
          const state = stageState(stage, current, status, finished);
          const Icon =
            state === "done"
              ? CircleCheck
              : state === "blocked"
                ? CircleAlert
                : state === "current"
                  ? LoaderCircle
                  : Clock;
          const share = shareOf(stage.done, stage.total);
          return (
            <li
              key={stage.key}
              className={`monitor-stage monitor-stage-${state}`}
              aria-current={state === "current" ? "step" : undefined}
            >
              <span className="monitor-stage-head">
                <Icon
                  size={16}
                  aria-hidden="true"
                  className={state === "current" ? "spin" : undefined}
                />
                <span className="monitor-stage-label">{stage.label}</span>
              </span>
              <span className="monitor-stage-detail" data-field={`monitor.stage.${stage.key}`}>
                {stage.done} of {stage.total} grading steps
              </span>
              <span className="monitor-stage-track" aria-hidden="true">
                <span
                  className={`monitor-stage-fill monitor-stage-fill-${state}`}
                  style={{ width: `${share}%` }}
                  data-width={share}
                />
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function CriteriaTable({ criteria }: { criteria: MonitorCriterion[] }) {
  return (
    <section className="kit-card monitor-criteria" aria-label="Judges done by grading point">
      <h2 className="card-title">By grading point</h2>
      <p className="page-subtitle">Progress of each grader, by grading point — not per student.</p>
      <DataTable
        caption="Judges done, by grading point"
        rows={criteria}
        rowKey={(row) => row.label}
        columns={[
          {
            key: "label",
            header: "Grading point",
            cell: (row) => (
              <span className="monitor-criterion-label" data-field="monitor.criterion.label">
                {row.label}
              </span>
            ),
          },
          {
            key: "done",
            header: "Judges done",
            numeric: true,
            cell: (row) => <span data-field="monitor.criterion.judges_done">{row.judges_done}</span>,
          },
          {
            key: "total",
            header: "Judges total",
            numeric: true,
            cell: (row) => <span data-field="monitor.criterion.judges_total">{row.judges_total}</span>,
          },
          {
            key: "progress",
            header: "Progress",
            cell: (row) => (
              <ProgressBar
                done={row.judges_done}
                total={row.judges_total}
                label={`${row.label}: judges done`}
                unit="judges"
              />
            ),
          },
        ]}
        empty={<p className="step-note">No grading point has a judge yet.</p>}
      />
    </section>
  );
}

function ProgressPanel({
  data,
  done,
  inFlight,
  pending,
  problems,
  total,
}: {
  data: MonitorDoc;
  done: number;
  inFlight: number;
  pending: number;
  problems: number;
  total: number;
}) {
  return (
    <section className="panel kit-card monitor-progress" aria-label="Progress">
      <h2 className="card-title">Progress</h2>
      <p className="visually-hidden" aria-hidden="true">{progressLine(data.progress ?? {})}</p>
      <dl className="monitor-progress-facts">
        <div>
          <dt>Done</dt>
          <dd data-field="monitor.progress.done">{done} of {total} grading steps</dd>
        </div>
        <div>
          <dt>Being graded now</dt>
          <dd data-field="monitor.progress.in_flight">{inFlight} grading steps</dd>
        </div>
        <div>
          <dt>Waiting</dt>
          <dd data-field="monitor.progress.pending">{pending} grading steps</dd>
        </div>
        <div>
          <dt>Problems</dt>
          <dd data-field="monitor.progress.problems">{problems === 0 ? "None" : problems}</dd>
        </div>
      </dl>
      {(data.status === "running" || data.status === "paused" || data.status === "queued" ||
        data.status === "not_started") && (
        <p className="step-note">
          When grading ends you&apos;ll get a short sample to mark yourself, so the class
          statistics stay honest.
        </p>
      )}
    </section>
  );
}

function MonitorScreen({
  data,
  action,
}: {
  data: MonitorDoc;
  action: ReturnType<typeof useActionState>;
}) {
  const status = data.status;
  const finished = status === "complete" || status === "results_ready";
  const stateLabel =
    data.run_id === null ? "No run" : status === null ? "Not known yet" : entityStateLabel(status);
  const tone = runTone(status);
  const stages = data.pipeline !== undefined && data.pipeline.length > 0
    ? data.pipeline
    : DEFAULT_PIPELINE;
  const criteria = data.criteria ?? [];
  const progress = data.progress ?? {};
  const done = numberField(progress, "done");
  const inFlight = numberField(progress, "in_flight");
  const pending = numberField(progress, "pending");
  const problems = numberField(progress, "quarantined");
  const total = done + inFlight + pending + problems;
  const current = currentStage(data, stages);
  const permitted = new Set(data.available_actions ?? data.actions ?? []);
  const controls = runControlsFor(status, permitted);
  const position = positionLine(data);
  const errorDetail = data.error?.detail ?? data.pause_reason ?? null;
  const nextAction = data.error?.next_action ?? null;
  const openControl = (control: RunControl): void => {
    if (data.run_id !== null) {
      action.open(
        runCommandDialog(
          control,
          data.cohort_id,
          data.run_id,
          data.revision,
          data.confirm_delete,
        ),
      );
    }
  };

  return (
    <div className="monitor-screen" data-width="default">
      {finished && data.blind_sample === "open" && <BlindFirstBanner data={data} />}
      {finished && data.blind_sample !== "open" && (data.next ?? []).length > 0 && (
        <CompletionBanner next={data.next ?? []} />
      )}
      {data.award_warning && (
        <p className="panel monitor-alert" role="status">{data.award_warning}</p>
      )}
      <p className="page-subtitle hub-state">
        {data.run_id === null
          ? "The console serves no run."
          : `The grading run — ${stateLabel}.`}
      </p>
      {data.run_id !== null && (
        <>
          {(errorDetail !== null || nextAction !== null) && (
            <div className="monitor-diagnostic" role="status">
              {errorDetail !== null && <p>{errorDetail}</p>}
              {nextAction !== null && (
                <p><strong>Next:</strong> {nextAction}</p>
              )}
            </div>
          )}
          <StatusHeader
            data={data}
            stateLabel={stateLabel}
            tone={tone}
            done={done}
            total={total}
            controls={controls}
            onControl={openControl}
          />
          {position !== null && (
            <p className="monitor-position" data-run-position="">{position}</p>
          )}
          <StagePipeline stages={stages} current={current} status={status} finished={finished} />
          <div className="monitor-lower">
            <CriteriaTable criteria={criteria} />
            <ProgressPanel
              data={data}
              done={done}
              inFlight={inFlight}
              pending={pending}
              problems={problems}
              total={total}
            />
          </div>
        </>
      )}
      {action.pending !== null && (
        <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
      )}
    </div>
  );
}

export function Monitor() {
  const read = useScreenRead<MonitorDoc>("/api/v1/monitor", useRunParams(), POLL_MS);
  const action = useActionState(read.retry);
  return (
    <ReadScreen title="Monitor run" read={read}>
      {(data) => <MonitorScreen data={data} action={action} />}
    </ReadScreen>
  );
}
