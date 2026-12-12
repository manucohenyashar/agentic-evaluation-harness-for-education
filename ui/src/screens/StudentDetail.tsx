import { Fragment, useMemo, useState } from "react";
import { TriangleAlert } from "lucide-react";
import type {
  ConfidenceBasis,
  CriterionDetail,
  ResultsScreen,
  StudentDetail as DetailDoc,
  TestRubric,
  TestRubricsDoc,
} from "../api";
import { GradeFooter } from "../components/GradeFooter";
import { HeldBack } from "../components/HeldBack";
import { rangeText, scoreText, uncheckedCount } from "../gradeRange";
import { ReadScreen } from "../components/ReadScreen";
import { OverrideForm, type OverrideChange } from "../components/Override";
import {
  Avatar,
  ConfidenceMeter,
  ConfidenceText,
  StatusPill,
} from "../components/ui";
import { useToast } from "../state/StateDisplay";
import { NOT_FINAL_REASON_TEXT } from "../wizard/vocabulary";
import { useNavigate } from "../navigate";
import { flagLabel, flagTone, scoreStateLabel } from "../state/model";
import { useScreenRead } from "../useScreenRead";
import { sharedNames, studentLabel, studentName } from "../studentNames";
import { useRunParams, useSelection } from "../selection";
import "../styles/screens/student-detail.css";

/**
 * One student's page (FR-UI-92, rebuild plan WP-13): the profile header — avatar, name, the
 * big total, the package's grade pill, the final/provisional pill and the student's lowest
 * confidence — with the Results breadcrumb and ◀/▶ for the previous and next student in the
 * Results order. Below it, a two-pane detail: the paper's feedback and one card per grading
 * point, beside the words the graders quoted from the paper.
 *
 * Each grading point reads in the order the design sets: "Your rubric, <level>: <descriptor>"
 * from the teacher's own rubric, the evidence quote (one marker, never a bullet plus a rule),
 * each grader's level and its own confidence, then the final level with the final
 * `ConfidenceMeter` and its "Based on: …" line (FR-UI-93/94). The confidence band is always
 * the served `confidence_band`; this screen holds no threshold.
 *
 * FR-UI-48 (inv. 10): the words come before the mark — the whole-paper feedback above every
 * card, each question's sentence above its lines, and inside a card the rubric and quotes
 * before the final level. The override ("Change the grade") rides the console's one amend
 * path, and the engineering trail stays behind Details. `<unresolved>` reader markup renders
 * as an "unclear word" token, never as a raw tag (VI-131). The R66 `.grade-footer` is the
 * last child of the content.
 */

/** The teacher's own rubric levels, keyed by criterion, from the loaded test (FR-UI-92). */
function rubricIndex(doc: TestRubricsDoc | null): {
  lines: Map<string, TestRubric>;
  prompts: Map<string, string>;
} {
  const lines = new Map<string, TestRubric>();
  const prompts = new Map<string, string>();
  for (const question of doc?.questions ?? []) {
    const prompt = question.text.trim();
    if (prompt !== "") prompts.set(question.question_id, prompt);
    for (const line of question.rubrics) lines.set(line.criterion_id, line);
  }
  return { lines, prompts };
}

/** The descriptor the package declares for the level this line reached, or "". */
function levelDescriptor(line: TestRubric | undefined, level: string): string {
  return line?.score_levels.find((entry) => entry.name === level)?.descriptor ?? "";
}

/** The line's position on the package's own level scale, as an `lv*` chip index. */
function levelIndex(criterion: CriterionDetail, line: TestRubric | undefined): number {
  const names = criterion.levels.length > 0
    ? criterion.levels
    : (line?.score_levels.map((entry) => entry.name) ?? []);
  const at = names.indexOf(criterion.criterion_band);
  return at < 0 ? 0 : Math.min(at, 3);
}

/**
 * "Based on: …" (FR-UI-94), built from FR-CONSOLE-107's served signals in the order the
 * design words them. The screen formats these fields; it never recomputes a confidence and
 * never holds a band threshold.
 */
