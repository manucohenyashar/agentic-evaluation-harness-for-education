import { useEffect, useState } from "react";
import { CircleCheck, CircleDot, CircleHelp, CirclePause, CircleX } from "lucide-react";
import { fetchJob, type JobDetailDoc, type JobRecord, type JobsDoc } from "../api";
import { ConfirmDialog, useActionState, type PendingAction } from "../components/Confirm";
import { ReadScreen } from "../components/ReadScreen";
import { runCommandDialog, runControlsFor } from "../components/RunCommands";import { ShortTimestamp } from "../components/ShortTimestamp";
import {
  DataTable,
  Menu,
  ProgressBar,
  type Column,
  type MenuItem,
} from "../components/ui";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { durationLabel, jobCostLabel, jobKindLabel, jobStateLabel, jobTone } from "../wizard/vocabulary";
import "../styles/screens/jobs.css";

/**
 * The jobs page (FR-UI-19, FR-UI-88): every job the console knows of as rows of one data
 * table — kind, state, start, a progress bar in grading steps, elapsed, cost, and a row ⋯
 * menu. Progress is counted in the same unit on Monitor, Jobs and Logs ("grading steps",
 * VI-224). The table has horizontal rules only and every cell is one line (VI-232): a
 * long diagnostic and the job's statistics live behind the row's Details item, not in the
 * row. The contextual primary (Pause or Resume) stays visible; the rest of the run controls
 * and the navigation actions sit in the ⋯ menu (VI-230).
 */

const ATTENTION_STATES = ["failed", "blocked", "paused", "interrupted", "stopped", "unavailable"];

function needsAttention(job: JobRecord): boolean {
  return ATTENTION_STATES.includes(job.state);
}

function JobStateBadge({ state }: { state: string }) {
  const tone = jobTone(state);
  const Glyph = tone === "success" ? CircleCheck : tone === "info" ? CircleDot
    : tone === "danger" ? CircleX : tone === "warning" ? CirclePause : CircleHelp;
  return (
    <span className={`badge badge-${tone}`}>
      <Glyph size={14} aria-hidden="true" />
      <span>{jobStateLabel(state)}</span>
    </span>
  );
}

function elapsedLabel(job: JobRecord, now: number): string {
  const started = job.started_at === null ? NaN : Date.parse(job.started_at);
  if (Number.isNaN(started)) return "—";
  const finished = job.finished_at === null ? NaN : Date.parse(job.finished_at);
  return durationLabel(((Number.isNaN(finished) ? now : finished) - started) / 1000);
}

/** The unit a job's progress is counted in. Only a grading run's count is "grading
 * steps" (VI-224, shared with Monitor and Logs); reading papers counts files, and any
 * other job counts its own steps, so a non-grading job never borrows the grading unit. */
function progressUnit(job: JobRecord): string {
  if (job.kind === "run") {
    return "grading steps";
  }
  if (job.kind === "paper_intake") {
    return "files";
  }
  return "steps";
}

/** The progress cell: a bar over the read's own done/total, or the current step word when
 * the job reports no count yet. */
function JobProgress({ job }: { job: JobRecord }) {
  const { done, total, current } = job.progress;
  if (done !== null && total !== null) {
    const unit = progressUnit(job);
    return (
      <ProgressBar
        done={done}
        total={total}
        label={`${jobKindLabel(job.kind)}: ${unit}`}
        unit={unit}
        zeroIsKnown
      />
    );
  }
  return <span className="job-progress-current">{current ?? "—"}</span>;
}

/** Extra statistics are fetched on demand. The reason, next step and award warning that
 * used to sit in the row now live here, so no row cell wraps (TC-UI-84). */
function JobDetail({ jobId, reason, next, awardWarning }:
                   { jobId: string; reason: string | null; next: string | null; awardWarning: string | null }) {
  const [detail, setDetail] = useState<JobDetailDoc | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setDetail(null);
    setFailed(false);
    fetchJob(jobId, controller.signal).then(
      (answer) => { if (!controller.signal.aborted) setDetail(answer); },
      () => { if (!controller.signal.aborted) setFailed(true); },
    );
    return () => controller.abort();
  }, [jobId, attempt]);

  return (
    <div className="job-detail">
      {awardWarning && (
        <p className="job-detail-line"><strong>Double-check:</strong> {awardWarning}</p>
      )}
      {reason && <p className="job-detail-line">What went wrong: {reason}</p>}
      {next && <p className="job-detail-line"><strong>Next:</strong> {next}</p>}
      {failed ? (
        <p role="alert" className="job-detail-line">
          The console could not read this job’s statistics.{" "}
          <button type="button" className="button" onClick={() => setAttempt(attempt + 1)}>
            Try again
          </button>
        </p>
      ) : detail === null ? (
        <p className="job-detail-line">Reading.</p>
      ) : (
        <>
          <p className="job-detail-line">Time taken: {durationLabel(detail.statistics.duration_seconds)}.</p>
          {detail.statistics.items_graded !== null && (
            <p className="job-detail-line">{detail.statistics.items_graded === 0 && detail.state !== "succeeded"
              ? "Grades have not been prepared yet."
              : `Papers with a grade: ${detail.statistics.items_graded}.`}</p>
          )}
        </>
      )}
    </div>
  );
}

/** The row's controls: the one contextual primary stays visible; everything else — the
 * details disclosure, the navigation actions and the remaining run commands — is a menu
 * item, each still a `button.button` for the action census (B.1-6). */
