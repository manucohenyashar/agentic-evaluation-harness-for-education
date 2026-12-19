/**
 * The console's JSON API, typed for the screens (FR-CONSOLE-45). Every read is a GET under
 * `/api/v1/` and answers a JSON document; every mutation is the enumerated control surface's
 * POST route. The paths mirror `src/aeh/console/api.py` — one table of routes, both sides.
 */

// --- the lifecycle screens' documents (FR-UI-03, #635) -------------------------------------------

export interface SetupStep {
  step_id: string;
  name: string;
  blocking: boolean;
  available: boolean;
  done: boolean;
  note: string;
}

export interface SetupDraft {
  package_id: string;
  version_id: string;
  ready_to_publish: boolean;
  steps: SetupStep[];
}

export interface PackageSetup {
  draft: SetupDraft | null;
  current_version_id: string | null;
}

export interface Student {
  student_ref: string;
  submission_id: string | null;
  full_name: string | null;
}

/** A class's check against the teacher's own list (FR-CONSOLE-69): how many are listed, how
 * many papers are in, and who has none yet — by name. */
export interface ClassSummary {
  listed: number;
  with_paper: number;
  without_paper: string[];
}

export interface ClassRosterEntry {
  cohort_id: string;
  students: Student[];
  summary?: ClassSummary;
  consent_class?: string | null;
  runs?: number;
  papers?: number;
  graded_papers?: number;
  /** A class that never held a paper or a run is deleted outright; any other is kept. */
  deletable?: boolean;
}

export interface ClassRoster {
  cohorts: ClassRosterEntry[];
}

/** The roster editor's fixed copy and choices (FR-CONSOLE-42) — the SPA renders the
 * server's wording, so the consent classes and the paste rule are never restated here. */
export interface RosterEditorDoc {
  student_id_optional: string;
  name_requirement: string;
  consent_classes: { value: string; meaning: string }[];
  consent_default: string | null;
  paste: string;
}

/** The roster file's preview (FR-CONSOLE-63): the rows it holds and every problem row,
 * before anything is written. */
export interface RosterPreviewDoc {
  name: string;
  format_label: string | null;
  rows: { line: number; full_name: string; student_ref: string | null }[];
  problems: { line: number | null; reason: string }[];
  counts: { students: number; problems: number };
  ready: boolean;
}

/** One answer sheet the intake read, as the papers read reports it: the student it was
 * matched to, its paper-check status, and whether it is parked for the operator. */
export interface PaperSheet {
  submission_id: string;
  student_ref: string | null;
  /** The listed name of the student the paper is filed under (FR-CONSOLE-66). */
  full_name?: string | null;
  /** A matched paper, which the teacher may move to another student. */
  matched?: boolean;
  /** A run has graded it: it can be moved, never removed (FR-CONSOLE-67). */
  graded?: boolean;
  status: string;
  parked: boolean;
}

export interface Papers {
  cohort_id: string;
  students: Student[];
  parts: string[];
  /** Whether the class already holds its test paper (the right-test check's reference). */
  test_paper_read?: boolean;
  /** The answer sheets read into the class so far, oldest first. */
  sheets?: PaperSheet[];
  summary?: ClassSummary;
  /** How many of the class's papers a run has graded — the test paper is replaceable at 0. */
  graded_papers?: number;
  /** FR-CONSOLE-97: the class's live reading job, with the reason when it paused at its
   * reading cost limit. `null` when no reading is under way. */
  reading?: ReadingState | null;
  /** FR-CONSOLE-103: the paper-reading registry's epoch, named by a keyed upload. A new epoch
   * means the console restarted and earlier upload receipts are unavailable. */
  registry_epoch?: string;
}

export interface ReadingState {
  job_id: string;
  state: string;
  paused: boolean;
  done: number | null;
  waiting: number;
  spend: number | null;
  reason: string | null;
}

/** FR-CONSOLE-97: what reading the chosen files would cost — `estimate` is null on a computer
 * whose page reader is local (the text then says so) or when the reader declares no price. */
export interface PapersEstimate {
  estimate: string | null;
  currency: string | null;
  pages: number;
  text: string;
}

export async function fetchPapersEstimate(
  cohortId: string,
  pages: number,
  signal?: AbortSignal,
): Promise<PapersEstimate> {
  return fetchRead<PapersEstimate>("/api/v1/papers/estimate", signal, {
    cohort_id: cohortId,
    pages: String(pages),
  });
}

export interface RunStartState {
  run_id: string | null;
  cohort_id: string | null;
  package_version_id: string | null;
  status: string | null;
  /** The settings profile a run started from this console runs under. */
  profile: string | null;
}

/** One segment of the monitor's stage pipeline (FR-UI-87): the run read's own counts. */
export interface MonitorStage {
  key: string;
  label: string;
  done: number;
  total: number;
}

/** One grading point's judge progress: judges whose units are all done, of the judges the
 * ledger holds for it (FR-UI-87, R63 — never per student). */
export interface MonitorCriterion {
  label: string;
  judges_done: number;
  judges_total: number;
}

export interface MonitorState {
  award_warning?: string | null;
  run_id: string | null;
  status: string | null;
  pause_reason: string | null;
  error?: JobRecord["error"];
  progress: Record<string, unknown> | null;
  /** FR-UI-87: the run's own start/end stamps and cost accrual, from the run row. */
  started_at?: string | null;
  finished_at?: string | null;
  cost_usd?: number | null;
  /** FR-UI-87: the frozen elapsed at a pause/stop, or at the run's end. */
  elapsed_seconds?: number | null;
  /** FR-UI-87: the five teacher-facing stages and the per-criterion judges-done table. */
  pipeline?: MonitorStage[];
  criteria?: MonitorCriterion[];
  /** FR-CONSOLE-82 / FR-UI-39, on a completed run: the blind draw's state, and while it is
   * open the number of answers drawn and the minutes reserved for marking them. */
  blind_sample?: string;
  blind_count?: number | null;
  blind_minutes?: number;
  /** FR-CONSOLE-82/93, on a completed run: where to go next, in order. */
  next?: { label: string; route: string }[];
  /** FR-CONSOLE-95: the run's position as M-ORCH reports it (null with no ledger yet). */
  stage?: string | null;
  criterion_position?: { index: number; total: number; label: string | null } | null;
  judge_position?: { index: number; total: number } | null;
  /** FR-CONSOLE-102 / FR-UI-60 (#1007): the truthful revision and enumerated controls. */
  cohort_id?: string;
  revision?: number;
  actions?: string[];
  available_actions?: string[];
  confirm_delete?: string;
}

/** FR-CONSOLE-94: a student's stored boundary risk — the range unreviewed lines could move
 * the total across, and the grade letters at its ends (absent with no boundary table). */
export interface BoundaryFields {
  boundary_at_risk?: number | null;
  score_low?: number | null;
  score_high?: number | null;
  grade_low?: string | null;
  grade_high?: string | null;
}

/** FR-CONSOLE-93: the whole-grade sample, as the drawn students would receive their grades. */
export interface WholeGradeDoc {
  run_id: string;
  population_note: string;
  drawn_count: number;
  short_sample_note: string | null;
  students: WholeGradeStudent[];
}

export interface WholeGradeStudent extends HeldBack {
  submission_id: string;
  student_ref: string | null;
  full_name?: string | null;
  total: number | null;
  total_points?: number | null;
  total_max?: number | null;
  grade?: string | null;
  questions: (StudentQuestion & {
    lines: ({ criterion_id: string; label: string; level: string } & HeldBack)[];
  })[];
  narrative: NarrativeRow[];
}