function basisSentence(basis: ConfidenceBasis): string {
  const parts: string[] = [];
  if (basis.graders_total > 0) {
    parts.push(`graders agreed ${basis.graders_agreed} of ${basis.graders_total}`);
  }
  const low = basis.grader_confidence_min;
  const high = basis.grader_confidence_max;
  if (low != null && high != null) {
    const lowPct = Math.round(low * 100);
    const highPct = Math.round(high * 100);
    parts.push(lowPct === highPct
      ? `their own confidence ${highPct}%`
      : `their own confidence ${lowPct}–${highPct}%`);
  }
  parts.push(basis.evidence_quoted ? "evidence quoted" : "no evidence quoted");
  if (basis.reading_confidence != null) {
    parts.push(`handwriting read ${Math.round(basis.reading_confidence * 100)}%`);
  }
  for (const cap of basis.caps_fired ?? []) parts.push(cap);
  return parts.join(" · ");
}

/** The quote's reader markup as an "unclear word" token — a dotted word with a tooltip, never
 * the raw `<unresolved>` tag (VI-131, N9). */
function QuoteText({ text }: { text: string }) {
  const pieces = text.split(/(<unresolved>[\s\S]*?<\/unresolved>)/g);
  return (
    <>
      {pieces.map((piece, index) => {
        const marked = /^<unresolved>([\s\S]*?)<\/unresolved>$/.exec(piece);
        return marked === null ? (
          // A malformed or unmatched tag still never reaches the teacher raw (VI-131).
          <Fragment key={index}>{piece.replace(/<\/?unresolved>/g, "")}</Fragment>
        ) : (
          <span
            key={index}
            className="unclear"
            title="Unclear word — the reader was not sure of this word"
          >
            {marked[1]}
          </span>
        );
      })}
    </>
  );
}

/** The question's score bar in the `lv*` scale (FR-UI-92): fill against the question's max. */
function ScoreBar({ awarded, max }: { awarded: number | null; max: number }) {
  const share = awarded === null || max <= 0
    ? 0
    : Math.min(100, Math.max(0, (awarded / max) * 100));
  return (
    <span className="score-bar" role="img" aria-label={`${scoreText(awarded ?? 0)} of ${scoreText(max)} points`}>
      <span className="score-bar-fill" style={{ width: `${share}%` }} />
    </span>
  );
}

/** The student's lowest final confidence among the lines the teacher may see. */
function lowestConfidence(criteria: CriterionDetail[]): CriterionDetail | null {
  let lowest: CriterionDetail | null = null;
  for (const criterion of criteria) {
    if (criterion.hidden_until_blind === true || criterion.confidence == null) continue;
    if (lowest === null || criterion.confidence < (lowest.confidence ?? 1)) lowest = criterion;
  }
  return lowest;
}

/**
 * A question's own final confidence, with the band of the weakest line it is taken from
 * (the read serves the minimum; its band is the served band, never recomputed here).
 */
function questionBand(doc: DetailDoc, questionId: string): "high" | "medium" | "low" | null {
  const lines = doc.criteria.filter(
    (criterion) => criterion.question_id === questionId
      && criterion.hidden_until_blind !== true
      && criterion.confidence != null
      && criterion.confidence_band != null,
  );
  if (lines.length === 0) return null;
  const weakest = lines.reduce((left, right) =>
    (right.confidence ?? 1) < (left.confidence ?? 1) ? right : left);
  return weakest.confidence_band ?? null;
}

/** The package's own grade name, toned by whether it is the below-pass kind. */
function gradeTone(grade: string | null | undefined): "success" | "warning" | "neutral" {
  const text = (grade ?? "").trim().toLowerCase();
  if (text === "") return "neutral";
  return /fail|not yet|below/.test(text) ? "warning" : "success";
}

/** One grading point's card: the rubric level in the teacher's words, the quote, each
 * grader's level and confidence, then the final level, its meter and its basis. */
