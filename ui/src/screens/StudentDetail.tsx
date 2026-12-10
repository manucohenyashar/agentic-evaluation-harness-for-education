import { useState } from "react";
import { TriangleAlert } from "lucide-react";
import type { CriterionDetail, StudentDetail as DetailDoc } from "../api";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { GradeFooter } from "../components/GradeFooter";
import { HeldBack } from "../components/HeldBack";
import { percentText, rangeText, uncheckedCount } from "../gradeRange";
import { ReadScreen } from "../components/ReadScreen";
import { OverrideForm, type OverrideChange } from "../components/Override";
import { useToast } from "../state/StateDisplay";
import { NOT_FINAL_REASON_TEXT } from "../wizard/vocabulary";
import { useNavigate } from "../navigate";
import { flagLabel, flagTone, lineLabel, scoreStateLabel } from "../state/model";
import { useScreenRead } from "../useScreenRead";
import { studentName } from "../studentNames";
import { useRunParams } from "../selection";

/**
 * One student's drill-down (FR-UI-16, FR-UI-17): the paper's grade per grading point, each
 * with its justification in plain language — the aggregate's own reason text plus the
 * evidence spans the graders cited, rendered as "What the paper shows" quotes — and the
 * feedback narrative M-SYNTH wrote. The engineering trail (each grader's verdict, the run's
 * log) lives in an expandable Details section, never the default view. The override —
 * "Change a final grade", band selection plus a required reason — rides the console's
 * existing amend action, and the ledger's amendment history is rendered back as the one
 * sentence RS-09 spells.
 *
 * FR-UI-48 (inv. 10): the words come before the mark — the whole-paper feedback above the
 * per-line cards, each question's feedback sentence above its lines, and in each card the
 * justification and quotes before the level, which sits inside its control (CT-UI-12).
 */