export interface ReviewItem {
  submission_id: string;
  criterion_id: string;
  kind: string;
  /** The student by name (FR-UI-22) and the grading point by its label. */
  student_ref?: string | null;
  full_name?: string | null;
  label?: string;
}

/** One grader's level for a queued answer, by the grader's teacher name (FR-CONSOLE-91), with
 * that grader's own confidence (`self_confidence`, FR-UI-93). */
export interface PanelChoice {
  grader: string;
  band: string;
  /** The grader's own figure (0–1), or null when the record stored none. */
  confidence?: number | null;
}

/** One answer of the built queue (FR-CONSOLE-91): what the teacher decides it with. */
export interface QueueItem {
  kind: "item";
  submission_id: string;
  criterion_id: string;
  student_ref: string | null;
  full_name: string | null;
  question_label: string;
  /** The rubric line's own name in the package (e.g. "C1a"). */
  criterion_label: string;
  /** "part 1 of 2" when the question has more than one scored part (FR-UI-90's no-codename
   * way to tell two cards for the same student and question apart). */
  criterion_part?: string;
  proposed_band: string;
  panel: PanelChoice[];
  /** The aggregate's confidence in this answer, its band and the signals behind it
   * (FR-CONSOLE-107/110; FR-UI-90's final ConfidenceMeter and "Based on" line). */
  confidence?: number | null;
  confidence_band?: "high" | "medium" | "low" | null;
  confidence_basis?: ConfidenceBasis | null;
  /** FR-REVIEW-03's ranking inputs, in the teacher's words. */
  why_flagged: string[];
  /** The line's feedback sentence (M-SYNTH), or null when none is shown. */
  narrative: string | null;
  quotes: string[];
  est_seconds: number;
  levels: string[];
  /** The score's revision as shown — the stale check's token (CT-REVIEW-15). */
  revision: number;
  rank_score: number;
}

/** A group of answers the queue shows as one decision (FR-CONSOLE-91/92). */
export interface QueueGroup {
  kind: "group";
  /** Opaque: the token `review group action` posts back. */
  group_signature: string;
  size: number;
  criterion_id: string;
  question_label: string;
  criterion_label: string;
  criterion_part?: string;
  proposed_band: string;
  pattern: string;
  /** Three members shown side by side. */
  sample: QueueItem[];
  members: { submission_id: string; criterion_id: string; full_name: string | null; revision: number }[];
  why_flagged: string[];
  est_seconds: number;
  levels: string[];
  rank_score: number;
}

export type QueueEntry = QueueItem | QueueGroup;

export interface ReviewQueue {
  route: string;
  flagged_total: number;
  shown: ReviewItem[];
  budget_minutes: number | null;
  reserved_for_blind_minutes: number;
  residual_provisional: number;
  queries: string[];
  run_id: string;
  /** FR-CONSOLE-91's built queue (absent when M-REVIEW could not be opened). */
  shown_total?: number;
  default_budget_minutes?: number;
  budget_range?: [number, number];
  entries?: QueueEntry[];
}

/** One level a blind seat offers: its name and the rubric's description of it (R40). */
export interface BlindBand {
  name: string;
  descriptor: string | null;
}

/** One blind seat (FR-REVIEW-27, FR-CONSOLE-83): who and which question, the student's
 * answer and the pages it is on, the levels with their descriptions, and the teacher's draft.
 * Nothing the system decided about the answer is carried. */
export interface BlindSeat {
  seat_id: string;
  student_name: string | null;
  question: string;
  criterion_id: string;
  answer_text: string | null;
  page_refs: number[];
  bands: BlindBand[];
  draft_band: string | null;
}

export interface BlindSeats {
  run_id: string;
  /** The draw's state: open while it can be marked; finished, skipped or closed after. */
  state: string;
  seats: BlindSeat[];
  progress: { marked: number; total: number };
}

/** One answer the system marked differently from the teacher's blind mark (FR-CONSOLE-80):
 * the student by name, the question, both levels, and whether the system gave more or less
 * credit (null when the levels' points do not say). */
export interface ValidityDisagreement {
  student: string;
  criterion_id: string;
  question: string;
  teacher_band: string;
  system_band: string;
  direction: "more_credit" | "less_credit" | null;
}

/** One judged grading point's stored agreement figure (FR-CONSOLE-80/84): never pooled
 * across scoring models, always with its n and whether it is too few to rely on. A record's
 * figure is withheld (null) below the minimum. */
export interface ValidityFigure {
  criterion_id: string;
  /** The grading point's teacher label (its question). */
  label: string;
  scoring_model: string;
  matched: number | null;
  n: number;
  kappa: number | null;
  qwk?: number | null;
  min_n_for_headline: number;
  too_few: boolean;
}

/** The test's record before this class (FR-CONSOLE-80's `prior_record`): never in the
 * current-administration position. */
export interface PriorRecord {
  label: string;
  classes: string[];
  population: string;
  backend: string | null;
  blind_labels: number;
  min_n_for_headline: number;
  criteria: ValidityFigure[];
}

/** The validity read (FR-CONSOLE-80): the run's blind-sample state, each judged grading
 * point's figure, the differences by student name, and the earlier record. */
export interface ValidityDoc {
  run_id: string;
  state: "not_offered_yet" | "in_progress" | "skipped" | "recorded" | (string & {});
  min_n_for_headline?: number;
  criteria?: ValidityFigure[];
  prior_record?: PriorRecord | null;
  disagreements: ValidityDisagreement[];
  /** Every blind mark paired with the system's level, matched or not (`direction` null
   * where they agree). A mark the system has no level for is absent. */
  compared?: ValidityDisagreement[];
}

/** FR-CONSOLE-89: a line, question, narrative or student total held back while the run's
 * blind draw is open carries this flag, its graded fields blanked. */
export interface HeldBack {
  hidden_until_blind?: boolean;
}

export interface CriterionBand {
  criterion_id: string;
  criterion_band: string;
}

/** Why a cell is flagged (FR-UI-15), as the read spells it; unknown values render neutral. */
export type FlagKind = "second_opinion" | "low_confidence" | "not_final" | (string & {});

/** One grading point's row in a student's results line — its effective score level (an
 * amended grade shows the amended level), the aggregation's own level beside it, and the
 * routing, state and flag the aggregation wrote. */
export interface ResultCriterion extends HeldBack {
  criterion_id: string;
  /** The question this scoring line belongs to (FR-UI-31's expandable detail groups by it). */
  question_id?: string | null;
  label: string;
  criterion_band: string;
  stored_band: string;
  routing: string;
  state: string;
  state_reason: string;
  /** The aggregate's confidence in this line, when one was recorded (0–1). */
  confidence?: number | null;
  /** FR-CONSOLE-110: the band M-AGG gives that confidence — high, medium or low. */
  confidence_band?: "high" | "medium" | "low" | null;
  flag: FlagKind | null;
}

/** One question's grade for a student (FR-CONSOLE-76): the points on the question's
 * top-level lines, the question's state, and — when it is not final — the reason code
 * the FR-UI-32 sentences name. */
export interface StudentQuestion extends HeldBack {
  question_id: string;
  label: string;
  points_awarded: number | null;
  points_max: number;
  state: string;
  not_final_reason: string | null;
  /** The weakest line's confidence for the question, when one was recorded (0–1). */
  confidence?: number | null;
}

/** One question's class-level stats (FR-CONSOLE-76): the unrounded mean, how many
 * students scored full marks, how many scored none, and how many were graded at all. */
export interface QuestionStat {
  question_id: string;
  label: string;
  points_max: number;
  mean_points: number | null;
  full_marks: number;
  zero_marks: number;
  graded: number;
}

