import { useEffect, useMemo, useState, type ReactNode } from "react";
import { CircleCheck, TriangleAlert } from "lucide-react";
import type { ResultCriterion, ResultsScreen as ResultsDoc, ResultStudent } from "../api";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { ElapsedClock } from "../components/Elapsed";
import { GradeFooter } from "../components/GradeFooter";
import { percentText, provisionalRangeText, scoreText } from "../gradeRange";
import {
  describedBy,
  errorIdFor,
  FieldError,
  FormatLine,
  formatIdFor,
} from "../components/Field";
import { DisabledReason } from "../components/Outcome";
import {
  NOT_FINAL_REASON_TEXT,
  checkField,
  durationLabel,
  fixFieldFirst,
  FORMAT_CHOOSE_ONE,
  type FieldSpec,
} from "../wizard/vocabulary";
import { AgreementBlock } from "../components/Agreement";
import { anyHeldBack, HeldBack } from "../components/HeldBack";
import { OverrideForm, type OverrideChange } from "../components/Override";
import { ReadScreen } from "../components/ReadScreen";
import { useNavigate } from "../navigate";
import { useToast } from "../state/StateDisplay";
import {
  flagLabel,
  flagTone,
  lineLabel,
  scoreStateLabel,
} from "../state/model";
import { useScreenRead } from "../useScreenRead";
import { sharedNames, studentLabel } from "../studentNames";
import { useRunParams } from "../selection";
import { plural } from "../components/ui/format";
import { Avatar, Card, ConfidenceText, DataTable, Menu, StatTile, StatusPill, Tabs, type Column } from "../components/ui";
import "../styles/screens/results.css";

/**
 * Results (FR-UI-91, rebuild plan WP-18): four tabs — **Overview** (the grades' state, five
 * tiles including "Confidence in the grades", "Success metrics", the grade distribution and
 * the agreement block), **Students** (a sortable table: name, total, grade, lowest confidence,
 * one cell per question coloured by level, flags, and a row ⋯ menu), **Questions** (the
 * `/results/questions` route, ADR-68) and **Downloads** (grouped by Marks, Confidence,
 * Reports, Test and Backup). The Review window and the key correction sit behind the ⋯
 * "Grading settings" menu. Every count, mean and band comes from the rows the read served
 * (`CT-UI-08`): the screen formats and counts served rows, it never invents a figure.
 *
 * Each student's grade still shows beside an editable band control (`FR-CONSOLE-20`
 * invariant 16): the row's "Change a final grade" opens that student's lines and the
 * override — band selection plus a required reason.
 */

/** FR-UI-39's addition to the "Approve all grades" confirmation while the draw is open. */
const BLIND_STILL_OPEN = "This does not finish your blind sample; you can still mark it.";

/** The flag filter's FR-UI-50 choice: "Could move a grade". */
const COULD_MOVE = "could_move_grade";
/** The flag filter's "any flag" choice (the Overview's Flagged tile opens it). */
const ANY_FLAG = "any";

function matchesFilters(student: ResultStudent, search: string, level: string, flag: string): boolean {
  if (search !== "") {
    const needle = search.toLowerCase();
    // The teacher searches by the name they know the student by.
    const hay = `${student.full_name ?? ""} ${student.student_ref ?? ""}`.toLowerCase();
    if (!hay.includes(needle)) return false;
  }
  if (level !== "" && !student.criteria.some((criterion) => criterion.criterion_band === level)) {
    return false;
  }
  if (flag === COULD_MOVE) {
    // FR-UI-50: the students whose unreviewed lines could move their grade (a held-back
    // student's risk is not served, so they never match).
    return Boolean(student.boundary_at_risk) && student.hidden_until_blind !== true;
  }
  if (flag === ANY_FLAG) {
    return student.criteria.some((criterion) => criterion.flag !== null);
  }
  if (flag !== "" && !student.criteria.some((criterion) => criterion.flag === flag)) {
    return false;
  }
  return true;
}

/** The whole-grade sample's screen (FR-UI-49), offered from Results. */
const WHOLE_GRADE_ROUTE = "/results/whole-grade";

/** The element holding one student's change form on this screen. */
function overrideAnchor(submissionId: string): string {
  return `override-${submissionId}`;
}

/** The tabs (FR-UI-91). "questions" is a route of its own (ADR-68). */
type ResultsTab = "overview" | "students" | "questions" | "downloads";

function initialTab(): ResultsTab {
  const query = window.location.hash.split("?")[1] ?? "";
  const asked = new URLSearchParams(query).get("tab");
  return asked === "students" || asked === "downloads" ? asked : "overview";
}

/** A confidence as the teacher reads it: a whole percentage. */
function confidenceText(value: number): string {
  return `${Math.round(value * 100)}%`;
}

/** The confidences a reader may see: every line not held back by the blind sample. */
function visibleLines(students: ResultStudent[]): ResultCriterion[] {
  return students
    .filter((student) => student.hidden_until_blind !== true)
    .flatMap((student) => student.criteria.filter((line) => line.hidden_until_blind !== true));
}

/** The student's lowest final confidence, or null when none was recorded or it is held back. */
function lowestConfidence(student: ResultStudent): ResultCriterion | null {
  if (student.hidden_until_blind === true) return null;
  let lowest: ResultCriterion | null = null;
  for (const line of student.criteria) {
    if (line.hidden_until_blind === true || line.confidence == null) continue;
    if (lowest === null || line.confidence < (lowest.confidence ?? 1)) lowest = line;
  }
  return lowest;
}

function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[mid]! : (sorted[mid - 1]! + sorted[mid]!) / 2;
}

/**
 * One line's band, inside its level control (CT-UI-12, FR-CONSOLE-20 invariant 16): the band
 * beside **Change**, which opens this student's change form at that line — the one write path
 * (`OverrideForm`), reached from the band itself.
 */
function LineBand({ band, submissionId, criterionId, amendedFrom }: {
  band: string;
  submissionId: string;
  criterionId: string;
  /** The stored level, shown "(amended from …)" inside the control when it differs. */
  amendedFrom: string;
}) {
  const open = (): void => {
    const form = document.getElementById(overrideAnchor(submissionId))
      ?.querySelector<HTMLDetailsElement>("details.override");
    if (form == null) {
      return;
    }
    form.open = true;
    const select = form.querySelector<HTMLSelectElement>(
      `select[name="criterion-band-${CSS.escape(criterionId)}"]`);
    select?.focus();
  };
  return (
    <span className="band-control" data-band-control="">
      <span className="band-value">{band}</span>
      {amendedFrom !== band && (
        <span className="band-note"> (amended from {amendedFrom})</span>
      )}{" "}
      <button type="button" className="button button-small" onClick={open}>
        Change
      </button>
    </span>
  );
}