function JobActions({
  job,
  open,
  onDetails,
  confirm,
}: {
  job: JobRecord;
  open: boolean;
  onDetails: () => void;
  confirm: (action: PendingAction) => void;
}) {
  const navigate = useNavigate();
  const run = job.kind === "run";
  const permitted = new Set(job.available_actions ?? []);
  const attention = needsAttention(job);
  const readingPaused = job.kind === "paper_intake" && job.state === "paused" && Boolean(job.cohort_id);
  const { primary, menu: runMenu } = run
    ? runControlsFor(job.state, permitted)
    : { primary: null, menu: [] };
  const items: MenuItem[] = [{ label: open ? "Hide details" : "Details", onSelect: onDetails }];

  if (run && job.state === "succeeded" && job.cohort_id) {
    items.push({
      label: "Grade again",
      onSelect: () => navigate("/run", { class: job.cohort_id }),
    });
  }
  if (job.award_warning && run && job.cohort_id) {
    items.push({
      label: "Review results",
      onSelect: () => navigate("/results", { class: job.cohort_id, run: job.job_id }),
    });
  }
  if (attention && run && job.cohort_id) {
    items.push({
      label: "Grading issues",
      onSelect: () => navigate("/issues", { class: job.cohort_id, run: job.job_id }),
    });
    items.push({
      label: "Open run log",
      onSelect: () => navigate("/logs?tab=steps", { class: job.cohort_id, run: job.job_id }),
    });
  }
  if (attention && job.kind === "paper_intake" && job.cohort_id && !readingPaused) {
    items.push({
      label: "Open papers",
      onSelect: () => navigate("/papers", { class: job.cohort_id, run: null }),
    });
  }
  if (readingPaused && job.cohort_id) {
    items.push({
      label: "Resume reading",
      onSelect: () => confirm({
        title: "Resume reading the papers?",
        description: "Reading continues from the next unread file and can spend up to another reading allowance. Papers already read are kept.",
        confirm: "Resume reading",
        action: "resume reading",
        body: { cohort_id: job.cohort_id, job_id: job.job_id },
      }),
    });
  }
  for (const control of runMenu) {
    items.push({
      label: control.confirm,
      danger: control.slug === "delete-run",
      onSelect: () => confirm(runCommandDialog(control, job.cohort_id, job.job_id,
        job.revision, job.confirm_delete)),
    });
  }

  return (
    <div className="job-row-actions">
      {primary !== null && (
        <button
          type="button"
          className="button"
          onClick={() => confirm(runCommandDialog(primary, job.cohort_id, job.job_id,
            job.revision, job.confirm_delete))}
        >
          {primary.confirm}
        </button>
      )}
      <Menu label="More options" items={items} />
    </div>
  );
}

export function Jobs() {
  const read = useScreenRead<JobsDoc>("/api/v1/jobs", undefined, 3000);
  const action = useActionState(read.retry);
  const [openJob, setOpenJob] = useState<string | null>(null);
  const now = Date.now();
  // A record table, not a sortable analysis: the action census lists only the row's
  // Details and Grade again controls, so the headers stay plain text (FR-UI-98).
  const columns: Column<JobRecord>[] = [
    {
      key: "what",
      header: "What",
      cell: (job) => <span className="job-kind">{jobKindLabel(job.kind)}</span>,
    },
    {
      key: "state",
      header: "State",
      // A run can finish without grading anything: "Done" alone would hide that.
      cell: (job) => (
        <>
          <JobStateBadge state={job.state} />
          {job.award_warning && (
            <p className="job-warning"><strong>Double-check:</strong> {job.award_warning.split(". ")[0]}.</p>
          )}
        </>
      ),
    },
    {
      key: "progress",
      header: "Progress",
      numeric: true,
      cell: (job) => <JobProgress job={job} />,
    },
    {
      key: "started",
      header: "Started (local time)",
      cell: (job) => (
        <ShortTimestamp
          value={job.started_at}
          className="job-started"
          missing={job.state === "queued" ? "Not started" : "Not recorded"}
        />
      ),
    },
    {
      key: "elapsed",
      header: "Elapsed",
      numeric: true,
      cell: (job) => <span className="job-elapsed">{elapsedLabel(job, now)}</span>,
    },
    {
      key: "cost",
      header: "Cost",
      numeric: true,
      cell: (job) => <span className="job-cost">{jobCostLabel(job.cost_usd)}</span>,
    },
  ];
  return (
    <ReadScreen title="Jobs" subtitle="The console's jobs, newest first." read={read}>
      {(data) => (
        <>
          <div className="jobs-table-wrap" data-field="jobs.rows">
            <DataTable
              tableClass="results jobs-table"
              rowClass="job-row"
              rowHeader="what"
              caption="The console’s jobs. Start times are shown in local time."
              captionClass="visually-hidden"
              columns={columns}
              rows={data.jobs}
              rowKey={(job) => job.job_id}
              empty={<p>No jobs have run yet.</p>}
              actions={(job) => (
                <JobActions
                  job={job}
                  open={openJob === job.job_id}
                  onDetails={() => setOpenJob(openJob === job.job_id ? null : job.job_id)}
                  confirm={action.open}
                />
              )}
              rowDetail={(job) => openJob === job.job_id ? (
                <JobDetail
                  jobId={job.job_id}
                  reason={needsAttention(job)
                    ? job.error.detail ?? "No specific reason was recorded for this job."
                    : null}
                  next={needsAttention(job)
                    ? job.error.next_action ?? "Ask an operator to check this job."
                    : null}
                  awardWarning={job.award_warning ?? null}
                />
              ) : null}
            />
          </div>
          {action.pending !== null && (
            <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
          )}
        </>
      )}
    </ReadScreen>
  );
}