/** One timed stage (FR-CONSOLE-75): the stage's teacher name and its seconds. */
export interface StageTiming {
  stage: string;
  label: string;
  seconds: number;
}

export interface ResultStudent extends HeldBack, BoundaryFields {
  submission_id: string;
  student_ref: string | null;
  /** The student's listed name — what the teacher knows them by (FR-CONSOLE-70). */
  full_name?: string | null;
  total: number | null;
  state: string;
  result_status?: string;
  criteria: ResultCriterion[];
  /** FR-CONSOLE-76: the grade by question, with the total and its grade. */
  questions?: StudentQuestion[];
  total_points?: number | null;
  total_max?: number;
  grade?: string | null;
}

/** One grading point's declared score levels, in the package's own order (FR-UI-15/17). */
export interface CriterionScale {
  criterion_id: string;
  label: string;
  levels: string[];
}

export interface ResultsScreen {
  award_warning?: string | null;
  run_id: string | null;
  cohort_id: string | null;
  /** The test version the run graded against (absent when no run is shown). */
  package_version_id?: string;
  /** The run's multiple-choice grading points, their options and current key — what the
   * key correction offers. */
  answer_keys?: {
    criterion_id: string;
    label: string;
    options: { option_id: string; label: string }[];
    key: string[];
  }[];
  score_levels: string[];
  scales: CriterionScale[];
  students: ResultStudent[];
  /** FR-CONSOLE-76: per question, the class's mean, full and zero marks. */
  question_stats?: QuestionStat[];
  /** FR-UI-33: the answers still not final — the number the Results banner names. */
  not_final_questions?: number;
  /** FR-CONSOLE-75: how long each long step took, in run order. */
  stage_timings?: StageTiming[];
  /** FR-UI-29: the run's clock — its state and start/end stamps. */
  run?: { state: string; started_at: string | null; ended_at: string | null } | null;
  /** FR-UI-33: the date an open review window defers finality to, in teacher words. */
  review_window_ends?: string | null;
  /** FR-UI-91: the marks versions the export can read, from 1 up. */
  export_revisions?: number[];
  /** FR-CONSOLE-94: the students whose unreviewed lines could move their grade. */
  boundary_risk_count?: number;
}

export interface NarrativeRow extends HeldBack {
  level: string;
  question_id: string;
  text: string;
}

/** One grader's verdict for a cell: its teacher label, the score level it chose, and the
 * evidence it cited (`FR-UI-16`'s per-judge outputs and "what the paper shows" quotes).
 * `source` separates Jev's suggestion from an AI judge; `counted` says whether this result
 * was one of the votes the aggregate used; `confidence` is that grader's own figure, which
 * differs from the aggregate's and is `null` on a record that never stored one. */
export interface GraderVerdict {
  grader: string;
  source: "jev" | "ai";
  /** The suggested level, or `null` when the record names no candidate band. */
  score_level: string | null;
  confidence: number | null;
  counted: boolean;
  note: string;
  cited: string[];
}

/** The M-AGG inputs that produced a cell's confidence (FR-CONSOLE-107): the panel's agreement,
 * the graders' own figures, whether evidence was quoted, the handwriting read, any caps that
 * fired and the teacher's override history. The detail views build their "Based on: …" line
 * from these — they never recompute the confidence. */
export interface ConfidenceBasis {
  graders_agreed: number;
  graders_total: number;
  grader_confidence_min: number | null;
  grader_confidence_max: number | null;
  evidence_quoted: boolean;
  reading_confidence: number | null;
  /** Caps in the teacher's words (FR-AGG-08's penalties). */
  caps_fired?: string[];
  override_history?: number;
  /** The agreement before any cap; with the caps it reproduces the stored confidence. */
  confidence_base?: number | null;
}

/** One grader's verdict on an answer, as `GET /api/v1/ai-decisions` serves it (FR-CONSOLE-106):
 * the grader's teacher name, whether it was the decision engine or an AI judge, the level it
 * chose, and its own `self_confidence` (null when the record stored none). */
export interface AiDecisionGrader {
  grader: string;
  source: "jev" | "ai" | (string & {});
  band: string | null;
  confidence: number | null;
}

/** One chip a free-text search was read as (FR-CONSOLE-106, ADR-73): a question, a student,
 * a level, a criterion, a lens, or the plain text the parser could not place. */
export interface AiDecisionChip {
  kind: "question" | "student" | "level" | "criterion" | "lens" | "text" | (string & {});
  value: string;
}

/** One answer-level cell of the AI-decisions read (FR-CONSOLE-106): the unit is the answer
 * (student × rubric part), carrying the final level, every grader's level and confidence, the
 * final confidence with its basis and band, the state, and the teacher's action. */
export interface AiDecisionRow {
  run_id: string;
  /** The test version this answer's run graded — grouping and the rubric read follow it. */
  package_version_id: string;
  submission_id: string;
  criterion_id: string;
  /** The submission grade's state (`final`, `provisional`, …); a cell's own `state` is only its
   * criterion's, so the Change-the-grade control reads this one to choose amend vs review. */
  grade_state?: string | null;
  student_ref: string | null;
  full_name: string | null;
  question_id: string | null;
  /** The question the rubric part grades, as the read names it ("Q3"). */
  question_label: string;
  quotes: string[];
  criterion_band: string;
  graders: AiDecisionGrader[];
  votes: string[];
  confidence: number | null;
  state: string;
  routing: string;
  confidence_band: "high" | "medium" | "low" | null;
  confidence_basis: ConfidenceBasis | null;
  teacher_action: "accepted" | "changed" | null;
  teacher_name: string | null;
  teacher_action_at: string | null;
  confidence_before_review: number | null;
  /** FR-CONSOLE-89: while the blind draw is open, a drawn answer stays in the rows but its
   * grade fields are blanked and the view must not imply a level, vote or confidence. */
  hidden_until_blind?: boolean;
}

/** One cell of the whole-scope overview map (FR-UI-96): a rubric part × student outcome, and
 * whether the current search matches it. The carrying labels travel with the cell so the map
 * needs no second read. */
export interface AiDecisionMapCell {
  run_id: string;
  package_version_id?: string;
  submission_id: string;
  criterion_id: string;
  full_name?: string | null;
  question_label?: string;
  /** `agreed` / `final` / `not_final` / `disagreed` / `low` / `changed` / `accepted` /
   * `hidden` — the read's own word; an unknown value renders neutral. */
  outcome_code: string;
  match: boolean;
}

/** `GET /api/v1/ai-decisions` (FR-CONSOLE-106): answer-level rows for one run, its test or the
 * whole term, the search's interpreted chips, the lens counts, the whole-scope map and the
 * total. `total` counts what the search, criterion and lens match; `scope_total` is every
 * answer in scope. `next_cursor` pages the rows (page size `HARNESS_UI_PAGE_SIZE`). */
export interface AiDecisionsDoc {
  run_id: string | null;
  /** The focused run's test version: the exact rubric the groups and levels read. */
  package_version_id?: string | null;
  scope: string;
  rows: AiDecisionRow[];
  next_cursor: string | null;
  total: number;
  scope_total: number;
  unreadable_runs: number;
  interpretation: AiDecisionChip[];
  lens_counts: Record<string, number>;
  map: AiDecisionMapCell[];
}

/** One grading point of a student's drill-down: the effective level, the aggregate's own
 * reason text, the declared scale the override offers, and the grader trail behind it. */
