/**
 * The home dashboard (FR-UI-76, amends FR-UI-02 and FR-UI-09). Top to bottom:
 *   1. the page header;
 *   2. the next-step hero — the console's NEXT line (`p.wizard-next`) and the one primary
 *      button on the page, named after the next stage's action;
 *   3. the impact callout (`p.wizard-impact`), a warning, only when there is something to say;
 *   4. the FlowGraph — the eight stages as their real dependency graph (FR-UI-77);
 *   5. four stat tiles: Students, Papers read, Graded (provisional), Needs you;
 *   6. recent activity, the run's newest five log events.
 *
 * The old "Go to" card is gone: the destinations live in the sidebar (ADR-72). Every figure
 * comes from a read the console already serves; a read that has not answered shows "—", never
 * a guessed zero.
 */

import "../styles/screens/home.css";
import { ArrowRight, Flag, TriangleAlert } from "lucide-react";
import type { LogsDoc, ParkedDoc, Papers, ResultsScreen, ReviewQueue } from "../api";
import { PageHeader, StatTile, Timeline, formatDate, type TimelineEvent } from "../components/ui";
import { useSelection } from "../selection";
import { useScreenRead } from "../useScreenRead";
import type { StageRow } from "./derivation";
import { STAGE_ROUTES, nextRow } from "./derivation";
import { FlowGraph } from "./FlowGraph";

export interface WizardHomeProps {
  rows: StageRow[];
  next: string;
  impact: string | null;
  /** Builds a stage link with the current selection threaded through the address. */
  stageHref: (stageRoute: string) => string;
  /** True while the context read keeps failing — the named, recoverable message. */
  failed: boolean;
  retry: () => void;
  /** The shell's own reads, shared with the stage derivation (no second fetch). */
  papers: Papers | null;
  parked: ParkedDoc | null;
}

const POLL_MS = 5000;
const DASH = "—";

/** The newest five log events, newest first. */
function recentEvents(logs: LogsDoc | null): TimelineEvent[] {
  if (logs === null) return [];
  const records = [...logs.records].sort((a, b) => (b.at ?? "").localeCompare(a.at ?? ""));
  return records.slice(0, 5).map((record) => ({
    key: record.record_id,
    when: record.at === null ? "" : formatDate(record.at),
    text: record.text,
    tone: /error|fail|refus/i.test(record.kind) ? "danger" : "neutral",
  }));
}

export function WizardHome({ rows, next, impact, stageHref, failed, retry, papers, parked }: WizardHomeProps) {
  const { classId, runId } = useSelection();
  const runParams = runId === null ? undefined : { run_id: runId };
  const results = useScreenRead<ResultsScreen>(runId === null ? null : "/api/v1/results/screen", runParams, POLL_MS).data;
  const queue = useScreenRead<ReviewQueue>(runId === null ? null : "/api/v1/review-queue", runParams, POLL_MS).data;
  const logs = useScreenRead<LogsDoc>(runId === null ? null : "/api/v1/logs", runParams, POLL_MS).data;

  const hero = nextRow(rows);
  const heroAction = hero === null ? "See the results" : (hero.action ?? hero.label);
  const heroRoute =
    hero === null ? "/results" : (hero.actionRoute ?? STAGE_ROUTES[hero.index - 1] ?? "/");

  // The tiles: each figure from its own read, "—" until that read answers.
  const students = papers === null ? null : (papers.summary?.listed ?? papers.students.length);
  const read =
    papers === null
      ? null
      : papers.sheets !== undefined
        ? papers.sheets.filter((sheet) => !sheet.parked).length
        : (papers.summary?.with_paper ?? 0);
  const graded = results === null ? null : results.students.filter((student) => student.total !== null);
  const provisional = graded === null ? null : graded.filter((student) => student.state !== "final").length;
  const parkedHere =
    parked === null ? null : parked.parked.filter((paper) => classId === null || paper.cohort_id === classId).length;
  const toReview = runId === null ? 0 : queue === null ? null : (queue.shown_total ?? queue.flagged_total);
  const needsYou = parkedHere === null || toReview === null ? null : parkedHere + toReview;
  const events = recentEvents(logs);

  return (
    <section className="wizard home">
      <PageHeader title="Your grading day" subtitle="What is done, what is next, and what needs you." />
      {failed && (
        <p role="alert" className="hub-alert">
          The console could not read its state. It will keep trying.{" "}
          <button type="button" className="button" onClick={retry}>
            Try again
          </button>
        </p>
      )}

      <div className="home-hero" data-field="home.next_step">
        <Flag className="home-hero-flag" size={20} aria-hidden="true" />
        <p className="wizard-line wizard-next" data-field="home.next">
          <span className="wizard-line-label">Next:</span> {next}
        </p>
        <a className="button button-primary home-hero-action" href={stageHref(heroRoute)} data-field="home.next_action">
          {heroAction}
          <ArrowRight size={16} aria-hidden="true" />
        </a>
      </div>

      {impact !== null && (
        <p className="wizard-line wizard-impact home-impact" data-field="home.impact">
          <TriangleAlert size={16} aria-hidden="true" />
          {/* One inline wrapper: the flex parent would otherwise put a newline between the
           * label and the sentence in the accessible/visible text. */}
          <span className="wizard-impact-text">
            <span className="wizard-line-label">Impact:</span> {impact}
          </span>
        </p>
      )}

      <FlowGraph rows={rows} current={hero?.index ?? null} stageHref={stageHref} />

      <div className="home-tiles" data-field="home.tiles">
        <StatTile label="Students" value={students ?? DASH} field="home.students" />
        <StatTile label="Papers read" value={read ?? DASH} field="home.papers_read" />
        <StatTile
          label="Graded"
          value={graded === null ? (runId === null ? 0 : DASH) : graded.length}
          sub={provisional === null || provisional === 0 ? undefined : `(${provisional} provisional)`}
          field="home.graded"
        />
        <StatTile
          label="Needs you"
          value={needsYou ?? DASH}
          sub={
            <span className="home-needs">
              <a href={stageHref("/review")} data-field="home.review_count">
                {toReview ?? DASH} to review
              </a>
              {" · "}
              <a href={stageHref("/parked")} data-field="home.parked_count">
                {parkedHere ?? DASH} parked
              </a>
            </span>
          }
          field="home.needs_you"
        />
      </div>

      <section className="home-activity" aria-labelledby="home-activity-title">
        <div className="home-activity-head">
          <h2 id="home-activity-title">Recent activity</h2>
          <a href={stageHref("/logs")}>See all</a>
        </div>
        {events.length === 0 ? (
          <p className="home-activity-empty">Nothing has happened in this run yet.</p>
        ) : (
          <div data-field="home.activity">
            <Timeline events={events} label="Recent activity" />
          </div>
        )}
      </section>
    </section>
  );
}