/** One grading point's card: its justification in plain language, the quotes, then its band
 * inside the level control with its override, and the engineering trail behind an expander
 * that reads only this grading point's stored grader records (never the run's stage log).
 */function CriterionCard({ criterion, doc, afterOverride, approve }: {
  criterion: CriterionDetail;
  doc: DetailDoc;
  afterOverride: (_text: string, changes: OverrideChange[], final: boolean) => void;
  approve: (criterion: CriterionDetail) => void;
}) {
  if (criterion.hidden_until_blind === true) {
    // FR-UI-42: a drawn line while the blind sample is open — nothing the system decided
    // about it, only why it is hidden and the way to the sample.
    return (
      <li key={criterion.criterion_id} className="criterion-card">
        <div className="criterion-head">
          <strong>{lineLabel(criterion)}</strong>
          <HeldBack />
        </div>
      </li>
    );
  }
  return (
    <li key={criterion.criterion_id} className="criterion-card">
      <div className="criterion-head">
        <strong>{lineLabel(criterion)}</strong>
        {criterion.flag !== null && (
          <span className={`badge badge-${flagTone(criterion.flag)}`}>
            <TriangleAlert aria-hidden="true" size={14} />
            <span> {flagLabel(criterion.flag)}</span>
          </span>
        )}
      </div>
      <p className="criterion-state">
        {scoreStateLabel(criterion.state, criterion.routing)}
        {criterion.confidence != null && (
          <span className="step-note">
            {" "}· confidence {Math.round(criterion.confidence * 100)}%
          </span>
        )}
        {(criterion.state !== "final" || criterion.routing === "queued") &&
          criterion.awaiting_more_judges !== true && (
          <button type="button" className="button" onClick={() => approve(criterion)}>
            Approve as graded
          </button>
        )}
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
      {criterion.graders.some((grader) => grader.cited.length > 0) && (
        <div className="evidence">
          <h4>What the paper shows</h4>
          <ul>
            {criterion.graders
              .flatMap((grader) => grader.cited)
              .filter((quote, index, all) => all.indexOf(quote) === index)
              .slice(0, 4)
              .map((quote, index) => (
                <li key={index}>
                  <blockquote>“{quote}”</blockquote>
                </li>
              ))}
          </ul>
        </div>
      )}
      {/* FR-UI-48 / CT-UI-12: the band shows after the words, inside its level control —
          the level beside the form that changes it, never a bare mark. */}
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
          final={doc.state === "final"}
          submissionId={doc.submission_id}
          runId={doc.run_id}
          onDone={afterOverride}
        />
      </div>
      {/* The criterion's own grading trail: each grader's level and confidence and whether
          it counted, so the teacher sees the source of the doubt rather than the run's
          stage log. The separate "How was this graded?" link and the Logs screen still
          carry the full AI-call record. */}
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
                      <h4>What the paper shows</h4>
                      <ul>
                        {grader.cited.map((quote, quoteIndex) => (
                          <li key={quoteIndex}>
                            <blockquote>“{quote}”</blockquote>
                          </li>
                        ))}
                      </ul>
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
  const read = useScreenRead<DetailDoc>(
    "/api/v1/results/student-detail",
    { submission_id: submissionId, ...useRunParams() },
  );
  const raiseToast = useToast();
  const [remount, setRemount] = useState(0);
  const data = read.data;
  const approve = useActionState(read.retry);
  const openApprove = (criterion: CriterionDetail): void => {
    if (data === null) return;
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
        submission_id: data.submission_id,
        criterion_id: criterion.criterion_id,
        decision: "accept",
      },
      said: "Approved as graded — the paper's grade was updated.",
    });
  };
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
        return (
        <>
          {doc.hidden_until_blind === true ? (
            <p className="hub-state">
              {studentName(doc)} — total: <HeldBack />
            </p>
          ) : (
            <p className="hub-state">
              {studentName(doc)}
              {/* FR-UI-50: a grade that could still move shows its range below, not a point. */}
              {rangeText(doc, uncheckedCount(doc.criteria), doc.total_max) === null
                ? ` — total ${doc.total ?? "—"}` : ""}
              {doc.state !== null && doc.state !== ""
                ? `, ${scoreStateLabel(doc.state).toLowerCase()}`
                : ""}
              .
            </p>
          )}
          {doc.hidden_until_blind !== true &&
            rangeText(doc, uncheckedCount(doc.criteria), doc.total_max) !== null ? (
            // FR-UI-50: a grade unreviewed lines could move reads as its range.
            <p className="hub-state grade-range" data-grade-range="">
              Total grade {rangeText(doc, uncheckedCount(doc.criteria), doc.total_max)}.
            </p>
          ) : doc.hidden_until_blind !== true && doc.total_points != null && doc.total_max != null && (
            <p className="hub-state">
              Total grade {doc.total_points} / {doc.total_max}
              {` (${percentText(doc.total_points, doc.total_max)})`}
              {doc.grade ? ` — ${doc.grade}` : ""}.
            </p>
          )}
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
                    <p className="narrative-text">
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
              <div key={remount}>
                {(doc.questions ?? []).map((question) => (
                  <div key={question.question_id} className="question-group">
                    <h3>
                      {question.hidden_until_blind === true ? (
                        <>
                          {question.label} — <HeldBack link={false} />
                        </>
                      ) : (
                        <>
                          {question.label} — {question.points_awarded ?? "—"} /{" "}
                          {question.points_max}
                          {question.confidence != null && (
                            <span className="step-note">
                              {" "}· confidence {Math.round(question.confidence * 100)}%
                            </span>
                          )}
                        </>
                      )}
                      {question.state === "not_final" && question.not_final_reason !== null && (
                        <span
                          className="badge badge-warning"
                          title={NOT_FINAL_REASON_TEXT[question.not_final_reason] ??
                            "Please check this answer."}
                        >
                          <TriangleAlert aria-hidden="true" size={12} />
                          <span> Check</span>
                        </span>
                      )}
                      <a
                        href="#/logs?tab=ai-calls"
                        className="stage-action"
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
                    </h3>
                    {questionNarrative(question.question_id).map((row) => (
                      <p
                        key={`${row.level}-${row.question_id}`}
                        className="narrative-text question-feedback"
                      >
                        {row.hidden_until_blind === true ? <HeldBack link={false} /> : row.text}
                      </p>
                    ))}
                    <ul className="criterion-cards">
                      {doc.criteria
                        .filter((criterion) => criterion.question_id === question.question_id)
                        .map((criterion) => (
                          <CriterionCard
                            key={criterion.criterion_id}
                            criterion={criterion}
                            doc={doc}
                            afterOverride={afterOverride}
                            approve={openApprove}
                          />
                        ))}
                    </ul>
                  </div>
                ))}
                <ul className="criterion-cards">
                  {doc.criteria
                    .filter((criterion) =>
                      !(doc.questions ?? []).some(
                        (question) => question.question_id === criterion.question_id))
                    .map((criterion) => (
                      <CriterionCard
                        key={criterion.criterion_id}
                        criterion={criterion}
                        doc={doc}
                        afterOverride={afterOverride}
                        approve={openApprove}
                      />
                    ))}
                </ul>
              </div>
            )}
          </section>
          {doc.amendments.length > 0 && (
            <section className="amendment-history">
              <h2>Grade history</h2>
              <ul>
                {doc.amendments.map((entry, index) => (
                  <li key={index}>
                    Final grade changed from '{entry.from_band}' to '{entry.to_band}' — reason
                    recorded{entry.actor !== "" ? ` by ${entry.actor}` : ""}
                    {entry.reason !== "" ? ` (“${entry.reason}”)` : ""}; the original grade is
                    kept in the history.
                  </li>
                ))}
              </ul>
            </section>
          )}
          {/* FR-UI-51: one line below the content naming what produced this grade. */}
          <GradeFooter runId={doc.run_id} />
          {approve.pending !== null && (
            <ConfirmDialog
              pending={approve.pending}
              onClose={approve.close}
              onDone={approve.finish}
            />
          )}
        </>
        );
      }}
    </ReadScreen>
  );
}