export interface CriterionDetail extends HeldBack {
  criterion_id: string;
  /** The question this grading point scores (FR-UI-31's per-question grouping). */
  question_id?: string | null;
  label: string;
  criterion_band: string;
  stored_band: string;
  routing: string;
  state: string;
  state_reason: string;
  /** The aggregate's confidence in this line, when one was recorded (0–1). */
  confidence?: number | null;
  /** FR-CONSOLE-110: the band M-AGG gives that confidence — high, medium, low or null. */
  confidence_band?: "high" | "medium" | "low" | null;
  /** FR-CONSOLE-107: how the confidence was reached, for the "Based on: …" line. */
  confidence_basis?: ConfidenceBasis | null;
  /** FR-CONSOLE-108: the teacher's decision, if any, and the AI figure it never overwrites. */
  teacher_action?: "accepted" | "changed" | null;
  teacher_name?: string | null;
  teacher_action_at?: string | null;
  confidence_before_review?: number | null;
  /** The stored points this line's effective level carries (FR-GRADE-26). */
  points?: number | null;
  flag: FlagKind | null;
  /** True while this grading point's next AI round has not answered yet: more judges are
   * already booked, so the teacher is not being asked to settle it (2026-12-09). */
  awaiting_more_judges?: boolean;
  levels: string[];
  graders: GraderVerdict[];
}

/** One amendment the current grade revision records — who, when, why, and the level the
 * grade moved from and to (FR-UI-17's render-back, RS-09). */
export interface AmendmentEntry {
  criterion_id: string;
  from_band: string;
  to_band: string;
  actor: string;
  reason: string;
  at: string;
}

export interface StudentDetail extends HeldBack, BoundaryFields {
  run_id: string;
  submission_id: string;
  student_ref: string | null;
  full_name?: string | null;
  total: number | null;
  state: string | null;
  /** FR-CONSOLE-76 on the detail: the grade by question, with the total and its grade. */
  grade?: string | null;
  questions?: StudentQuestion[];
  total_points?: number | null;
  total_max?: number;
  narrative: NarrativeRow[];
  criteria: CriterionDetail[];
  amendments: AmendmentEntry[];
}

/** One engine partition's stored agreement (FR-CONSOLE-88); no figure below the minimum. */
export interface EngineFigure {
  n: number;
  ordinal_alpha: number | null;
  status: "measured" | "insufficient_data";
}

export interface GateBin {
  low: number;
  high: number;
  n: number;
  exact_agreement: number | null;
  adjacent_agreement: number | null;
  status: "measured" | "insufficient_data";
}

export interface GradersCriterion {
  criterion_id: string;
  label: string;
  per_engine: Record<"decision" | "llm_fallback" | "llm_engine_off", EngineFigure>;
  gate_bins: GateBin[];
  gate_threshold: number | null;
  noninferiority: "true" | "false" | "insufficient_data";
}

/** FR-CALIB-19's consistency report: per question, how many examples' level moved. */
export interface ConsistencyReport {
  label: string;
  sentence: string;
  recorded_at: string;
  trigger: string;
  outcome: "ran" | "refused";
  criteria: Record<string, { moved: number; examples: number }>;
  refusal: string | null;
}

export interface MvvpRecord {
  recorded_at: string;
  trigger: string;
  outcome: "ran" | "refused";
  refusal: string | null;
  /** The six protocol steps, each its own outcome (FR-STATS-05), keyed "1".."6". */
  steps: Record<string, { requirement: string; outcome: unknown }>;
}

/** The compression check promotion ran (R44, FR-STATS-06). */
export interface CompressionCheck {
  n: number;
  panel_narrower: boolean | null;
}

/** System status's graders block (FR-CONSOLE-88). */
export interface Graders {
  package_version_id: string | null;
  recorded_at: string | null;
  min_per_engine: number;
  min_per_bin: number;
  criteria: GradersCriterion[];
  decision_answers: number;
  noninferiority: "true" | "false" | "insufficient_data";
  noninferiority_failing: string[];
  compression: CompressionCheck | null;
  jev_final_on: boolean;
  consistency_report: ConsistencyReport | null;
  mvvp: MvvpRecord | null;
}

export interface SystemStatus {
  run_id: string | null;
  run_status: string | null;
  package_version_id: string | null;
  engine: string;
  cohorts: number;
  packages: number;
  graders?: Graders;
}

export interface HelpDoc {
  manuals: string[];
  ask: string;
}

export type ActionResult = {
  action: string;
  dispatched?: boolean;
  refused?: boolean;
  detail?: string;
  error?: string;
  /** The job id a dispatched background action started (the draft job) — set only when
   * the console dispatched one, so the screen can watch it on the jobs read. */
  job_id?: string;
  /** The next step a refusal or an outcome names (`CT-CONSOLE-33`), when one is set. */
  next_action?: string;
  /** A refusal's first two sentences (FR-UI-25): what happened, and why. */
  what?: string;
  why?: string;
  /** The answer the screen acted on changed since it was read (§3.19's stale refusal). */
  refresh_required?: boolean;
};

/**
 * One read: the document, or the refusal the screen renders as a named, recoverable message
 * (CT-UI-04). The error's text is the API's own refusal where it named one — never a stack.
 */
export async function fetchRead<T>(
  path: string,
  signal?: AbortSignal,
  params?: Record<string, string>,
): Promise<T> {
  const query = params ? `?${new URLSearchParams(params).toString()}` : "";
  const response = await fetch(path + query, { signal });
  if (!response.ok) {
    const refusal = await response.text().catch(() => "");
    let detail = "";
    try {
      detail = String(JSON.parse(refusal).error ?? "");
    } catch {
      detail = "";
    }
    throw new Error(detail || "the console could not read that");
  }
  return (await response.json()) as T;
}

/**
 * One enumerated control: POST to its route with a JSON body. The refusal (a 4xx with the
 * console's own wording) is returned as a result, not thrown — a refused action is an
 * outcome the screen shows, never an unhandled rejection.
 */
