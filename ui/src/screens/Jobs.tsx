import { useEffect, useState } from "react";
import { CircleCheck, CircleDot, CircleHelp, CirclePause, CircleX } from "lucide-react";
import { fetchJob, type JobDetailDoc, type JobRecord, type JobsDoc } from "../api";
import { ConfirmDialog, useActionState, type PendingAction } from "../components/Confirm";
import { ReadScreen } from "../components/ReadScreen";
import { RUN_CONTROLS, runCommandDialog } from "../components/RunCommands";
import { ShortTimestamp } from "../components/ShortTimestamp";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { durationLabel, jobCostLabel, jobKindLabel, jobStateLabel, jobTone } from "../wizard/vocabulary";
import "../styles/screens/jobs.css";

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

function progressLabel(job: JobRecord): string {
  const { done, total, current } = job.progress;
  return done !== null && total !== null ? `${done} of ${total}` : current ?? "—";
}

/** Extra statistics are fetched on demand. The inline reason comes from the polled row. */
function JobDetail({ jobId, reason }: { jobId: string; reason: string | null }) {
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

  if (failed) {
    return (
      <p role="alert" className="job-detail-line">
        The console could not read this job’s statistics.{" "}
        <button type="button" className="button" onClick={() => setAttempt(attempt + 1)}>
          Try again
        </button>
      </p>
    );
  }
  if (detail === null) return <p className="job-detail-line">Reading.</p>;
  return (
    <div className="job-detail">
      {reason && <p className="job-detail-line">What went wrong: {reason}</p>}
      <p className="job-detail-line">Time taken: {durationLabel(detail.statistics.duration_seconds)}.</p>
      {detail.statistics.items_graded !== null && (
        <p className="job-detail-line">{detail.statistics.items_graded === 0 && detail.state !== "succeeded"
          ? "Grades have not been prepared yet."
          : `Papers with a grade: ${detail.statistics.items_graded}.`}</p>
      )}
    </div>
  );
}

function JobRow({ job, now, confirm }: { job: JobRecord; now: number; confirm: (action: PendingAction) => void }) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const run = job.kind === "run";
  const permitted = new Set(job.available_actions ?? []);
  const controls = run ? RUN_CONTROLS.filter((control) => permitted.has(control.slug)) : [];
  const attention = ["failed", "blocked", "paused", "interrupted", "stopped", "unavailable"].includes(job.state);
  const reason = attention ? job.error.detail ?? "No specific reason was recorded for this job." : null;
  const next = attention ? job.error.next_action ?? "Ask an operator to check this job." : null;
  const readingPaused = job.kind === "paper_intake" && job.state === "paused" && Boolean(job.cohort_id);
  return (
    <>
      <tr className="job-row">
        <th scope="row">{jobKindLabel(job.kind)}</th>
        <td>
          <JobStateBadge state={job.state} />
          {job.award_warning && <p className="job-diagnostic"><strong>Double-check:</strong> {job.award_warning}</p>}
          {reason && <p className="job-diagnostic">{reason}</p>}
          {next && <p className="job-diagnostic"><strong>Next:</strong> {next}</p>}
        </td>
        <td><ShortTimestamp value={job.started_at} className="job-started"
          missing={job.state === "queued" ? "Not started" : "Not recorded"} /></td>
        <td>{progressLabel(job)}</td>
        <td>{elapsedLabel(job, now)}</td>
        <td>{jobCostLabel(job.cost_usd)}</td>
        <td><div className="job-row-actions">
          {controls.map((control) => (
            <button key={control.slug} type="button"
              className={control.slug === "delete-run" ? "button button-danger" : "button"}
              onClick={() => confirm(runCommandDialog(control, job.cohort_id, job.job_id,
                job.revision, job.confirm_delete))}>
              {control.slug === "pause-run" || control.slug === "resume-run" ? control.confirm : control.label}
            </button>
          ))}
          {readingPaused && (
            <button type="button" className="button" onClick={() => confirm({
              title: "Resume reading the papers?",
              description: "Reading continues from the next unread file and can spend up to another reading allowance. Papers already read are kept.",
              confirm: "Resume reading",
              action: "resume reading",
              body: { cohort_id: job.cohort_id, job_id: job.job_id },
            })}>Resume reading</button>
          )}
          {job.award_warning && run && job.cohort_id && (
            <button type="button" className="button" onClick={() => navigate("/results", {
              class: job.cohort_id, run: job.job_id,
            })}>Review results</button>
          )}
          {run && job.state === "succeeded" && job.cohort_id && (
            <button type="button" className="button" onClick={() => navigate("/run", {
              class: job.cohort_id,
            })}>Grade again</button>
          )}
          {attention && run && job.cohort_id && (
            <button type="button" className="button" onClick={() => navigate("/issues", {
              class: job.cohort_id, run: job.job_id,
            })}>Grading issues</button>
          )}
          {attention && run && job.cohort_id && (
            <button type="button" className="button" onClick={() => navigate("/logs", {
              class: job.cohort_id, run: job.job_id,
            })}>Open run log</button>
          )}
          {attention && job.kind === "paper_intake" && job.cohort_id && !readingPaused && (
            <button type="button" className="button" onClick={() => navigate("/papers", {
              class: job.cohort_id, run: null,
            })}>Open papers</button>
          )}
          <button type="button" className="button" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Hide details" : job.state === "failed" ? "What went wrong" : "Details"}
          </button>
        </div></td>
      </tr>
      {open && <tr className="job-detail-row"><td colSpan={7}><JobDetail jobId={job.job_id} reason={reason} /></td></tr>}
    </>
  );
}

export function Jobs() {
  const read = useScreenRead<JobsDoc>("/api/v1/jobs", undefined, 3000);
  const action = useActionState(read.retry);
  const now = Date.now();
  return (
    <ReadScreen title="Jobs" read={read}>
      {(data) => (
        <>
          {data.jobs.length === 0 ? <p>No jobs have run yet.</p> : (
            <div className="jobs-table-wrap" role="region" aria-label="Jobs table" tabIndex={0}>
            <table className="results jobs-table">
              <caption className="visually-hidden">The console’s jobs. Start times are shown in local time.</caption>
              <thead>
                <tr>
                  <th scope="col">What</th>
                  <th scope="col">State</th>
                  <th scope="col">Started (local time)</th>
                  <th scope="col">Progress</th>
                  <th scope="col">Elapsed</th>
                  <th scope="col">Cost, US dollars</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.jobs.map((job) => <JobRow key={job.job_id} job={job} now={now} confirm={action.open} />)}
              </tbody>
            </table>
            </div>
          )}
          {action.pending !== null && (
            <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
          )}
        </>
      )}
    </ReadScreen>
  );
}
