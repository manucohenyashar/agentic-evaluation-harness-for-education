import { type MonitorState as MonitorDoc } from "../api";
import { BLIND_SAMPLE_ROUTE } from "../components/HeldBack";
import { BusyButton, useReportedAction } from "../components/Outcome";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { ReadScreen } from "../components/ReadScreen";
import { RUN_CONTROLS, runCommandDialog } from "../components/RunCommands";
import { useNavigate } from "../navigate";
import { entityStateLabel } from "../wizard/vocabulary";
import { useScreenRead } from "../useScreenRead";
import { useRunParams } from "../selection";

/**
 * The monitor screen (FR-UI-03e): the run's status and pause reason beside M-ORCH's own
 * progress report. It is a live screen: the read is re-run on a poll, so grading that
 * proceeds under an open console shows without a reload. The cadence stays well above the
 * browser's network-idle threshold, so a poll never wedges a navigation wait.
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
      className="outcome-banner outcome-done blind-first-banner"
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
    <div className="outcome-banner outcome-done" role="region" aria-label="Marking finished">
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

const NOT_PERMITTED_NOW = "Not available for this run at this revision";

function RunControls({ data, refresh }: { data: MonitorDoc; refresh: () => void }) {
  const action = useActionState(refresh);
  const enumerated = new Set(data.actions ?? RUN_CONTROLS.map((control) => control.slug));
  const permitted = new Set(data.available_actions ?? []);
  const controls = RUN_CONTROLS.filter((control) => enumerated.has(control.slug)
    && (control.slug !== "resume-run" || permitted.has(control.slug)));
  if (controls.length === 0) {
    return null;
  }
  return (
    <section className="panel run-controls" aria-label="Run controls">
      <h2>Run controls</h2>
      <p className="monitor-revision">Revision {data.revision ?? 0}.</p>
      <p className="run-control-buttons">
        {controls.map((control) => (
          <button
            key={control.slug}
            type="button"
            className={permitted.has(control.slug) ? "button" : "button button-secondary"}
            title={permitted.has(control.slug) ? undefined : NOT_PERMITTED_NOW}
            onClick={() => {
              if (data.run_id !== null) action.open(runCommandDialog(control, data.cohort_id,
                data.run_id, data.revision, data.confirm_delete));
            }}
          >
            {control.label}
          </button>
        ))}
      </p>
      {action.pending !== null && (
        <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
      )}
    </section>
  );
}

export function Monitor() {
  const navigate = useNavigate();
  const read = useScreenRead<MonitorDoc>("/api/v1/monitor", useRunParams(), POLL_MS);
  return (
    <ReadScreen title="Monitor run" read={read}>
      {(data) => (
        <>
          {data.award_warning && <p className="panel" role="status">{data.award_warning}</p>}
          {(data.status === "complete" || data.status === "results_ready") && data.blind_sample === "open" && (
            <BlindFirstBanner data={data} />
          )}
          {(data.status === "complete" || data.status === "results_ready") && data.blind_sample !== "open" &&
            (data.next ?? []).length > 0 && <CompletionBanner next={data.next ?? []} />}
          <p className="hub-state">
            {data.run_id === null
              ? "The console serves no run."
              : `The grading run — ${(data.status ? entityStateLabel(data.status) : "Not known yet")}` +
                "."}
          </p>
          {positionLine(data) !== null && (
            <p className="monitor-position" data-run-position="">
              {positionLine(data)}
            </p>
          )}
          {(data.error?.detail ?? data.pause_reason) && <p>{data.error?.detail ?? data.pause_reason}</p>}
          {data.error?.next_action && <p><strong>Next:</strong> {data.error.next_action}</p>}
          {data.run_id !== null && (data.error?.detail || Number(data.progress?.quarantined ?? 0) > 0) && (
            <button type="button" className="button" onClick={() => navigate("/issues", {
              class: data.cohort_id, run: data.run_id,
            })}>Grading issues</button>
          )}
          {data.run_id !== null && data.status !== "status_unavailable" &&
            <RunControls data={data} refresh={read.retry} />}
          {data.progress !== null && (
            <section className="panel">
              <h2>Progress</h2>
              <p>{progressLine(data.progress)}</p>
            </section>
          )}
        </>
      )}
    </ReadScreen>
  );
}