export async function performAction(
  action: string,
  body: Record<string, unknown>,
  signal?: AbortSignal,
): Promise<ActionResult> {
  const slug = action.toLowerCase().replace(/\//g, "-").replace(/ /g, "-");
  const response = await fetch(`/api/v1/actions/${slug}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  let payload: ActionResult = { action };
  try {
    payload = (await response.json()) as ActionResult;
  } catch {
    payload = { action, error: "the action did not go through" };
  }
  if (!response.ok && payload.error === undefined) {
    payload.error = payload.detail ?? "the action did not go through";
  }
  return payload;
}

export interface HelpCitation {
  manual_id: string;
  anchor: string;
}

export interface HelpAnswer {
  answer: string;
  citations: HelpCitation[];
}

/**
 * One grounded ask (FR-UI-06): the only `M-HELP` call the SPA makes (TC-REQ-129) — the
 * citations come back inside the answer, so the panel never needs the manuals reads.
 * The manuals pages the citations point at are the console's own server-rendered pages
 * (`/manuals`), same origin, no API call.
 *
 * The ask may carry the asking screen's context (`FR-HELP-06`): the screen's identity and
 * the object refs it is reading — nothing else (`CT-UI-07`), and exactly the shape
 * `aeh/help/context.py` parses server-side. An ask without one is the plain manuals ask.
 */
export interface HelpContext {
  screen: string;
  refs: string[];
}

export async function askHelp(
  question: string,
  context?: HelpContext,
  signal?: AbortSignal,
): Promise<HelpAnswer> {
  const params = new URLSearchParams({ q: question });
  if (context !== undefined) {
    params.set("context", JSON.stringify(context));
  }
  const response = await fetch(`/api/v1/help/ask?${params.toString()}`, { signal });
  if (!response.ok) {
    throw new Error("the assistant could not answer just now");
  }
  return (await response.json()) as HelpAnswer;
}

// --- the wizard shell's reads (the redesign surface, FR-CONSOLE-47..52) ---------------------------
//
// Every state value below travels exactly as a server read spells it (`CT-CONSOLE-38`: the
// enums are additive; a value the SPA does not know renders as a neutral state, never an
// error), so the types keep an open string arm beside the declared values.

/** The stepper's state-badge values (`§3.3.4`'s legend, as the context read declares them). */
export type StageState =
  | "done"
  | "in_progress"
  | "not_started"
  | "needs_attention"
  | "failed"
  | "queued"
  | (string & {});

/** One class ledger (`ADR-48`): a class and a grading cohort are one ledger in two states,
 * so the switcher and the wizard treat them as one list. */
export interface ClassEntry {
  cohort_id: string;
  label: string;
  students: number;
  state: string;
  runs: number;
}

/** One wizard row the server derives for a package's stages — the shell renders the
 * server's state and detail, never a client-side copy of the rule. */
export interface PackageWizardRow {
  stage: string;
  state: StageState;
  detail: string;
}

export interface PackageEntry {
  package_id: string;
  state: string;
  /** The teacher label, "ENG7-READ-01 version 1" (FR-CONSOLE-74). */
  published_version: string | null;
  /** The version id the reads and actions take. */
  published_version_id: string | null;
  version_count: number;
  draft_missing_pieces: number | null;
  wizard: PackageWizardRow[];
}

export interface RunEntry {
  run_id: string;
  cohort_id: string;
  package_id: string;
  package_version_id: string;
  state: string;
  stage: string;
  started_at: string | null;
  completed_at: string | null;
  /** FR-UI-51: what graded the run, in teacher words, from its frozen configuration —
   * the footer every grade view carries (null when the run's row cannot be read). */
  provenance?: RunProvenance | null;
}

export interface RunProvenance {
  /** "1" of "version 1"; empty when the catalog cannot name the version. */
  version_label: string;
  settings: string;
  graders: string;
}

/** The context header's feed (FR-CONSOLE-48): empty collections when nothing is stored. */
export interface ContextDoc {
  classes: ClassEntry[];
  cohorts: ClassEntry[];
  packages: PackageEntry[];
  runs: RunEntry[];
}

export async function fetchContext(signal?: AbortSignal): Promise<ContextDoc> {
  return fetchRead<ContextDoc>("/api/v1/context", signal);
}

/** What editing a package version would touch (FR-CONSOLE-49) — the wizard's IMPACT line,
 * and the editor's banner's list of the runs already graded under it. */
export interface ImpactDoc {
  /** The teacher label; `package_version_id` is the id (FR-CONSOLE-74). */
  package_version: string;
  package_version_id: string;
  runs: number;
  students: number;
  run_records: { run_id: string; cohort_id: string; state: string }[];
  regrading: { triggered: boolean; detail: string };
}

export async function fetchImpact(
  packageVersion: string,
  signal?: AbortSignal,
): Promise<ImpactDoc> {
  return fetchRead<ImpactDoc>("/api/v1/impact", signal, { package_version: packageVersion });
}

/** The park, under its teacher name (FR-CONSOLE-47) — the parked count the stepper names. */
export interface ParkedDoc {
  parked: {
    submission_id: string;
    cohort_id: string;
    reason: string;
    reason_label: string;
    matched_student: string | null;
    /** The matched student's listed name. */
    matched_name?: string | null;
    match_note: string;
    /** FR-CONSOLE-96: the mark as scanned (a same-origin image URL), or null — then
     * `crop_note` says none is kept. */
    crop?: string | null;
    crops?: { url: string; caption: string; question_id: string | null }[];
    crop_note?: string | null;
    resolutions: string[];
    resolvable: boolean;
    /** The paper's student was not matched, but its pages were read: it can be given to
     * one of the class's students who has no paper yet. */
    assignable?: boolean;
    students_without_paper?: { student_ref: string; full_name: string | null }[];
    /** A second paper for a student who already has one (FR-INGEST-41): the student, and
     * their earlier paper — whether a run graded it (then it stays). */
    duplicate_of?: {
      student_ref: string;
      full_name: string | null;
      submission_id: string | null;
      graded: boolean;
    } | null;
    /** The operator decisions recorded for this paper, oldest first. */
    decisions?: {
      resolution: string;
      actor: string;
      student_ref: string | null;
      full_name?: string | null;
      note: string | null;
      decided_at: string;
    }[];
  }[];
  counts: { total: number; by_reason: Record<string, number> };
}

export async function fetchParked(signal?: AbortSignal): Promise<ParkedDoc> {
  return fetchRead<ParkedDoc>("/api/v1/parked", signal);
}

/** The jobs read's records (`CT-CONSOLE-37`'s field set) — the grading-point progress the
 * stepper's grading row renders. */
export interface JobRecord {
  award_warning?: string | null;
  job_id: string;
  kind: string;
  state: string;
  /** The authoring job's stage word ("reading documents", "drafting", "writing draft") —
   * set only while an authoring job reports stage-level progress (FR-AUTHOR-30). */
  stage?: string | null;
  /** The tries the current step item spent and the budget it had — the draft job's
   * per-item retry state, shown as "attempt x of y". */
  attempt?: number | null;
  attempts?: number | null;
  progress: { done: number | null; total: number | null; current: string | null };
  started_at: string | null;
  finished_at: string | null;
  cost_usd: number | null;
  error: { detail: string | null; next_action: string | null };
  /** The truthful run revision this row was read at (FR-UI-60, #1007). */
  revision?: number;
  cohort_id?: string;
  /** The enumerated operations the run surface exposes, and the subset this run permits. */
  actions?: string[];
  available_actions?: string[];
  /** The confirmation a permitted Delete carries at this revision (FR-ORCH-50). */
  confirm_delete?: string;
}

export interface JobsDoc {
  jobs: JobRecord[];
}

export async function fetchJobs(signal?: AbortSignal): Promise<JobsDoc> {
  return fetchRead<JobsDoc>("/api/v1/jobs", signal);
}

/**
 * The secondary pages' read payloads (FR-UI-18..21, this issue's pages). Each screen renders
 * what its read carried; a screen never invents a count or a state (CT-UI-08), and a next
 * step arrives already worded. `projected` is the read's own observability block (seam 4);
 * the screens do not shape it.
 */

/** The issues read (`GET /api/v1/issues?run_id=...`): the run's issues as the server's own
 * teacher sentences — every card's what / affects / next step arrives already worded. */
export interface IssuesDoc {
  run_id: string | null;
  issues: Array<{
    issue_id: string;
    source: string;
    what: string;
    affects: string;
    next_step: string;
    next_route?: "monitor" | "results";
  }>;
  projected: Record<string, unknown>;
}

/** The logs read (`GET /api/v1/logs?run_id=...&page=...`): one page of the run's records,
 * each already typed (milestone / summary / problem) and worded. */
export interface LogsDoc {
  run_id: string | null;
  records: Array<{
    record_id: string;
    kind: string;
    stage: string | null;
    at: string | null;
    text: string;
    detail: string | null;
  }>;
  page: { size: number; shown: number; more_available: boolean };
  projected: Record<string, unknown>;
}

/** One settings row: the projection's `SettingView`, as the read carries it. */
export interface SettingRow {
  field: string;
  label: string;
  value: string;
  type: string;
  editable: boolean;
  choices: string[];
  configured: boolean | null;
}

/** The configuration read (`GET /api/v1/config`): the settings rows in projection form —
 * each row's `field` names the write path's own setting id (an `EDITABLE_SETTINGS` value),
 * so the settings page posts its `update configuration` edits keyed by what it rendered. */
export interface ConfigDoc {
  settings: SettingRow[];
  projected: Record<string, unknown>;
}

export async function fetchIssues(runId: string, signal?: AbortSignal): Promise<IssuesDoc> {
  return fetchRead<IssuesDoc>("/api/v1/issues", signal, { run_id: runId });
}

export async function fetchLogs(
  runId: string,
  page: number,
  signal?: AbortSignal,
): Promise<LogsDoc> {
  return fetchRead<LogsDoc>("/api/v1/logs", signal, { run_id: runId, page: String(page) });
}

/** One block of a display section (FR-CONSOLE-98, #999's projection): a labeled fact, a
 * body of text that carries its own line layout, or pretty JSON already serialized by
 * the read. The UI renders these as returned (CT-UI-15) — it manufactures no structure. */
export type AiCallBlock =
  | { kind: "field"; label: string; value: string }
  | { kind: "body"; label: string | null; body: string }
  | { kind: "json"; label: string | null; json: string };

/** One labeled section of the human projection (FR-CONSOLE-98): its part of the attempt
 * (`call` / `request` / `response` / `outcome`), whether it is `shown` or explicitly
 * `not_recorded` / `unavailable`, and whether its shape was recognized — an unrecognized
 * record is shown as recorded, under the names it carries, never dropped. */
export interface AiCallSection {
  key: string;
  heading: string;
  part: string;
  state: string;
  parsed: boolean;
  blocks: AiCallBlock[];
}

/** The human projection attached beside one journal record (#999, FR-CONSOLE-98…100):
 * ordered sections and — for a Jev decision — the logical request and reply as pretty
 * JSON. `format` is what a consumer checks before reading the rest. */
export interface AiCallDisplay {
  format: string;
  grammar: string;
  sections: AiCallSection[];
  jev_json: { request: string; response: string } | null;
}

/** One journaled AI call, as the read answers it (FR-CONSOLE-78): the journal's own
 * fields, the kind's teacher label, the student and question it belongs to, and the
 * verbatim request and response. A Jev decision carries `confidence` — the gate's value
 * and the threshold the run recorded (FR-UI-34); other kinds carry `confidence: null`.
 * `display` is the served human projection (FR-UI-58) — present on every current read;
 * absent only from an older one, in which case the UI shows the raw record as it is. */
export interface AiCallRow {
  display?: AiCallDisplay;
  call_id: string | null;
  attempt: number | null;
  at: string | null;
  kind: string;
  kind_label: string;
  cohort_id: string | null;
  run_id: string | null;
  work_id: string | null;
  submission_id: string | null;
  student_ref: string | null;
  student_name: string | null;
  criterion_id: string | null;
  question: string | null;
  package_id: string | null;
  model: string | null;
  resolved_build: string | null;
  outcome: string | null;
  error: string | null;
  latency_ms: number | null;
  tokens_in: number | null;
  tokens_out: number | null;
  cost: string | number | null;
  request: unknown;
  response: unknown;
  confidence?: { value: number; threshold: string | null } | null;
}

/** One page of the AI-call read (FR-CONSOLE-78): newest first, 50 per page, with the
 * paging and the projection (what was read, how many matched) beside them. */
export interface AiCallsDoc {
  items: AiCallRow[];
  page: number;
  page_size: number;
  total: number;
  more: boolean;
  filters: Record<string, unknown>;
  projected: { files_read: number; records_read: number; matched: number };
}

export async function fetchConfig(signal?: AbortSignal): Promise<ConfigDoc> {
  return fetchRead<ConfigDoc>("/api/v1/config", signal);
}

/** The one job's extended read (`GET /api/v1/jobs/{job_id}`): the record plus its measured
 * statistics — a statistic is shown only under the read's own key (CT-UI-08). */
export type JobDetailDoc = JobRecord & {
  statistics: { duration_seconds: number | null; items_graded: number | null };
};

export async function fetchJob(jobId: string, signal?: AbortSignal): Promise<JobDetailDoc> {
  return fetchRead<JobDetailDoc>(`/api/v1/jobs/${encodeURIComponent(jobId)}`, signal);
}

/** The manuals index (`GET /api/v1/manuals`) — the help panel's and help centre's list. */
export interface ManualsIndexDoc {
  manuals: Array<{ manual_id: string; title: string }>;
  projected?: Record<string, unknown>;
}

/** One manual (`GET /api/v1/manuals/{manual_id}`): the table of contents the help panel
 * matches the current screen against for its "this screen's manual section" link. */
export interface ManualDoc {
  manual_id: string;
  title: string;
  toc: Array<{ anchor: string; heading: string }>;
}

export async function fetchManuals(signal?: AbortSignal): Promise<ManualsIndexDoc> {
  return fetchRead<ManualsIndexDoc>("/api/v1/manuals", signal);
}

export async function fetchManual(manualId: string, signal?: AbortSignal): Promise<ManualDoc> {
  return fetchRead<ManualDoc>(`/api/v1/manuals/${encodeURIComponent(manualId)}`, signal);
}

// --- the authoring screens' reads (FR-UI-11..13, #764) --------------------------------------------

/**
 * The one POST read the SPA makes: the authoring preview. Its body carries the uploaded
 * documents themselves, because document content can never travel in a URL or a query
 * string (`CT-CONSOLE-34`), and the read writes nothing anywhere. A refusal (a body the
 * read cannot use) comes back as a thrown named message, the same shape `fetchRead`
 * renders.
 */
export async function postRead<T>(
  path: string,
  body: Record<string, unknown>,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok) {
    const refusal = await response.text().catch(() => "");
    let detail = "";
    try {
      detail = String(JSON.parse(refusal).error ?? "");
    } catch {
      detail = "";
    }
    throw new Error(detail || "the console could not read that");
  }
  return (await response.json()) as T;
}

/** One table cell of the typed preview, at its 0-based grid position: an empty cell has
 * `text === ""`, and a grid position covered by another cell's span has no cell of its
 * own. `blocks` is the cell's own typed content, ordinals restarting at 0. */
export interface PreviewCellDoc {
  row: number;
  column: number;
  text: string;
  row_span?: number;
  col_span?: number;
  blocks?: PreviewBlockDoc[];
}

/** One block of the typed read-back (`M-AUTHOR`'s `PreviewBlock`, FR-AUTHOR-36): the kind
 * names the semantics — heading, paragraph, list item, table, a picture marked where it
 * stands, or a construct the preview cannot show — and the other fields carry that kind's
 * own structure, so no consumer splits flattened text to get it back. `page` is a physical
 * page (1-based, PDF only) and null where the format has none; `break_after` is the exact
 * line break that followed in a plain-text source, so `text + break_after` over the blocks
 * gives back every decoded character. `blocks` is a text box's own content. */
export interface PreviewBlockDoc {
  kind: "heading" | "paragraph" | "list_item" | "table" | "image_ref" | "unsupported";
  text: string;
  ordinal: number;
  page?: number | null;
  level?: number | null;
  ordered?: boolean | null;
  inferred?: boolean;
  rows?: PreviewCellDoc[][] | null;
  construct?: string | null;
  within?: number | null;
  offset?: number | null;
  break_after?: string;
  blocks?: PreviewBlockDoc[];
}

/** The typed preview of one selected source (FR-AUTHOR-39), beside the legacy summary:
 * its disposition (readable, needing the page reader, refused), its semantic blocks, its
 * page inventory, and the SHA-256 digest the separate page read binds to. A refused
 * source carries no blocks and no pages. */
export interface SourcePreviewDoc {
  digest: string;
  media_type: string | null;
  disposition: "readable" | "needs_reading" | "refused";
  blocks?: PreviewBlockDoc[];
  page_count?: number | null;
  pages?: Array<{ page: number; has_text: boolean }>;
  warnings?: Array<{ code: string; message: string }>;
  reason_code?: string | null;
  reason?: string | null;
  next_step?: string | null;
  limit?: string | null;
  stats?: { byte_size: number; decompressed_bytes: number; element_count: number };
}

/** One uploaded document, as the preview read answers it: accepted documents carry their
 * blocks, counts and warnings; refused ones carry the refusal with its next step.
 * `selection_id` echoes the correlation token the request gave the file, `source_preview`
 * is the typed read of the bytes as they stand, and `eligible_for_drafting` is the
 * console's own verdict on whether the draft would take the file (FR-CONSOLE-101) — a
 * scan is taken even though this read shows no text for it. */
export interface PreviewDocument {
  name: string;
  accepted: boolean;
  selection_id?: string | null;
  source_preview?: SourcePreviewDoc | null;
  eligible_for_drafting?: boolean;
  pages?: number;
  blocks?: Array<{ kind: string; ordinal: number; page: number; text: string }>;
  stats?: {
    page_count: number;
    block_count: number;
    word_count: number;
    table_count: number;
    image_count: number;
  };
  warnings?: Array<{ code: string; message: string }>;
  refusal?: { detail: string; next_action: string };
}

export interface PreviewDoc {
  documents: PreviewDocument[];
  projected: { received: number; accepted: number; refused: number; blocks: number };
}

export async function previewDocuments(
  documents: Array<{ name: string; content_base64: string; selection_id: string }>,
  signal?: AbortSignal,
): Promise<PreviewDoc> {
  return postRead<PreviewDoc>("/api/v1/authoring/preview", { documents }, signal);
}

/** One page of one previewed source as a picture, or why there is none (FR-AUTHOR-37/38,
 * CT-AUTHOR-32): the body carries the file's own bytes, the digest the preview reported
 * and the one-based page, and the answer can only ever be shown for that selection,
 * source and page. A page that cannot be drawn answers with `error`, `reason` and
 * `next_step` on `raster_page` — a stale digest, a page out of range, a renderer the
 * console does not have — never a blank picture. */
export interface RasterPageDoc {
  digest: string;
  page: number;
  error?: string | null;
  cause?: string | null;
  reason?: string | null;
  next_step?: string | null;
  image_base64?: string | null;
  media_type?: string | null;
  width?: number | null;
  height?: number | null;
  page_count?: number | null;
  representation?: string | null;
  label?: string | null;
  limitations?: string[];
}

export async function previewSourcePage(
  selectionId: string,
  contentBase64: string,
  digest: string,
  page: number,
  signal?: AbortSignal,
): Promise<{ selection_id: string; raster_page: RasterPageDoc }> {
  return postRead<{ selection_id: string; raster_page: RasterPageDoc }>(
    "/api/v1/authoring/preview/page",
    { selection_id: selectionId, content_base64: contentBase64, digest, page },
    signal,
  );
}

/** One missing piece in the draft, as the draft read carries it: the item's id, its
 * location through the structure, the reason it stands, and what to supply. */
export interface DraftPlaceholder {
  item_id: string;
  location: string;
  reason: string;
  supply: string;
  /** The teacher's side of the gap (FR-AUTHOR-31): the plain question, the form of the
   * answer in words, and the answer's kind with its limits — the one definition the
   * field's format line and its check read. */
  question?: string;
  answer_hint?: string;
  answer_kind?: string;
  answer_min?: number | null;
  answer_max?: number | null;
  /** The item ids this question waits on before its own range is known (FR-AUTHOR-32:
   * a grade floor needs the questions' points first) — empty when it can be answered. */
  waiting_on?: string[];
}

/** One value in the package summary, as the read serves it (FR-CONSOLE-72): the display
 * text, whether it is answered at all, and where it came from — the teacher's own answer
 * or the documents. An unanswered value's text is the served "Not answered yet". */
export interface SummaryPiece {
  value: unknown;
  answered: boolean;
  source: string | null;
}

/** One question in the summary, in paper order, with its rubric lines under it. */
export interface SummaryQuestion {
  number: string;
  text: SummaryPiece;
  points: SummaryPiece;
  type: SummaryPiece;
  rubric: Array<{
    criterion_id: string;
    part_of?: string | null;
    correct_option?: SummaryPiece;
    levels?: SummaryPiece;
    points?: number | null;
  }>;
  expected_answer?: SummaryPiece;
  correct_option?: SummaryPiece;
}

/** The grade table in the summary: each grade and the lowest total that earns it, with
 * the test's maximum. A whole-table placeholder arrives with no rows and its own piece. */
export interface SummaryGrades {
  rows: Array<{ grade: string; lowest_total: unknown; answered: boolean; source: string | null }>;
  answered: boolean;
  max: number;
  value?: string;
  source?: string | null;
}

/** The package summary itself (FR-CONSOLE-72, `aeh.console.package_summary`): the whole
 * draft as it would be published, with the approve screen's reading order riding the
 * fields — test, approver, grade table, questions with their rubric, total points. */
export interface PackageSummary {
  test: SummaryPiece;
  approver: SummaryPiece;
  questions: SummaryQuestion[];
  total_points: number;
  points_complete: boolean;
  grades: SummaryGrades;
  unanswered: number;
}

/** One question in the draft, as the structure read projects it. `options` is the letters
 * the read has always answered; the labels ride the additive `option_labels` map beside
 * them. A question whose options stand as a placeholder sentinel arrives with an empty
 * letters list. */
export interface DraftQuestion {
  id: string;
  type: string;
  points: number | null;
  text: string;
  options: string[];
  option_labels?: Record<string, string>;
  model_answer: string | null;
}

/** One grading point in the draft, with its score levels as the read carries them. */
export interface DraftCriterion {
  id: string;
  question: string;
  points: number | null;
  score_method: string | null;
  component_of: string | null;
  /** `note`: the descriptor lint's advice (FR-AUTHOR-34), for a level whose descriptor
   * says how good the answer is rather than what it does. Advice, never a refusal. */
  score_levels: Array<{
    name: string;
    points: number | null;
    descriptor: string;
    note?: string | null;
  }>;
  key?: string | string[] | null;
  /** FR-UI-37: a judged line's model as publication will set it, and whether FR-PKG-29's
   * default chose it. Absent on an answer-key line and on a composite (marked through its
   * aspects, each a line of its own). */
  scoring?: string;
  chosen_automatically?: boolean;
  /** FR-UI-54: on a line whose model was chosen automatically, whether the review screen
   * asks the teacher to confirm or change it (`ask`, at most NFR-SETUP-01's cap) or only
   * lists it (`list`, the lines beyond the cap). */
  confirm?: "ask" | "list";
}

/** One validation issue the draft already carries, as the read projects it. */
export interface DraftIssueRow {
  field: string;
  message: string;
}

/** The draft-structure read (`GET /api/v1/authoring/draft`): the draft as structure —
 * never as TOML text (`ADR-45`). `draft` is null when no readable draft stands; the
 * upload ceiling rides every answer (`CT-CONSOLE-36`), so the screens enforce the same
 * bound client-side with the same teacher sentence. */
export interface AuthoringDraftDoc {
  draft: {
    package_id: string;
    file_name: string;
    package: string | null;
    approved_by: string | null;
    items: DraftQuestion[];
    criteria: DraftCriterion[];
    grades: unknown;
    placeholders: DraftPlaceholder[];
    /** Question-points gaps (FR-AUTHOR-32): a report-only gap stands in no sentinel, so
     * the points questions ride beside `placeholders`, same shape, same answer action. */
    points_questions?: DraftPlaceholder[];
    issues: DraftIssueRow[];
    missing_pieces: number;
    /** FR-CONSOLE-72: the package as it would be published, answers merged in. */
    summary?: PackageSummary;
    /** FR-UI-27: the served approved state — the FR-CONSOLE-73 sentence with the Load
     * papers link, present exactly when the draft stands approved and unchanged. */
    published?: { detail: string; next: { label: string; route: string } };
    /** The generated marking guide a draft job saved beside the draft, when one stands.
     * The PDF itself is served by `GET /api/v1/authoring/rubric?package_id=…`. */
    generated_rubric?: { file_name: string } | null;
  } | null;
  doc_max_bytes: number;
  /** FR-CONSOLE-111: the package ids of the drafts never approved, or changed since. */
  unfinished?: string[];
  projected: { items: number; criteria: number; placeholders: number; issues: number };
}

export async function fetchAuthoringDraft(
  signal?: AbortSignal,
  packageId?: string | null,
): Promise<AuthoringDraftDoc> {
  const params = packageId ? { package_id: packageId } : undefined;
  return fetchRead<AuthoringDraftDoc>("/api/v1/authoring/draft", signal, params);
}

/** A chosen file's bytes as base64, for an action body: file content never travels in a URL
 * or a query string (`CT-CONSOLE-34`), only inside the request body. */
export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result ?? "");
      resolve(result.slice(result.indexOf(",") + 1));
    };
    reader.onerror = () => reject(reader.error ?? new Error("the file could not be read"));
    reader.readAsDataURL(file);
  });
}

/** Past tests (FR-CONSOLE-70): every grading run, newest first, with its class, test version,
 * dates and graded students by name. */
export interface PastTestStudent {
  submission_id: string;
  student_ref: string | null;
  full_name: string | null;
  total: number | null;
  state: string;
}

export interface PastTestRun {
  run_id: string;
  cohort_id: string;
  package_id: string;
  package_version_id: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  students: PastTestStudent[];
}

export interface PastTestsDoc {
  runs: PastTestRun[];
  unreadable_runs: number;
}

/** One class's contribution to a test's record (FR-STATS-35): its date and name, and the
 * blind answers it collected or why it collected none. */
export interface RecordAdministration {
  date: string;
  class_name: string;
  blind_count?: number;
  absence_reason?: "skipped" | "none_marked" | (string & {});
  unmarked_count?: number;
}

/** The package record (`GET /api/v1/packages/record`, FR-CONSOLE-84): a test version's blind
 * answers across every class that took it, per-question agreement once there are enough,
 * and each class's contribution. */
export interface PackageRecordDoc {
  package_version_id: string;
  version_label: string;
  blind_labels: number;
  min_n_for_headline: number;
  too_few: boolean;
  criteria: ValidityFigure[];
  administrations: RecordAdministration[];
  /** What the teacher should act on: the repeated-skip alert (FR-CONSOLE-81). */
  alerts?: { code: string; text: string }[];
}

/** One level of a grading point, as the test's own package declares it (FR-CONSOLE-104):
 * its name, its points, and the package's description of it. */
export interface TestRubricLevel {
  name: string;
  points: number;
  descriptor: string;
}

/** One grading point of a question — its construct, how it is marked, and the levels an
 * answer can reach. A composite (`component_of`) is marked through its parts, which are
 * their own lines beside it. */
export interface TestRubric {
  criterion_id: string;
  component_of: string | null;
  construct_tag: string;
  points: number | null;
  /** `bands`, `evidence_sum` or `general` — an open set the screen renders neutral. */
  score_method: string;
  why: string;
  score_levels: TestRubricLevel[];
}

/** One question of the loaded test: its paper prompt, its type and points, its answer
 * options, and the rubrics it is marked against (FR-CONSOLE-104). */
export interface TestRubricQuestion {
  question_id: string;
  number: number;
  /** The paper's wording; empty when the test stored none (an unconfirmed inventory). */
  text: string;
  question_type: string;
  points: number | null;
  options: { option_id: string; label: string }[];
  /** The rubric type by its teacher name ("Simple evidence"); empty when nothing marks it. */
  rubric_type: string;
  rubrics: TestRubric[];
}

/** The loaded test and its rubrics (`GET /api/v1/packages/test`, FR-CONSOLE-104 / FR-UI-61):
 * what the **Test & rubrics** screen shows. `package_version_id` is null when the console
 * holds no test; `note` then says so in teacher words. */
export interface TestRubricsDoc {
  package_id: string | null;
  package_version_id: string | null;
  /** The teacher label, "version 1" — never the internal `@hash` id. */
  package_version: string | null;
  approved_by: string | null;
  approved_on: string | null;
  total_points: number | null;
  questions: TestRubricQuestion[];
  grades: { plain_language: string; rows: { grade: string; lowest_total: number }[] };
  note: string | null;
}

/** One part of a marked example's form (FR-UI-44): a criterion marked by hand, its question,
 * the answer as read from the paper, the levels with their descriptions, and the teacher's
 * saved mark. */
export interface ExamplePart {
  criterion_id: string;
  question_id: string;
  question: string;
  answer: string;
  bands: BlindBand[];
  your_mark: string | null;
}

/** One marked example: the file the teacher uploaded and whether every part has a mark. */
export interface MarkedExample {
  document_id: string;
  file_name: string;
  number: number;
  marked: boolean;
  parts: ExamplePart[];
}

/** The marked examples step (`GET /api/v1/calibration/examples`, FR-CONSOLE-87): the step's
 * state, its limits, each example with its form, the check's clock, the cost, and where the
 * clarified rubric stands. No count of matching marks and no figure (D5). */
export interface ExamplesDoc {
  package_version: string;
  status:
    | "not_started"
    | "uploaded"
    | "marked"
    | "checking"
    | "stopped"
    | "checked"
    | "answered"
    | "skipped"
    | (string & {});
  format: string;
  limit: number;
  recommended: [number, number];
  test_paper_read?: boolean;
  examples: MarkedExample[];
  checking: { state: string; started_at: string | null; ended_at: string | null } | null;
  consent: { stored: string | null; options: { value: string; meaning: string }[] };
  cost: { text: string };
  clarified_rubric: { state: string; text: string } | null;
}

/** One difference between the teacher's mark and the system's on an example (FR-UI-45). */
export interface ExampleDifference {
  example: string;
  document_id: string;
  criterion_id: string;
  part: string;
  answer: string;
  your_mark: string;
  system_mark: string;
  system_reason: string;
  side_by_side_with?: string;
  /** The other example the system put on the same level that the teacher marked differently. */
  paired?: { example: string; answer: string; your_mark: string | null };
}

/** Where the system read the rubric differently (`GET /api/v1/calibration/differences`),
 * grouped by cause. No count of matching marks and no figure (CT-CALIB-03). */
export interface DifferencesDoc {
  package_version: string;
  checked: boolean;
  groups: {
    cause: "rubric_ambiguity" | "model_failure" | "teacher_inconsistency" | (string & {});
    heading: string;
    next: string;
    differences: ExampleDifference[];
  }[];
  sentence: string;
}

/** One question put to the teacher about a level's description, with two examples. */
export interface ExampleQuestion {
  question_id: string;
  heading: string;
  part: string;
  level: string;
  descriptor: string;
  text: string;
  options: string[];
  examples: { example: string; answer: string; your_mark: string; system_mark: string }[];
}

/** The questions (`GET /api/v1/calibration/questions`) and whether they were dealt with. */
export interface QuestionsDoc {
  package_version: string;
  status: "open" | "answered" | "skipped" | "none" | (string & {});
  questions: ExampleQuestion[];
  sentence: string;
}