function CriterionCard({ criterion, final, line, submissionId, runId, afterOverride }: {
  criterion: CriterionDetail;
  final: boolean;
  line: TestRubric | undefined;
  submissionId: string;
  runId: string | null;
  afterOverride: (_text: string, changes: OverrideChange[], final: boolean) => void;
}) {
  if (criterion.hidden_until_blind === true) {
    // FR-UI-42: a drawn line while the blind sample is open — nothing the system decided
    // about it, only why it is hidden and the way to the sample.
    return (
      <li className="criterion-card">
        <div className="criterion-head">
          <strong>{criterion.label}</strong>
          <HeldBack />
        </div>
      </li>
    );
  }
  const descriptor = levelDescriptor(line, criterion.criterion_band);
  const quotes = criterion.graders
    .flatMap((grader) => grader.cited)
    .filter((quote, index, all) => all.indexOf(quote) === index)
    .slice(0, 4);
  const basis = criterion.confidence != null && criterion.confidence_basis != null
    ? basisSentence(criterion.confidence_basis)
    : "";
  return (
    <li className="criterion-card">
      <div className="criterion-head">
        <strong>{criterion.label}</strong>
        {criterion.flag !== null && (
          <span className={`badge badge-${flagTone(criterion.flag)}`}>
            <TriangleAlert aria-hidden="true" size={14} />
            <span> {flagLabel(criterion.flag)}</span>
          </span>
        )}
        <span className={`lv-chip lv-chip-${levelIndex(criterion, line)}`}>
          {criterion.criterion_band}
        </span>
      </div>
      <p className="rubric-line">
        <span className="rubric-owner">Your rubric, {criterion.criterion_band}</span>
        {descriptor !== "" && <span className="rubric-descriptor">: {descriptor}</span>}
      </p>
      <p className="criterion-state">
        {scoreStateLabel(criterion.state, criterion.routing)}
      </p>
      {criterion.awaiting_more_judges === true && (
        <p className="criterion-why">
          More AI judges are already reviewing this grading point; it will settle when
          they answer.
        </p>
      )}
      {criterion.state_reason !== "" && (
        <p className="criterion-why">{criterion.state_reason}</p>
      )}
      {quotes.length > 0 && (
        <div className="evidence">
          {quotes.map((quote, index) => (
            <blockquote key={index}>“<QuoteText text={quote} />”</blockquote>
          ))}
        </div>
      )}
      {criterion.graders.length > 0 && (
        <ul className="grader-strip" aria-label="Each grader">
          {criterion.graders.map((grader, index) => (
            <li key={`${grader.grader}-${index}`} data-grader={grader.grader}
              data-grader-level={grader.score_level ?? ""}>
              <strong>{grader.grader}</strong>
              <span>{grader.score_level ?? "no level"}</span>
              <ConfidenceText value={grader.confidence} />
            </li>
          ))}
        </ul>
      )}
      {/* FR-UI-93/94: the final level and its meter sit together; the FR-UI-101 hook is on
          the element holding both, so the confidence census can pair them. */}
      <div className="criterion-final" data-final-level={criterion.criterion_band}>
        <span className="criterion-final-label">Final</span>
        <strong className="criterion-final-level">{criterion.criterion_band}</strong>
        <ConfidenceMeter
          value={criterion.confidence ?? null}
          band={criterion.confidence_band ?? null}
          label="Final confidence"
        />
      </div>
      {basis !== "" && <p className="conf-basis">Based on: {basis}</p>}
      {criterion.teacher_action != null && (
        <p className="criterion-confirmed">
          <StatusPill tone="success"
            label={criterion.teacher_action === "changed" ? "Changed by you" : "Confirmed by you"} />
          {criterion.confidence_before_review != null && (
            <span className="criterion-confirmed-before">
              The AI's figure before your decision:{" "}
              <ConfidenceText value={criterion.confidence_before_review} />
            </span>
          )}
        </p>
      )}
      {/* The band beside the one control that changes it (FR-CONSOLE-20 inv. 16). */}
      <div className="band-control" data-band-control="">
        <span>Level: </span>
        <span className="band-value">{criterion.criterion_band}</span>
        {criterion.stored_band !== criterion.criterion_band && (
          <span className="band-note">
            {" "}(amended from {criterion.stored_band})
          </span>
        )}
        <OverrideForm
          criteria={[{
            criterion_id: criterion.criterion_id,
            label: criterion.label,
            criterion_band: criterion.criterion_band,
            levels: criterion.levels.length > 0
              ? criterion.levels
              : [criterion.criterion_band],
          }]}
          final={final}
          submissionId={submissionId}
          runId={runId}
          label="Change the grade"
          onDone={afterOverride}
        />
      </div>
      {/* The criterion's own grading trail, behind Details: each grader's level, confidence
          and whether it counted, so the teacher sees the source of the doubt. The inline
          strip above carries the readable confidence; this keeps the full record. */}
      <details className="detail-expander">
        <summary>Details</summary>
        <div className="detail-body">
          <h3>The graders' trail</h3>
          {criterion.graders.length === 0 ? (
            <p>No grader verdict is recorded for this grading point.</p>
          ) : (
            <ul className="grader-list">
              {criterion.graders.map((grader, index) => (
                <li key={`${grader.grader}-${index}`}>
                  <strong>{grader.grader}</strong>
                  {grader.score_level === null
                    ? " suggested no level."
                    : ` suggested ${grader.score_level}.`}{" "}
                  {grader.confidence === null
                    ? "Its confidence was not recorded."
                    : `Its confidence was ${Math.round(grader.confidence * 100)}%.`}{" "}
                  {grader.counted ? "This counted." : "This did not count."}
                  {grader.note !== "" && <> {grader.note}</>}
                  {grader.cited.length > 0 && (
                    <div className="evidence">
                      {grader.cited.map((quote, quoteIndex) => (
                        <blockquote key={quoteIndex}>“<QuoteText text={quote} />”</blockquote>
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="log-note">
            Confidence here is each grader's own figure. The confidence on the card above is
            the combined result, and differs from them.
          </p>
        </div>
      </details>
    </li>
  );
}

export function StudentDetail({ submissionId }: { submissionId: string }) {
  const navigate = useNavigate();
  const runParams = useRunParams();
  const selection = useSelection();
  const read = useScreenRead<DetailDoc>(
    "/api/v1/results/student-detail",
    { submission_id: submissionId, ...(runParams ?? {}) },
  );
  // The Results order, for the previous/next student links (FR-UI-92, VI-202). A failed
  // read leaves them out; the student's own page still renders.
  const roster = useScreenRead<ResultsScreen>("/api/v1/results/screen", runParams);
  // The teacher's own rubric, for "Your rubric, <level>: <descriptor>" (FR-UI-92).
  const rubric = useScreenRead<TestRubricsDoc>(
    selection.packageId === null ? null : "/api/v1/packages/test",
    selection.packageId === null ? undefined : { package: selection.packageId },
  );
  const raiseToast = useToast();
  const [remount, setRemount] = useState(0);
  const rubricDoc = rubric.data;
  const index = useMemo(() => rubricIndex(rubricDoc), [rubricDoc]);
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

  return (
    <ReadScreen title="Student" read={read}>
      {(doc) => {
        // FR-UI-48: each question's sentence sits above its own lines; the whole-paper
        // narrative, and any question sentence the paper's questions do not place, above all.
        const questionIds = new Set((doc.questions ?? []).map((question) => question.question_id));
        const questionNarrative = (questionId: string) => doc.narrative.filter(
          (row) => row.level === "l1_question" && row.question_id === questionId);
        const topNarrative = doc.narrative.filter(
          (row) => row.level !== "l1_question" || !questionIds.has(row.question_id));
        const name = studentName(doc);
        const lowest = lowestConfidence(doc.criteria);
        const unchecked = uncheckedCount(doc.criteria);
        const gradeRange = rangeText(doc, unchecked, doc.total_max);
        const inReview = doc.criteria.filter(
          (criterion) => criterion.hidden_until_blind !== true
            && (criterion.state !== "final" || criterion.routing === "queued"),
        ).length;
        const provisional = doc.state !== "final" || inReview > 0;
        // The Results order: the same label sort the Students table opens on.
        const rosterStudents = roster.data?.students ?? [];
        const shared = sharedNames(rosterStudents);
        const ordered = [...rosterStudents].sort(
          (left, right) => studentLabel(left, shared).localeCompare(studentLabel(right, shared)),
        );
        const at = ordered.findIndex((student) => student.submission_id === doc.submission_id);
        const previous = at > 0 ? ordered[at - 1] : undefined;
        const next = at >= 0 && at < ordered.length - 1 ? ordered[at + 1] : undefined;
        const total = doc.hidden_until_blind === true ? null : (doc.total_points ?? doc.total);
        const reportHref = doc.student_ref !== null && doc.run_id !== null
          ? `/api/v1/results/export?${new URLSearchParams({
            run_id: doc.run_id,
            revision: "1",
            format: "pdf",
            student_ref: doc.student_ref,
          }).toString()}`
          : null;
        const criterionCard = (criterion: CriterionDetail) => (
          <CriterionCard
            key={criterion.criterion_id}
            criterion={criterion}
            final={doc.state === "final"}
            line={index.lines.get(criterion.criterion_id)}
            submissionId={doc.submission_id}
            runId={doc.run_id}
            afterOverride={afterOverride}
          />
        );
        return (
        <>
          <header className="student-header">
            <Avatar name={name} size="lg" />
            <div className="student-identity">
              <p className="student-name">{name}</p>
              <div className="student-badges">
                {doc.grade != null && doc.grade !== "" && (
                  <StatusPill tone={gradeTone(doc.grade)} label={doc.grade} />
                )}
                <StatusPill
                  tone={provisional ? "warning" : "success"}
                  label={provisional
                    ? `Provisional${inReview > 0 ? ` · ${inReview} in review` : ""}`
                    : "Final"}
                />
              </div>
            </div>
            <div className="student-confidence">
              <span className="student-confidence-label">Lowest confidence</span>
              <ConfidenceMeter
                value={lowest?.confidence ?? null}
                band={lowest?.confidence_band ?? null}
                label="Lowest confidence"
              />
            </div>
            <div className="student-total">
              <span className="student-total-value">
                {total === null ? "—" : scoreText(total)}
              </span>
              {doc.total_max != null && doc.total_max > 0 && (
                <span className="student-total-max">/ {scoreText(doc.total_max)}</span>
              )}
            </div>
            <div className="student-nav">
              {previous === undefined ? (
                <span className="student-nav-button student-nav-off" aria-disabled="true">←</span>
              ) : (
                <a
                  className="student-nav-button"
                  aria-label="Previous student"
                  href={`#/results/students/${previous.submission_id}`}
                  onClick={(event) => {
                    event.preventDefault();
                    navigate(`/results/students/${previous.submission_id}`);
                  }}
                >
                  ←
                </a>
              )}
              {next === undefined ? (
                <span className="student-nav-button student-nav-off" aria-disabled="true">→</span>
              ) : (
                <a
                  className="student-nav-button"
                  aria-label="Next student"
                  href={`#/results/students/${next.submission_id}`}
                  onClick={(event) => {
                    event.preventDefault();
                    navigate(`/results/students/${next.submission_id}`);
                  }}
                >
                  →
                </a>
              )}
              {reportHref !== null && (
                <a
                  className="button button-secondary button-sm"
                  href={reportHref}
                  download={`report-${doc.student_ref ?? ""}-v1.pdf`}
                >
                  Report
                </a>
              )}
            </div>
          </header>
          {doc.hidden_until_blind === true ? (
            <p className="hub-state">
              {name} — total: <HeldBack />
            </p>
          ) : gradeRange !== null ? (
            // FR-UI-50: a grade unreviewed lines could move reads as its range.
            <p className="hub-state grade-range" data-grade-range="">
              Total grade {gradeRange}.
            </p>
          ) : null}
          <div className="student-layout">
            <div className="student-main">
              {/* FR-UI-48 (inv. 10): the feedback first — the whole-paper narrative above the
                  per-line cards, each question's own sentence above its lines. */}
              <section className="narrative">
                <h2>Feedback</h2>
                {topNarrative.length === 0 ? (
                  <p className="panel">The run holds no narrative for this student.</p>
                ) : (
                  <ul className="rows-list">
                    {topNarrative.map((row) => (
                      <li key={`${row.level}-${row.question_id}`}>
                        {row.level !== "l2_test" && (
                          <span className="step-note">{row.question_id}</span>
                        )}
                        <p className="narrative-text student-feedback">
                          {row.hidden_until_blind === true ? <HeldBack link={false} /> : row.text}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              <section className="drilldown">
                <h2>Grades and justifications</h2>
                {doc.criteria.length === 0 ? (
                  <p className="panel">The run holds no grading points for this paper.</p>
                ) : (
                  <div className="student-criteria" data-field="student.criteria" key={remount}>
                    {(doc.questions ?? []).map((question) => {
                      const hidden = question.hidden_until_blind === true;
                      const prompt = index.prompts.get(question.question_id) ?? "";
                      return (
                        <div key={question.question_id} className="question-group">
                          <div className="question-card">
                            <div className="question-head">
                              <h3>
                                {hidden ? (
                                  <>
                                    {question.label} — <HeldBack link={false} />
                                  </>
                                ) : (
                                  <>
                                    {question.label} — {question.points_awarded ?? "—"} /{" "}
                                    {question.points_max}
                                  </>
                                )}
                              </h3>
                              {question.state === "not_final"
                                && question.not_final_reason !== null && (
                                <span
                                  className="badge badge-warning"
                                  title={NOT_FINAL_REASON_TEXT[question.not_final_reason] ??
                                    "Please check this answer."}
                                >
                                  <TriangleAlert aria-hidden="true" size={12} />
                                  <span> Check</span>
                                </span>
                              )}
                              {!hidden && (
                                <div className="question-figures">
                                  <ConfidenceMeter
                                    value={question.confidence ?? null}
                                    band={questionBand(doc, question.question_id)}
                                    label="Question confidence"
                                  />
                                  <ScoreBar
                                    awarded={question.points_awarded}
                                    max={question.points_max}
                                  />
                                </div>
                              )}
                            </div>
                            {!hidden && prompt !== "" && (
                              <p className="question-prompt">{prompt}</p>
                            )}
                            {questionNarrative(question.question_id).map((row) => (
                              <p
                                key={`${row.level}-${row.question_id}`}
                                className="narrative-text student-feedback"
                              >
                                {row.hidden_until_blind === true
                                  ? <HeldBack link={false} />
                                  : row.text}
                              </p>
                            ))}
                            <ul className="criterion-cards">
                              {doc.criteria
                                .filter((criterion) =>
                                  criterion.question_id === question.question_id)
                                .map(criterionCard)}
                            </ul>
                            <div className="question-foot">
                              <a
                                href="#/logs?tab=ai-calls"
                                className="tertiary-link stage-action"
                                onClick={(event) => {
                                  event.preventDefault();
                                  // The AI-call log for exactly this student, question and run
                                  // (FR-UI-35) — the same view, whatever kind of class, with no
                                  // consent filter and no extra confirmation.
                                  navigate(
                                    `/logs?tab=ai-calls&student=${
                                      encodeURIComponent(doc.student_ref ?? "")
                                    }&question=${encodeURIComponent(question.question_id)}`,
                                    { run: doc.run_id },
                                  );
                                }}
                              >
                                How was this graded?
                              </a>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                    <ul className="criterion-cards">
                      {doc.criteria
                        .filter((criterion) =>
                          !(doc.questions ?? []).some(
                            (question) => question.question_id === criterion.question_id))
                        .map(criterionCard)}
                    </ul>
                  </div>
                )}
              </section>
              {doc.amendments.length > 0 && (
                <section className="amendment-history">
                  <h2>Grade history</h2>
                  <ul>
                    {doc.amendments.map((entry, entryIndex) => (
                      <li key={entryIndex}>
                        Final grade changed from '{entry.from_band}' to '{entry.to_band}' — reason
                        recorded{entry.actor !== "" ? ` by ${entry.actor}` : ""}
                        {entry.reason !== "" ? ` (“${entry.reason}”)` : ""}; the original grade is
                        kept in the history.
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </div>
            <aside className="paper-pane" aria-label="The paper's words">
              <div className="paper-sheet">
                <h2 className="paper-title">The paper's words</h2>
                {(doc.questions ?? []).map((question) => {
                  const quotes = doc.criteria
                    .filter((criterion) => criterion.question_id === question.question_id)
                    .flatMap((criterion) => criterion.graders)
                    .flatMap((grader) => grader.cited)
                    .filter((quote, quoteIndex, all) => all.indexOf(quote) === quoteIndex)
                    .slice(0, 4);
                  return (
                    <section key={question.question_id} className="paper-question">
                      <p className="paper-question-label">{question.label}</p>
                      {question.hidden_until_blind === true ? (
                        <p className="paper-note"><HeldBack link={false} /></p>
                      ) : quotes.length === 0 ? (
                        <p className="paper-note">No words were quoted for this question.</p>
                      ) : (
                        quotes.map((quote, quoteIndex) => (
                          <blockquote key={quoteIndex} className="paper-quote">
                            “<QuoteText text={quote} />”
                          </blockquote>
                        ))
                      )}
                    </section>
                  );
                })}
                <p className="paper-caption">
                  Quoted from the paper. Each grader's words are shown beside the mark they
                  support.
                </p>
              </div>
            </aside>
          </div>
          {/* FR-UI-51: one line below the content naming what produced this grade. It stays
              the last child of the content (TC-UI-50). */}
          <GradeFooter runId={doc.run_id} />
        </>
        );
      }}
    </ReadScreen>
  );
}