/**
 * The "Confidence in the grades" distribution (FR-UI-91, B.7b): one segment per band whose
 * width is its share of the served `confidence_band` counts, with the counts in words.
 */
function ConfidenceDistribution({ lines }: { lines: ResultCriterion[] }) {
  const counts = { high: 0, medium: 0, low: 0 };
  for (const line of lines) {
    if (line.confidence_band === "high" || line.confidence_band === "medium"
        || line.confidence_band === "low") {
      counts[line.confidence_band] += 1;
    }
  }
  const total = counts.high + counts.medium + counts.low;
  if (total === 0) return null;
  const bands = [
    { band: "high", label: "High", count: counts.high },
    { band: "medium", label: "Medium", count: counts.medium },
    { band: "low", label: "Low", count: counts.low },
  ];
  return (
    <span className="conf-dist" data-field="results.confidence_distribution">
      <span className="conf-dist-track" aria-hidden="true">
        {bands.filter((entry) => entry.count > 0).map((entry) => (
          <span
            key={entry.band}
            className={`conf-dist-seg conf-dist-${entry.band}`}
            data-band={entry.band}
            data-count={entry.count}
            style={{ width: `${(entry.count / total) * 100}%` }}
          />
        ))}
      </span>
      <span className="conf-dist-legend">
        {bands.map((entry) => `${entry.label} ${entry.count}`).join(" · ")}
      </span>
    </span>
  );
}

/** The grade names in order from the lowest mean percentage to the highest. */
function gradesByMean(students: ResultStudent[]): string[] {
  const sums = new Map<string, { total: number; n: number }>();
  for (const student of students) {
    const grade = student.grade ?? "";
    if (grade === "" || student.hidden_until_blind === true) continue;
    const share = student.total_points != null && student.total_max
      ? student.total_points / student.total_max : 0;
    const entry = sums.get(grade) ?? { total: 0, n: 0 };
    entry.total += share;
    entry.n += 1;
    sums.set(grade, entry);
  }
  return [...sums.entries()]
    .sort((a, b) => a[1].total / a[1].n - b[1].total / b[1].n)
    .map(([name]) => name);
}

/**
 * How many students got each grade (FR-UI-91): one stacked bar in the package's own grade
 * names, the lowest grade amber and the others teal, with the counts in words.
 */
function GradeDistribution({ students }: { students: ResultStudent[] }) {
  const counts = new Map<string, number>();
  for (const student of students) {
    const grade = student.grade ?? "";
    if (grade !== "" && student.hidden_until_blind !== true) {
      counts.set(grade, (counts.get(grade) ?? 0) + 1);
    }
  }
  const order = gradesByMean(students);
  if (order.length === 0) {
    return <p className="step-note">No grade is given yet.</p>;
  }
  const total = order.reduce((sum, name) => sum + (counts.get(name) ?? 0), 0);
  const lowest = order.length > 1 ? order[0] : undefined;
  const shown = [...order].reverse();
  const summary = shown.map((name) => `${name}: ${counts.get(name) ?? 0}`).join(", ");
  return (
    <figure className="grade-dist" data-field="results.grade_distribution">
      <span className="grade-dist-track" aria-hidden="true">
        {shown.map((name) => (
          <span
            key={name}
            className={`grade-dist-seg${name === lowest ? " grade-dist-low" : ""}`}
            data-grade={name}
            style={{ width: `${((counts.get(name) ?? 0) / Math.max(1, total)) * 100}%` }}
          />
        ))}
      </span>
      <figcaption className="step-note">Students per grade. {summary}</figcaption>
    </figure>
  );
}

/** The kit's lv0…lv3 tone, low→high, stretched over however many levels the scale declares. */
function levelTone(index: number, count: number): number {
  if (count < 2) return 1;
  return Math.max(0, Math.min(3, Math.round((index * 3) / (count - 1))));
}

/** Scale labels that stay distinguishable when two share a server label: Q1's two aspects
 * both arrive as "Q1", so they read "Q1 · Part 1" and "Q1 · Part 2" in scale order. */
function scaleLabels(scales: ResultsDoc["scales"]): string[] {
  const totals = new Map<string, number>();
  for (const scale of scales) {
    totals.set(scale.label, (totals.get(scale.label) ?? 0) + 1);
  }
  const seen = new Map<string, number>();
  return scales.map((scale) => {
    if ((totals.get(scale.label) ?? 0) <= 1) return scale.label;
    const part = (seen.get(scale.label) ?? 0) + 1;
    seen.set(scale.label, part);
    return `${scale.label} · Part ${part}`;
  });
}

/**
 * "Success metrics" (FR-UI-91): per rubric line, the share of graded answers at each declared
 * level, highest first. A two-level line reads as pass/fail in the package's own words (how
 * many reached the top level); a multi-band line shows how many reached each band. Held-back
 * lines are left out, as everywhere on Results; the denominator is the graded lines on that
 * rubric (CT-UI-08: the screen counts served rows, it never invents a figure).
 */
function SuccessMetrics({ doc }: { doc: ResultsDoc }) {
  const labels = scaleLabels(doc.scales);
  const rows = doc.scales.map((scale, position) => {
    const counts = new Map<string, number>();
    let graded = 0;
    for (const student of doc.students) {
      // Line by line: a student with one drawn line still counts on the others, or the card
      // would say nothing is graded while the sample is open.
      const line = student.criteria.find((entry) => entry.criterion_id === scale.criterion_id);
      if (line === undefined || line.hidden_until_blind === true) continue;
      if (!scale.levels.includes(line.criterion_band)) continue;
      graded += 1;
      counts.set(line.criterion_band, (counts.get(line.criterion_band) ?? 0) + 1);
    }
    const levels = scale.levels
      .map((name, index) => ({
        name,
        count: counts.get(name) ?? 0,
        pct: graded === 0 ? 0 : Math.round(((counts.get(name) ?? 0) / graded) * 100),
        tone: levelTone(index, scale.levels.length),
      }))
      .reverse();
    const top = levels[0];
    return {
      id: scale.criterion_id,
      label: labels[position] ?? scale.label,
      graded,
      levels,
      topName: top?.name ?? "",
      topCount: top?.count ?? 0,
      topPct: top?.pct ?? 0,
      twoLevel: scale.levels.length === 2,
    };
  }).filter((row) => row.graded > 0);

  if (rows.length === 0) {
    return anyHeldBack(doc.students)
      ? <p className="step-note"><HeldBack /></p>
      : <p className="step-note">No graded answers yet.</p>;
  }
  return (
    <ul className="success-metrics" data-field="results.success">
      {rows.map((row) => (
        <li key={row.id} className="success-row" data-field="results.success.row"
          data-criterion={row.id}>
          <div className="success-head">
            <span className="success-caption">{row.label}</span>
            <span className="success-summary">
              {row.twoLevel
                ? `${row.topCount} of ${row.graded} reached ${row.topName} (${row.topPct}%)`
                : `${row.topName}: ${row.topCount} of ${row.graded} (${row.topPct}%)`}
            </span>
          </div>
          <span className="success-track" aria-hidden="true">
            {row.levels.map((level) => (
              <span
                key={level.name}
                className={`success-seg success-seg-tone-${level.tone}`}
                data-level={level.name}
                data-count={level.count}
                style={{ width: `${(level.count / row.graded) * 100}%` }}
              />
            ))}
          </span>
          <ul className="success-legend">
            {row.levels.map((level) => (
              <li key={level.name} data-level={level.name}>
                <span className={`success-dot success-dot-tone-${level.tone}`} aria-hidden="true" />
                {level.name} {level.count} ({level.pct}%)
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}

/** The class's mean total as a percentage of the maximum, over the students with a total. */
function classAverage(students: ResultStudent[]): string {
  const shares = students
    .filter((s) => s.hidden_until_blind !== true && s.total_points != null && s.total_max)
    .map((s) => (s.total_points as number) / (s.total_max as number));
  if (shares.length === 0) return "—";
  return percentText(shares.reduce((a, b) => a + b, 0), shares.length);
}

/** The share of graded students above the lowest grade (with one grade name, all of them). */
function passRate(students: ResultStudent[]): string {
  const order = gradesByMean(students);
  const graded = students.filter((s) => s.hidden_until_blind !== true && (s.grade ?? "") !== "");
  if (graded.length === 0) return "—";
  const lowest = order.length > 1 ? order[0] : undefined;
  const passed = graded.filter((s) => s.grade !== lowest).length;
  return percentText(passed, graded.length);
}

/** One student's total as the table shows it: held back, provisional with its range, or the
 * points and percentage. A final grade never shows a range (VI-123). */
function TotalCell({ student }: { student: ResultStudent }) {
  if (student.hidden_until_blind === true) {
    return <span className="total-grade">Total grade: <HeldBack link={false} /></span>;
  }
  const range = provisionalRangeText(student, student.state);
  const rangeNote = range !== null && (
    <span className="grade-range step-note" data-grade-range="">{range}</span>
  );
  if (student.total_points == null || student.total_max == null) {
    // No total, no range: a paper still missing a mark says neither.
    return student.total == null
      ? <span className="total-grade">—</span>
      : <span className="total-cell"><span className="total-grade">{student.total}</span>{rangeNote}</span>;
  }
  const share = student.total_max ? student.total_points / student.total_max : 0;
  return (
    <span className="total-cell">
      <span className="total-bar" aria-hidden="true">
        <span className="total-bar-fill" style={{ width: `${Math.round(share * 100)}%` }} />
      </span>
      <span className="total-grade" data-field="results.student.total">
        {scoreText(student.total_points)} / {scoreText(student.total_max)}
      </span>
      {rangeNote}
    </span>
  );
}

/** A question's cell, coloured by its share of the question's points (`lv0`..`lv3`). */
function QuestionCell({ question }: { question: NonNullable<ResultStudent["questions"]>[number] }) {
  if (question.hidden_until_blind === true) {
    return <span className="question-cell"><HeldBack link={false} /></span>;
  }
  const awarded = question.points_awarded;
  const share = awarded == null || !question.points_max ? 0 : awarded / question.points_max;
  const level = awarded == null ? 0 : Math.max(0, Math.min(3, Math.round(share * 3)));
  return (
    <span className={`question-cell lv-cell lv-cell-${level}`} data-level={level}>
      {awarded == null ? "—" : scoreText(awarded)} / {scoreText(question.points_max)}
      {question.state === "not_final" && question.not_final_reason !== null && (
        <span
          className="badge badge-warning check-badge"
          title={NOT_FINAL_REASON_TEXT[question.not_final_reason] ?? "Please check this answer."}
        >
          <TriangleAlert size={12} aria-hidden="true" />
          <span> Check</span>
        </span>
      )}
    </span>
  );
}

/** One student's lines by question — the band controls, the approve action and the override
 * (the row ⋯ "Change a final grade" opens it). */
function StudentLines({ doc, student, shared, onApprove, onOverride, onClose }: {
  doc: ResultsDoc;
  student: ResultStudent;
  shared: Set<string>;
  onApprove: (student: ResultStudent, criterion: ResultCriterion) => void;
  onOverride: (text: string, changes: OverrideChange[], final: boolean) => void;
  onClose: () => void;
}) {
  const levelsFor = (criterionId: string): string[] =>
    doc.scales.find((scale) => scale.criterion_id === criterionId)?.levels ?? [];
  const groups = (student.questions ?? []).length > 0
    ? (student.questions ?? []).map((question) => ({
        id: question.question_id,
        label: question.label,
        lines: student.criteria.filter((line) => line.question_id === question.question_id),
        reason: question.state === "not_final" ? question.not_final_reason : null,
      }))
    : [{ id: "all", label: "Every line", lines: student.criteria, reason: null }];
  return (
    <Card
      title={`${studentLabel(student, shared)} — each line`}
      className="result-row result-lines"
      actions={<button type="button" className="button" onClick={onClose}>Close</button>}
    >
      <span>{student.state === "" ? "—" : scoreStateLabel(student.state)}</span>
      {groups.map((group) => (
        <details key={group.id} className="question-detail" open>
          <summary>How each line was scored — {group.label}</summary>
          <ul className="band-list">
            {group.lines.map((criterion) => (
              <li key={criterion.criterion_id}>
                <span className="step-note">{lineLabel(criterion)}</span>{" "}
                {criterion.hidden_until_blind === true ? (
                  <HeldBack link={false} />
                ) : (
                  <LineBand
                    band={criterion.criterion_band}
                    submissionId={student.submission_id}
                    criterionId={criterion.criterion_id}
                    amendedFrom={criterion.stored_band}
                  />
                )}
                {criterion.hidden_until_blind !== true && criterion.confidence != null && (
                  <span className="step-note"> · confidence {confidenceText(criterion.confidence)}</span>
                )}
                {criterion.hidden_until_blind !== true &&
                  (criterion.state !== "final" || criterion.routing === "queued") && (
                  <button type="button" className="button" onClick={() => onApprove(student, criterion)}>
                    Approve as graded
                  </button>
                )}
                {group.reason !== null && (
                  <p className="band-note check-reason">
                    {NOT_FINAL_REASON_TEXT[group.reason] ?? "Please check this answer."}
                  </p>
                )}
                {criterion.flag !== null && (
                  <StatusPill tone={flagTone(criterion.flag) as never} label={flagLabel(criterion.flag)} size="sm" />
                )}
                {criterion.state_reason !== "" && (
                  <p className="band-note check-reason">{criterion.state_reason}</p>
                )}
              </li>
            ))}
          </ul>
        </details>
      ))}
      <div id={overrideAnchor(student.submission_id)}>
        <OverrideForm
          criteria={student.criteria
            // A held-back line has no level to change until the sample closes.
            .filter((criterion) => criterion.hidden_until_blind !== true)
            .map((criterion) => ({
              criterion_id: criterion.criterion_id,
              label: criterion.label,
              criterion_band: criterion.criterion_band,
              levels: levelsFor(criterion.criterion_id).length > 0
                ? levelsFor(criterion.criterion_id)
                : [criterion.criterion_band],
            }))}
          final={student.state === "final"}
          submissionId={student.submission_id}
          runId={doc.run_id}
          onDone={onOverride}
        />
      </div>
    </Card>
  );
}

/** Start a same-origin download from a menu item (a menu item is a button, not a link). */
function startDownload(href: string, name: string): void {
  const link = document.createElement("a");
  link.href = href;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export function Results() {
  const read = useScreenRead<ResultsDoc>("/api/v1/results/screen", useRunParams());
  const navigate = useNavigate();
  const finalize = useActionState(read.retry);
  const approve = useActionState(read.retry);
  const raiseToast = useToast();
  const [remount, setRemount] = useState(0);
  const [tab, setTab] = useState<ResultsTab>(initialTab);
  // The address is the tab's truth: Results' own Export button links to `?tab=downloads`, and a
  // click on that link while Results is already mounted must still open Downloads.
  useEffect(() => {
    const follow = (): void => setTab(initialTab());
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);
  const [search, setSearch] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [flagFilter, setFlagFilter] = useState("");
  const [openStudent, setOpenStudent] = useState<string | null>(null);
  const [settings, setSettings] = useState<"window" | "key" | null>(null);
  const [revision, setRevision] = useState("1");

  const data = read.data;

  const flaggedCount = useMemo(() => {
    if (data === null) return 0;
    return visibleLines(data.students).filter((line) => line.flag !== null).length;
  }, [data]);

  const afterOverride = (_text: string, changes: OverrideChange[], final: boolean): void => {
    read.retry();
    setRemount((n) => n + 1);
    if (changes.length > 0) {
      raiseToast({
        kind: "success",
        text: final
          ? "Final grade changed — the history keeps the original."
          : "The review is saved.",
      });
    }
  };

  const openFinalize = (doc: ResultsDoc): void => {
    if (doc.run_id === null || doc.students.length === 0) {
      return;
    }
    // FR-UI-33's confirmation names what it does out of the API's own document: how many
    // answers were accepted as the AI graded them, and that a later change is recorded.
    const not_final = doc.not_final_questions ?? 0;
    // FR-UI-50: of those, how many could move a student's grade — the served count.
    const could_move = doc.boundary_risk_count ?? 0;
    const test = (doc.package_version_id ?? "").split("@")[0] ?? "";
    // FR-UI-39: approving does not close the blind sample, and while it is open (the read
    // holds its drawn marks back) the confirmation says so.
    const blindOpen = anyHeldBack(doc.students) ? ` ${BLIND_STILL_OPEN}` : "";
    finalize.open({
      title: "Approve all grades",
      description:
        not_final === 0
          ? `Every grade in these results is already final, so there is nothing left ` +
            "to approve for " +
            `${doc.cohort_id ?? "this class"} — ${test || "this test"}. ` +
            "You can still change a grade afterward; the change is recorded." + blindOpen
          : `Approve all grades for ${doc.cohort_id ?? "this class"} — ` +
            `${test || "this test"}? ${not_final} answers you have not checked will be ` +
            `accepted as the AI graded them; ${could_move} of them could move a student's ` +
            "grade. You can still change a grade afterward; the change is recorded." +
            blindOpen,
      confirm: "Approve all",
      action: "finalize batch",
      body: { run_id: doc.run_id, actor: "operator" },
      said: doc.award_warning ? "Review decision recorded." : "All grades are final.",
    });
  };

  const openApprove = (student: ResultStudent, criterion: ResultCriterion): void => {
    if (data?.run_id == null) return;
    approve.open({
      title: `Approve ${criterion.label} as graded?`,
      description:
        `The answer keeps the grade the AI gave it (${criterion.criterion_band}) and the ` +
        "decision is recorded on the answer. The paper's total is updated. To change the " +
        'grade instead, use "Change the grade" below.',
      confirm: "Approve as graded",
      action: "review action",
      body: {
        run_id: data.run_id,
        submission_id: student.submission_id,
        criterion_id: criterion.criterion_id,
        decision: "accept",
      },
      said: "Approved as graded — the paper's grade was updated.",
    });
  };

  const chooseTab = (next: string): void => {
    if (next === "questions") {
      navigate("/results/questions");
      return;
    }
    setTab(next as ResultsTab);
    // Keep the address in step with the visible tab: Results' own Export button names the
    // Downloads view, and it can only be the active item when the address says so.
    navigate(next === "overview" ? "/results" : `/results?tab=${next}`);
  };

  return (
    <ReadScreen title="Results" subtitle="Your class's marks, with the confidence behind each one." read={read}>
      {(doc) => {
        const shared = sharedNames(doc.students);
        const incomplete = doc.students.some((paper) => paper.result_status === "incomplete" || paper.state === "incomplete");
        const lines = visibleLines(doc.students);
        const confidences = lines
          .map((line) => line.confidence)
          .filter((value): value is number => value != null);
        const middle = median(confidences);
        const shown = doc.students
          .filter((student) => matchesFilters(student, search, levelFilter, flagFilter))
          .sort((a, b) => studentLabel(a, shared).localeCompare(
            studentLabel(b, shared), undefined, { sensitivity: "base" }));
        const questions = doc.students.find((s) => (s.questions ?? []).length > 0)?.questions ?? [];
        const opened = doc.students.find((s) => s.submission_id === openStudent) ?? null;
        const marks = doc.run_id !== null && doc.students.length > 0 ? (
          <MarksQuick doc={doc} revision={revision} onRevision={setRevision} />
        ) : null;
        const bannerShown = (!doc.award_warning && !incomplete) || (doc.not_final_questions ?? 0) > 0;
        const settingsMenu = doc.run_id !== null ? (
                      <Menu
                        label="Grading settings"
                        items={[
                          { label: "Review window", onSelect: () => setSettings("window") },
                          ...((doc.answer_keys ?? []).length > 0
                            ? [{ label: "Correct an answer key", onSelect: () => setSettings("key") as void }]
                            : []),
                        ]}
                      />
                    ) : null;
        const columns: Column<ResultStudent>[] = [
          {
            key: "student",
            header: "Student",
            field: "results.student.name",
            sortValue: (s) => studentLabel(s, shared).toLowerCase(),
            cell: (s) => (
              <span className="student-cell">
                <Avatar name={studentLabel(s, shared)} size="sm" />
                <a
                  href={`#/results/students/${s.submission_id}`}
                  onClick={() => navigate(`/results/students/${s.submission_id}`)}
                >
                  {studentLabel(s, shared)}
                </a>
              </span>
            ),
          },
          {
            key: "total",
            header: "Total",
            numeric: true,
            sortValue: (s) => s.hidden_until_blind === true || s.total_points == null
              ? -1 : s.total_points,
            cell: (s) => <TotalCell student={s} />,
          },
          {
            key: "grade",
            header: "Grade",
            field: "results.student.grade",
            sortValue: (s) => (s.hidden_until_blind === true ? "" : s.grade ?? ""),
            cell: (s) => s.hidden_until_blind === true || !s.grade ? "—" : (
              <span className="grade-cell">
                <StatusPill
                  tone={s.grade === gradesByMean(doc.students)[0] && gradesByMean(doc.students).length > 1
                    ? "warning" : "success"}
                  label={s.grade}
                  size="sm"
                />
                {s.state !== "final" && s.state !== "" && (
                  <span className="step-note"> {scoreStateLabel(s.state)}</span>
                )}
              </span>
            ),
          },
          {
            key: "lowest",
            header: "Lowest confidence",
            numeric: true,
            field: "results.student.lowest_confidence",
            sortValue: (s) => lowestConfidence(s)?.confidence ?? 2,
            cell: (s) => {
              const lowest = lowestConfidence(s);
              if (lowest === null || lowest.confidence == null) return "—";
              return (
                <span className="lowest-confidence" data-band={lowest.confidence_band ?? ""}>
                  {lowest.confidence_band === "low" && <TriangleAlert size={12} aria-hidden="true" />}
                  <ConfidenceText value={lowest.confidence} band={lowest.confidence_band} />
                </span>
              );
            },
          },
          ...questions.map((question): Column<ResultStudent> => ({
            key: `q-${question.question_id}`,
            header: question.label,
            numeric: true,
            sortValue: (s) => {
              const own = (s.questions ?? []).find((q) => q.question_id === question.question_id);
              return own?.hidden_until_blind === true ? -1 : own?.points_awarded ?? -1;
            },
            cell: (s) => {
              const own = (s.questions ?? []).find((q) => q.question_id === question.question_id);
              return own === undefined ? "—" : <QuestionCell question={own} />;
            },
          })),
          {
            key: "flags",
            header: "Flags",
            field: "results.student.flags",
            cell: (s) => {
              const kinds = [...new Set(s.criteria
                .filter((line) => line.hidden_until_blind !== true && line.flag !== null)
                .map((line) => line.flag as NonNullable<ResultCriterion["flag"]>))];
              if (kinds.length === 0) return "";
              return (
                <span className="flag-cell">
                  {kinds.map((kind) => (
                    <StatusPill key={kind} tone={flagTone(kind) as never} label={flagLabel(kind)} size="sm" />
                  ))}
                </span>
              );
            },
          },
        ];
        return (
          <>
            {incomplete && (
              <section className="panel results-notice" aria-label="Check incomplete marks">
                <p role="status">Some papers are missing marks. An unmarked answer is not zero.</p>
                <button type="button" className="button" onClick={() => navigate("/issues", {
                  class: doc.cohort_id, run: doc.run_id,
                })}>Grading issues</button>
              </section>
            )}
            {doc.award_warning && (
              <section className="panel results-notice" aria-label="Double-check the grading results">
                <p role="status">{doc.award_warning}</p>
                <button type="button" className="button" onClick={() => navigate("/parked", {
                  class: doc.cohort_id, run: doc.run_id,
                })}>Review parked papers</button>
              </section>
            )}
            {doc.students.length === 0 ? (
              !doc.award_warning && <p className="panel">The run holds no computed grades.</p>
            ) : (
              <>
                {bannerShown && (
                  <FinalGradesBanner
                    doc={doc}
                    onApproveAll={() => openFinalize(doc)}
                    settings={settingsMenu}
                  />
                )}
                {settings !== null && doc.run_id !== null && (
                  <Card
                    title="Grading settings"
                    className="results-settings"
                    actions={<button type="button" className="button" onClick={() => setSettings(null)}>Close</button>}
                  >
                    {settings === "window"
                      ? <ReviewWindow key={`window-${doc.run_id}`} runId={doc.run_id} onDone={read.retry} />
                      : <KeyCorrection key={`key-${doc.run_id}`} doc={doc} onDone={read.retry} />}
                  </Card>
                )}
                <div className="results-tabs">
                <div className="results-toolbar">
                  {tab !== "downloads" && marks}
                  {!bannerShown && settingsMenu}
                </div>
                <Tabs
                  label="Results sections"
                  active={tab}
                  onChange={chooseTab}
                  tabs={[
                    { id: "overview", label: "Overview" },
                    { id: "students", label: "Students", count: doc.students.length },
                    { id: "questions", label: "Questions", count: questions.length },
                    { id: "downloads", label: "Downloads" },
                  ]}
                >
                  {(
                    <div className={`results-overview${tab === "overview" ? "" : " is-hidden"}`}
                      data-width="wide" data-field="results.overview">
                      {doc.run_id !== null && <AgreementBlock runId={doc.run_id} />}
                      <div className="results-tiles">
                        <StatTile label="Class average" value={classAverage(doc.students)} field="results.class_average" />
                        <StatTile label="Pass rate" value={passRate(doc.students)} field="results.pass_rate" />
                        <StatTile
                          label="Flagged"
                          value={flaggedCount}
                          field="results.flagged"
                          sub={flaggedCount > 0 ? (
                            <button type="button" className="button button-small" onClick={() => {
                              setFlagFilter(ANY_FLAG);
                              setTab("students");
                            }}>Show them</button>
                          ) : "Nothing flagged"}
                        />
                        <StatTile
                          label="Time"
                          field="results.time"
                          value={
                            <span className="run-clock">
                              <ElapsedClock
                                startedAt={doc.run?.started_at ?? null}
                                endedAt={doc.run?.ended_at ?? null}
                                state={doc.run?.state ?? null}
                              />
                            </span>
                          }
                          sub={(doc.stage_timings ?? []).length > 0 ? (
                            <ul className="time-taken">
                              {(doc.stage_timings ?? []).map((timing) => (
                                <li key={timing.stage}>
                                  {timing.label}: {durationLabel(timing.seconds)}
                                </li>
                              ))}
                            </ul>
                          ) : undefined}
                        />
                        <StatTile
                          label="Confidence in the grades"
                          field="results.confidence_median"
                          value={middle === null ? "—" : confidenceText(middle)}
                          sub={<ConfidenceDistribution lines={lines} />}
                        />
                      </div>
                      <div className="results-charts">
                        <Card title="Success metrics">
                          <SuccessMetrics doc={doc} />
                        </Card>
                        <Card title="Grades">
                          <GradeDistribution students={doc.students} />
                        </Card>
                      </div>
                    </div>
                  )}
                  {(
                    <div className={`results-students${tab === "students" ? "" : " is-hidden"}`}
                      data-width="wide" data-field="results.students">
                      <StudentFilters
                        doc={doc}
                        search={search}
                        onSearch={setSearch}
                        level={levelFilter}
                        onLevel={setLevelFilter}
                        flag={flagFilter}
                        onFlag={setFlagFilter}
                      />
                      <DataTable
                        key={remount}
                        caption="Every student's grade"
                        columns={columns}
                        rows={shown}
                        rowKey={(s) => s.submission_id}
                        rowClass="result-student"
                        empty="No student matches the search or filters."
                        actions={(s) => (
                          <Menu
                            label={`More actions for ${studentLabel(s, shared)}`}
                            items={[
                              { label: "Change a final grade", onSelect: () => setOpenStudent(s.submission_id) },
                              ...(s.student_ref !== null && doc.run_id !== null ? [{
                                label: "Download report",
                                onSelect: () => startDownload(
                                  exportHref("/api/v1/results/export", {
                                    run_id: doc.run_id ?? "", revision: "1", format: "pdf",
                                    student_ref: s.student_ref ?? "",
                                  }),
                                  `report-${s.student_ref ?? ""}-v1.pdf`),
                              }] : []),
                            ]}
                          />
                        )}
                      />
                      {opened !== null && (
                        <StudentLines
                          key={`${opened.submission_id}-${remount}`}
                          doc={doc}
                          student={opened}
                          shared={shared}
                          onApprove={openApprove}
                          onOverride={afterOverride}
                          onClose={() => setOpenStudent(null)}
                        />
                      )}
                    </div>
                  )}
                  {doc.run_id !== null && (
                    tab === "downloads" ? (
                      <div data-field="results.downloads">
                        <Downloads key={doc.run_id} doc={doc} revision={revision} onRevision={setRevision} />
                      </div>
                    ) : (
                      // Kept out of the DOM while another tab is active: the Downloads panel
                      // renders the same `#export-revision` control as the toolbar, and the
                      // id stays unique (FR-UI-91). The hook still names the view.
                      <span className="visually-hidden" data-field="results.downloads">
                        Downloads: marks, confidence, reports and a backup
                      </span>
                    )
                  )}
                </Tabs>
                </div>
              </>
            )}
            {finalize.pending !== null && (
              <ConfirmDialog
                pending={finalize.pending}
                onClose={finalize.close}
                onDone={finalize.finish}
              />
            )}
            {approve.pending !== null && (
              <ConfirmDialog
                pending={approve.pending}
                onClose={approve.close}
                onDone={approve.finish}
              />
            )}
            {/* FR-UI-51: one line below the content naming what produced these grades. */}
            <GradeFooter runId={doc.run_id} />
          </>
        );
      }}
    </ReadScreen>
  );
}

/** The Students tab's filters, in one toolbar row (FR-UI-91). */
function StudentFilters({ doc, search, onSearch, level, onLevel, flag, onFlag }: {
  doc: ResultsDoc;
  search: string;
  onSearch: (value: string) => void;
  level: string;
  onLevel: (value: string) => void;
  flag: string;
  onFlag: (value: string) => void;
}) {
  return (
    <section className="results-filters" aria-label="Filter the students">
      <label>
        Find a student{" "}
        <input
          type="search"
          name="student-search"
          aria-describedby={formatIdFor("student-search")}
          value={search}
          onChange={(event) => onSearch(event.target.value)}
        />
        <FormatLine id={formatIdFor("student-search")} spec="Part of a student's name" />
      </label>
      <label>
        Score level{" "}
        <select
          name="level-filter"
          aria-describedby={formatIdFor("level-filter")}
          value={level}
          onChange={(event) => onLevel(event.target.value)}
        >
          <option value="">All levels</option>
          {doc.score_levels.map((name) => (
            <option key={name} value={name}>{name}</option>
          ))}
        </select>
        <FormatLine id={formatIdFor("level-filter")} spec="Show only the students at this score level" />
      </label>
      <label>
        Flag{" "}
        <select
          name="flag-filter"
          aria-describedby={formatIdFor("flag-filter")}
          value={flag}
          onChange={(event) => onFlag(event.target.value)}
        >
          <option value="">All</option>
          <option value={ANY_FLAG}>Any flag</option>
          <option value="second_opinion">Second opinion</option>
          <option value="low_confidence">Low confidence</option>
          <option value="not_final">Not final yet</option>
          <option value={COULD_MOVE}>Could move a grade</option>
        </select>
        <FormatLine id={formatIdFor("flag-filter")} spec="Show only the students with this flag" />
      </label>
    </section>
  );
}

/** The grades' state (FR-UI-33): the answers that need a check, named in one sentence
 * with the two ways forward — the review filtered to this run, and approving them all —
 * or the state once every grade is final, including the open review window's automatic
 * date. The served count names the answers; the screen never recounts. */
function FinalGradesBanner({ doc, onApproveAll, settings }: {
  doc: ResultsDoc;
  onApproveAll: () => void;
  /** The ⋯ "Grading settings" menu (the Review window, the key correction). */
  settings: ReactNode;
}) {
  const navigate = useNavigate();
  const not_final = doc.not_final_questions ?? 0;
  const window_ends = doc.review_window_ends ?? null;
  return (
    <div className="outcome-banner outcome-done results-banner" role="region" aria-label="The grades' state">
      <p className="action-outcome">
        {not_final > 0 ? (
          <>
            <strong className="outcome-what">
              {not_final} answers need your check before the grades are final.
            </strong>{" "}
            <button
              type="button"
              className="button"
              onClick={() => navigate("/review")}
            >
              Check answers
            </button>{" "}
            <button type="button" className="button button-primary" onClick={onApproveAll}>
              Approve all grades
            </button>
          </>
        ) : window_ends !== null ? (
          <>
            <strong className="outcome-what">
              Grades become final automatically on {window_ends}, when the review window ends.
            </strong>
          </>
        ) : (
          <>
            <CircleCheck size={18} aria-hidden="true" />
            <strong className="outcome-what">All grades are final.</strong>
          </>
        )}{" "}
        {/* FR-UI-49: a few whole grades read end to end, offered here as from Monitor. */}
        <button type="button" className="button" onClick={() => navigate(WHOLE_GRADE_ROUTE)}>
          Whole-grade sample
        </button>{" "}
        {/* Export is a Results control, not a stage: the merged stage ends here. */}
        <button
          type="button"
          className="button"
          onClick={() => navigate("/results?tab=downloads")}
        >
          Export the results
        </button>{" "}
        {settings}
      </p>
    </div>
  );
}

/** A same-origin download link for one export read (FR-CONSOLE-44/58/59): the console
 * answers the file's bytes, and the browser saves them under the name given here. */
function exportHref(path: string, params: Record<string, string>): string {
  return `${path}?${new URLSearchParams(params).toString()}`;
}

/**
 * The marks version and the CSV link (FR-UI-91, kept names): `#export-revision` is a select of
 * the versions the read serves; 1 is every student's marks as first given, a later version
 * holds only the students whose final mark was changed that many times. The pair shows in the
 * toolbar on every tab, and inside the Downloads tab's Marks group on that tab — one place at
 * a time, so the id and the link stay unique.
 */
function MarksQuick({ doc, revision, onRevision, children }: {
  doc: ResultsDoc;
  revision: string;
  onRevision: (value: string) => void;
  children?: ReactNode;
}) {
  const runId = doc.run_id ?? "";
  const versions = doc.export_revisions && doc.export_revisions.length > 0 ? doc.export_revisions : [1];
  const rev = versions.map(String).includes(revision) ? revision : String(versions[0]);
  return (
    <div className="marks-quick">
      <label className="marks-version">
        Marks version{" "}
        <select
          id="export-revision"
          aria-label="Marks version"
          aria-describedby={formatIdFor("export-revision")}
          value={rev}
          onChange={(event) => onRevision(event.target.value)}
        >
          {versions.map((version) => (
            <option key={version} value={String(version)}>
              {version === 1 ? "1 — as first given" : `${version} — change ${version - 1}`}
            </option>
          ))}
        </select>
      </label>
      {children}
      <a
        className="button button-primary"
        aria-describedby="csv-words"
        href={exportHref("/api/v1/results/export", {
          run_id: runId, revision: rev, format: "csv",
        })}
        download={`marks-${runId}-v${rev}.csv`}
      >
        Marks file (CSV)
      </a>
      <span className="marks-hints">
        <FormatLine id={formatIdFor("export-revision")} spec={FORMAT_CHOOSE_ONE} />{" "}
        <FormatLine id="csv-words" spec="Comma-separated values, for any spreadsheet program" />
      </span>
    </div>
  );
}

/**
 * The Downloads tab (FR-UI-91): grouped by Marks (Excel, CSV), Confidence (CSV), Reports (one
 * student's report), Test (the test on screen and as a PDF) and Backup. The marks version is
 * `#export-revision`, a select of the versions the read serves.
 */
function Downloads({ doc, revision, onRevision }: {
  doc: ResultsDoc;
  revision: string;
  onRevision: (value: string) => void;
}) {
  const runId = doc.run_id ?? "";
  const navigate = useNavigate();
  const shared = sharedNames(doc.students);
  const named = doc.students
    .filter((s) => s.student_ref !== null)
    .sort((a, b) => studentLabel(a, shared).localeCompare(studentLabel(b, shared), undefined, {
      sensitivity: "base",
    }));
  const firstRef = named[0]?.student_ref ?? "";
  const [student, setStudent] = useState(firstRef);
  const versions = doc.export_revisions && doc.export_revisions.length > 0 ? doc.export_revisions : [1];
  const rev = versions.map(String).includes(revision) ? revision : String(versions[0]);
  const version = doc.package_version_id ?? "";
  return (
    <section className="downloads" aria-label="Download the results" data-width="default">
      <h2 className="visually-hidden">Download the results</h2>
      <Card title="Marks">
        <MarksQuick doc={doc} revision={revision} onRevision={onRevision}>
          <a
            className="button"
            href={exportHref("/api/v1/results/workbook", { run_id: runId, revision: rev })}
            download={`marks-${runId}-v${rev}.xlsx`}
          >
            Marks spreadsheet (Excel)
          </a>
        </MarksQuick>

      </Card>
      <Card title="Confidence">
        {/* FR-GRADE-26: one row per student and grading point, with each confidence. */}
        <a
          className="button"
          aria-describedby="csv-words"
          href={exportHref("/api/v1/results/export", { run_id: runId, format: "confidence_csv" })}
          download={`grades-with-confidence-${runId}.csv`}
        >
          Grades with confidence (CSV)
        </a>
      </Card>
      <Card title="Reports">
        <div className="download-row">
          <label htmlFor="export-student">Student for the report</label>
          <select
            id="export-student"
            aria-describedby={formatIdFor("export-student")}
            value={student}
            onChange={(event) => setStudent(event.target.value)}
          >
            {named.map((s) => (
              <option key={s.submission_id} value={s.student_ref ?? ""}>
                {studentLabel(s, shared)}
              </option>
            ))}
          </select>
          <FormatLine id={formatIdFor("export-student")} spec="Choose the student whose report to download" />
          <a
            className="button"
            href={exportHref("/api/v1/results/export", {
              run_id: runId, revision: rev, format: "pdf", student_ref: student,
            })}
            download={`report-${student}-v${rev}.pdf`}
          >
            The chosen student&apos;s report (PDF)
          </a>
        </div>
      </Card>
      {version !== "" && (
        <>
          <Card title="Test">
            {/* FR-UI-61: the same test, readable on screen, before or after a download. */}
            <a
              className="button"
              href={`#/package/view?package_version=${encodeURIComponent(version)}`}
              onClick={(event) => {
                event.preventDefault();
                navigate(`/package/view?package_version=${encodeURIComponent(version)}`);
              }}
            >
              The test and its rubrics
            </a>{" "}
            <a
              className="button"
              href={exportHref("/api/v1/packages/readable", { package_version: version })}
              download={`test-${version}.pdf`}
            >
              The test and its grading guide (PDF)
            </a>
          </Card>
          <Card title="Backup">
            <a
              className="button"
              href={exportHref("/api/v1/packages/readable", {
                package_version: version, format: "aehpkg",
              })}
              download={`test-${version}.aehpkg`}
            >
              Backup of the test
            </a>
          </Card>
        </>
      )}
    </section>
  );
}

/**
 * The answer-key correction (FR-CONSOLE-30): a multiple-choice key found wrong after the run
 * is corrected here, and M-PKG, M-DET and M-GRADE re-derive that question's marks for the
 * class — the console's "correct an answer key after a run" control, behind its confirmation.
 */
function KeyCorrection({ doc, onDone }: { doc: ResultsDoc; onDone: () => void }) {
  const keys = doc.answer_keys ?? [];
  const [criterion, setCriterion] = useState(keys[0]?.criterion_id ?? "");
  const chosen = keys.find((k) => k.criterion_id === criterion) ?? null;
  const [letter, setLetter] = useState("");
  const action = useActionState(onDone);
  if (keys.length === 0 || doc.run_id === null) return null;
  return (
    <section className="panel" aria-label="Correct an answer key">
      <h2>Correct an answer key</h2>
      <p className="step-note">
        If a multiple-choice answer key was wrong, choose the question and the right answer.
        That question's marks are worked out again for the whole class.
      </p>
      <div className="settings-form">
        <div className="settings-row">
          <label htmlFor="key-question">Question</label>
          <select
            id="key-question"
            aria-describedby={formatIdFor("key-question")}
            value={criterion}
            onChange={(event) => {
              setCriterion(event.target.value);
              setLetter("");
            }}
          >
            {keys.map((k) => (
              <option key={k.criterion_id} value={k.criterion_id}>
                {k.label} (key now: {k.key.join(", ") || "none"})
              </option>
            ))}
          </select>
          <FormatLine id={formatIdFor("key-question")} spec="Choose the question whose key was wrong" />
        </div>
        <div className="settings-row">
          <label htmlFor="key-answer">Right answer</label>
          <select
            id="key-answer"
            aria-describedby={formatIdFor("key-answer")}
            value={letter}
            onChange={(event) => setLetter(event.target.value)}
          >
            <option value="">Choose…</option>
            {(chosen?.options ?? []).map((option) => (
              <option key={option.option_id} value={option.option_id}>
                {option.option_id}
                {option.label !== "" ? ` — ${option.label}` : ""}
              </option>
            ))}
          </select>
          <FormatLine id={formatIdFor("key-answer")} spec={FORMAT_CHOOSE_ONE} />
        </div>
        <div className="settings-actions">
          <button
            type="button"
            className="button"
            disabled={letter === "" || chosen === null || chosen.key.join(",") === letter}
            onClick={() =>
              action.open({
                title: "Correct this answer key",
                description:
                  `The key for ${chosen?.label ?? criterion} becomes ${letter}. Every ` +
                  "student's mark on it is worked out again, and the change is recorded.",
                confirm: "Correct the key",
                action: "correct an answer key after a run",
                body: { run_id: doc.run_id, criterion_id: criterion, answer_key: [letter] },
                said: `The key is corrected, and the marks for ${chosen?.label ?? "that question"} are worked out again.`,
              })
            }
          >
            Correct the key
          </button>
        </div>
      </div>
      {action.pending !== null && (
        <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
      )}
    </section>
  );
}

/**
 * The review window (FR-CONSOLE-22): how many hours the grades stay open for review before
 * finalizing settles them — the "set review window" control, behind its confirmation.
 */
/** The review window's hours, as the form checks them (four digits, as the server takes). */
const REVIEW_HOURS: FieldSpec = { kind: "whole_number", min: 0, max: 9999 };

function ReviewWindow({ runId, onDone }: { runId: string; onDone: () => void }) {
  const [hours, setHours] = useState("");
  const action = useActionState(onDone);
  const hoursError = checkField(REVIEW_HOURS, hours);
  const valid = hoursError === null && hours.trim() !== "";
  return (
    <section className="panel" aria-label="Review window">
      <h2>Review window</h2>
      <p className="step-note">
        Keep the grades open for review for a number of hours before they become final (0
        means they become final as soon as you approve them).
      </p>
      <div className="settings-form">
        <div className="settings-row">
          <label htmlFor="review-hours">Hours</label>
          <input
            id="review-hours"
            aria-describedby={describedBy("review-hours", hoursError)}
            aria-invalid={hoursError !== null || undefined}
            placeholder="e.g. 24"
            value={hours}
            onChange={(event) => setHours(event.target.value)}
          />
          <FormatLine id={formatIdFor("review-hours")} spec={REVIEW_HOURS} />
          <FieldError id={errorIdFor("review-hours")} error={hoursError} />
        </div>
        <div className="settings-actions">
          <button
            type="button"
            className="button"
            disabled={!valid}
            onClick={() =>
              action.open({
                title: "Set the review window",
                description: `The grades stay open for review for ${plural(Number(hours), "hour")} before they become final.`,
                confirm: "Set it",
                action: "set review window",
                body: { run_id: runId, review_window_hours: Number(hours) },
                said: `The grades stay open for review for ${plural(Number(hours), "hour")}.`,
              })
            }
          >
            Set the review window
          </button>
          <DisabledReason
            reason={
              hoursError !== null ? fixFieldFirst("Hours")
                : hours.trim() === "" ? "Fill in “Hours” first." : null
            }
          />
        </div>
      </div>
      {action.pending !== null && (
        <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
      )}
    </section>
  );
}
