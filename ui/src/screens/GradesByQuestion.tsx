import { memo, useEffect, useId, useMemo, useState } from "react";
import { fetchRead, performAction, type ActionResult, type TestRubricsDoc } from "../api";
import { FormatLine } from "../components/Field";
import { isRefused } from "../components/Outcome";
import { useToast } from "../state/StateDisplay";
import { GradeFooter } from "../components/GradeFooter";
import { ReadScreen } from "../components/ReadScreen";
import { Card, ConfidenceMeter, ConfidenceText, Dialog, QuoteText, StatusPill, Tabs, VoteDots, type Tone } from "../components/ui";
import { useNavigate } from "../navigate";
import { useRunParams, useSelection } from "../selection";
import { studentName } from "../studentNames";
import { useScreenRead } from "../useScreenRead";
import "../styles/screens/questions.css";

/**
 * Grades by question (`/results/questions`, FR-UI-97, ADR-68): every student's answer to one
 * question, read from FR-CONSOLE-109 (`GET /api/v1/results/questions`).
 *
 * - Question tabs carry each question's answer count and its disputed / low-confidence counts.
 * - The level distribution uses the package's own level names, low → high.
 * - Filter chips (All, Disputed, Low confidence, Hard to read, Changed by you, one per level)
 *   show the read's `filter_counts`; choosing one re-reads with that filter, so a chip's count
 *   is the number of rows it shows.
 * - One row per answer: the student (behind "Show student names"), the quoted evidence, the
 *   final level, VoteDots, each grader's confidence, the final confidence meter and the status.
 * - "Your rubric" sits beside the rows: each grading point's levels with points and wording.
 *
 * A line the blind sample holds back (`hidden_until_blind`) shows no level, vote or
 * confidence — only that it is held back.
 */

interface Grader {
  grader: string;
  source: string;
  band: string | null;
  confidence: number | null;
}

interface AnswerRow {
  submission_id: string;
  criterion_id: string;
  student_ref: string | null;
  full_name: string | null;
  question_id: string | null;
  quotes: string[] | null;
  criterion_band: string | null;
  graders: Grader[] | null;
  confidence: number | null;
  confidence_band: "high" | "medium" | "low" | null;
  state: string | null;
  routing: string | null;
  teacher_action: string | null;
  flags: string[];
  hidden_until_blind?: boolean;
}

interface QuestionTab {
  question_id: string;
  label: string;
  answers: number;
  disputed: number;
  low: number;
}

interface QuestionsDoc {
  run_id: string | null;
  question: string | null;
  questions: QuestionTab[];
  rows: AnswerRow[];
  next_cursor: string | null;
  distribution: Record<string, number>;
  filter_counts: Record<string, number>;
}

const FILTERS: Array<{ id: string; label: string }> = [
  { id: "all", label: "All" },
  { id: "disputed", label: "Disputed" },
  { id: "low", label: "Low confidence" },
  { id: "hard_to_read", label: "Hard to read" },
  { id: "changed", label: "Changed by you" },
];

function statusOf(row: AnswerRow): { tone: Tone; label: string } {
  if (row.teacher_action === "changed") return { tone: "success", label: "Changed by you" };
  // The read spells an accepted decision `accepted`; `confirmed` is the older spelling.
  if (row.teacher_action === "accepted" || row.teacher_action === "confirmed") {
    return { tone: "success", label: "Confirmed by you" };
  }
  if (row.state === "final" && row.routing !== "queued") return { tone: "success", label: "Final" };
  if (row.routing === "queued") return { tone: "warning", label: "Waiting for you" };
  return { tone: "neutral", label: "Not final" };
}

/**
 * One answer row's teacher controls (delta §5.3): the declared levels as a radio group, then
 * Accept (keep the proposed band) and Change (post the chosen one) through the console's own
 * `review action`. The row re-reads after a landed action; a refusal is reported in the
 * toast and the read also re-reads, because a stale row must show the state standing now.
 */
function AnswerActions({ row, runId, levels, onLanded }: {
  row: AnswerRow;
  runId: string;
  levels: string[];
  onLanded: () => void;
}) {
  const [chosen, setChosen] = useState(row.criterion_band ?? "");
  const [busy, setBusy] = useState(false);
  const raiseToast = useToast();
  const name = `level-${row.submission_id}-${row.criterion_id}`;
  const formatId = useId();
  const post = (decision: "accept" | "edit"): void => {
    if (busy) return;
    setBusy(true);
    void performAction("review action", {
      run_id: runId,
      submission_id: row.submission_id,
      criterion_id: row.criterion_id,
      decision,
      ...(decision === "edit" ? { new_band: chosen } : {}),
    })
      .catch((failure: unknown): ActionResult => ({
        action: "review action",
        error: failure instanceof Error ? failure.message : String(failure),
      }))
      .then((result) => {
        const landed = !isRefused(result) && result.dispatched !== false;
        raiseToast({
          kind: landed ? "success" : "failure",
          text: landed
            ? (decision === "accept"
              ? "Confirmed as graded — the paper's grade was updated."
              : `Changed to ${chosen} — the history keeps the original.`)
            : (result.error ?? "That could not be saved."),
        });
        onLanded();
      })
      .finally(() => setBusy(false));
  };
  return (
    <div className="answer-actions">
      <fieldset className="answer-level-choice">
        <legend>Your level for this answer</legend>
        {levels.map((level) => (
          <label key={level}>
            <input
              type="radio"
              name={name}
              value={level}
              checked={chosen === level}
              disabled={busy}
              aria-describedby={formatId}
              onChange={() => setChosen(level)}
            />
            {level}
          </label>
        ))}
        <FormatLine id={formatId} spec="Choose one level" />
      </fieldset>
      <p className="answer-action-buttons">
        <button type="button" className="button button-primary" disabled={busy}
          onClick={() => post("accept")}>
          Accept
        </button>
        <button type="button" className="button"
          disabled={busy || chosen === "" || chosen === row.criterion_band}
          onClick={() => post("edit")}>
          Change
        </button>
      </p>
    </div>
  );
}

interface AnswerItemProps {
  row: AnswerRow;
  index: number;
  selected: boolean;
  showNames: boolean;
  part: string;
  levels: string[];
  /** The levels of this answer's own grading point, when the rubric read names them. */
  partLevels: string[] | undefined;
  runId: string;
  onLanded: () => void;
}

const sameNames = (a: string[] | undefined, b: string[] | undefined): boolean =>
  a === b || (a !== undefined && b !== undefined && a.length === b.length
    && a.every((name, i) => name === b[i]));

/** One answer. It redraws only when something it shows changes: with a whole term's answers
 * loaded, redrawing every row on each "Load more" took seconds (NFR-UI-12). */
const AnswerItem = memo(function AnswerItem({
  row, index, selected, showNames, part, levels, partLevels, runId, onLanded,
}: AnswerItemProps) {
  const held = row.hidden_until_blind === true;
  const status = statusOf(row);
  const levelNames = levels.length > 0 ? levels
    : [...new Set((row.graders ?? []).map((g) => g.band ?? ""))];
  return (
      <li
        className={`answer-row${selected ? " is-selected" : ""}`}
        data-field="questions.answer"
        data-final-level={held ? "" : (row.criterion_band ?? "")}
        tabIndex={0}
        aria-selected={selected}
      >
        <div className="answer-who" data-field="questions.student">
          {showNames ? studentName(row) : `Student ${index + 1}`}
          {part !== "" && <span className="q-muted"> · {part}</span>}
        </div>
        {held ? (
          <p className="q-muted" data-field="questions.held_back">
            Held back until you mark the blind sample.
          </p>
        ) : (
          <>
            <div className="answer-evidence" data-field="questions.quotes">
              {(row.quotes ?? []).length === 0
                ? <span className="q-muted">No quote was recorded.</span>
                : (row.quotes ?? []).map((quote) => <blockquote key={quote}><QuoteText text={quote} /></blockquote>)}
            </div>
            <div className="answer-grade">
              <span data-field="questions.final_level">{row.criterion_band ?? "—"}</span>
              <VoteDots
                levels={levelNames}
                votes={(row.graders ?? []).filter((g) => g.band !== null)
                  .map((g) => ({ grader: g.grader, level: g.band ?? "" }))}
              />
              <ul className="answer-graders" aria-label="Each grader">
                {(row.graders ?? []).map((g) => (
                  <li key={g.grader} data-grader={g.grader} data-grader-level={g.band ?? ""}>
                    {g.source === "jev" ? "Decision model" : g.grader}: {g.band ?? "no level"}{" "}
                    <ConfidenceText value={g.confidence} field="questions.grader_confidence" />
                  </li>
                ))}
              </ul>
              <ConfidenceMeter value={row.confidence} band={row.confidence_band}
                field="questions.final_confidence" label="Final confidence" />
              <span data-field="questions.status"><StatusPill tone={status.tone} label={status.label} size="sm" /></span>
              <AnswerActions
                row={row}
                runId={runId}
                levels={partLevels ?? levelNames}
                onLanded={onLanded}
              />
            </div>
          </>
        )}
      </li>
  );
}, (before, after) => {
  const { levels: oldLevels, partLevels: oldPartLevels, ...old } = before;
  const { levels, partLevels, ...now } = after;
  return sameNames(oldLevels, levels) && sameNames(oldPartLevels, partLevels)
    && (Object.keys(now) as (keyof typeof now)[]).every((name) => old[name] === now[name]);
});

function initialQuestion(): string {
  const query = window.location.hash.split("?")[1] ?? "";
  return new URLSearchParams(query).get("question") ?? "";
}

export function GradesByQuestion() {
  const navigate = useNavigate();
  const runParams = useRunParams();
  const selection = useSelection();
  const [question, setQuestion] = useState(initialQuestion);
  const [filter, setFilter] = useState("all");
  const [showNames, setShowNames] = useState(true);
  const params = useMemo(() => {
    const out: Record<string, string> = { ...(runParams ?? {}), filter };
    if (question !== "") out.question = question;
    return out;
  }, [runParams, question, filter]);
  const read = useScreenRead<QuestionsDoc>("/api/v1/results/questions", params);
  const rubric = useScreenRead<TestRubricsDoc>(
    selection.packageId === null ? null : "/api/v1/packages/test",
    selection.packageId === null ? undefined : { package: selection.packageId },
  );
  // NFR-UI-12: the read pages at HARNESS_UI_PAGE_SIZE (100 by default). "Load more" appends
  // the next cursor's page, so a term's 2,000-row question is reachable without re-reading.
  const [extraRows, setExtraRows] = useState<AnswerRow[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  // NFR-UI-14: J/K move the row selection and Enter opens the answer's detail panel.
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [detailRow, setDetailRow] = useState<AnswerRow | null>(null);
  const raiseToast = useToast();
  useEffect(() => {
    setExtraRows([]);
    setCursor(read.data?.next_cursor ?? null);
    setSelectedIndex(0);
  }, [read.data]);
  const rows = useMemo(
    () => [...(read.data?.rows ?? []), ...extraRows],
    [read.data, extraRows]);
  const loadMore = (): void => {
    if (cursor === null || loadingMore) return;
    setLoadingMore(true);
    void fetchRead<QuestionsDoc>("/api/v1/results/questions", undefined, {
      ...params, cursor,
    })
      .then((next) => {
        setExtraRows((previous) => [...previous, ...next.rows]);
        setCursor(next.next_cursor);
      })
      .catch((failure: unknown) => {
        raiseToast({
          kind: "failure",
          text: failure instanceof Error ? failure.message : String(failure),
        });
      })
      .finally(() => setLoadingMore(false));
  };

  return (
    <ReadScreen title="Grades by question" subtitle="Each answer's level, votes and confidence." read={read}>
      {(doc) => {
        const active = doc.question ?? "";
        const levels = Object.keys(doc.distribution);
        const total = Object.values(doc.distribution).reduce((a, b) => a + b, 0);
        const rubricQuestion = rubric.data?.questions.find((q) => q.question_id === active);
        // An `evidence_sum` composite is a grouping record (its points are its aspects'),
        // not a grading part: it carries no score levels. The results read therefore lists
        // only the aspects, so the rubric beside the rows must do the same — otherwise the
        // composite appears as an empty "Part 1" and every real part shifts by one.
        const rubricParts = (rubricQuestion?.rubrics ?? [])
          .filter((line) => line.score_levels.length > 0);
        const partOf = new Map<string, string>();
        rubricParts.forEach((line, i, all) => {
          partOf.set(line.criterion_id, all.length > 1 ? `Part ${i + 1}` : "");
        });
        const chips = [
          ...FILTERS,
          ...levels.map((name) => ({ id: `level:${name}`, label: name })),
        ];
        return (
          <>
            <p className="hub-state">Every student's answer to one question, with how each grader marked it.</p>
            <p className="questions-actions">
              <button type="button" className="button" onClick={() => navigate("/results")}>
                Back to the results
              </button>
              <button
                type="button"
                className="button"
                aria-pressed={showNames}
                onClick={() => setShowNames((on) => !on)}
              >
                Show student names
              </button>
            </p>
            {doc.questions.length === 0 ? (
              <p className="hub-state" data-field="questions.empty">No graded answers in this run yet.</p>
            ) : (
              <Tabs
                label="Questions"
                active={active}
                onChange={(id) => { setQuestion(id); setFilter("all"); }}
                tabs={doc.questions.map((q) => ({
                  id: q.question_id,
                  label: `${q.label} · ${q.answers} answers · ${q.disputed} disputed · ${q.low} low`,
                }))}
              >
                <div className="questions-layout" data-width="wide">
                  <div className="questions-main">
                    <Card title="How the answers were marked">
                      <div className="level-dist" data-field="questions.distribution">
                        {levels.map((name) => (
                          <span key={name} className="level-dist-item" data-level={name} data-count={doc.distribution[name]}>
                            <span className="level-dist-bar" aria-hidden="true">
                              <span
                                className="level-dist-fill"
                                style={{ width: `${total === 0 ? 0 : ((doc.distribution[name] ?? 0) / total) * 100}%` }}
                              />
                            </span>
                            <span>{name}: {doc.distribution[name]}</span>
                          </span>
                        ))}
                      </div>
                    </Card>
                    <div className="filter-chips" role="group" aria-label="Show answers">
                      {chips.map((chip) => (
                        <button
                          key={chip.id}
                          type="button"
                          className={`button filter-chip${filter === chip.id ? " filter-chip-on" : ""}`}
                          aria-pressed={filter === chip.id}
                          data-filter={chip.id}
                          data-count={doc.filter_counts[chip.id] ?? 0}
                          onClick={() => setFilter(chip.id)}
                        >
                          {chip.label} <span className="tab-count">{doc.filter_counts[chip.id] ?? 0}</span>
                        </button>
                      ))}
                    </div>
                    {rows.length === 0 ? (
                      <p className="hub-state">No answers match this filter.</p>
                    ) : (
                      <ol className="answer-rows" aria-label="Answers" data-field="questions.rows"
                        onKeyDown={(event) => {
                          if (event.key === "j" || event.key === "J") {
                            event.preventDefault();
                            setSelectedIndex((current) =>
                              Math.min(rows.length - 1, current + 1));
                          } else if (event.key === "k" || event.key === "K") {
                            event.preventDefault();
                            setSelectedIndex((current) => Math.max(0, current - 1));
                          } else if (event.key === "Enter") {
                            const row = rows[selectedIndex];
                            if (row !== undefined) {
                              event.preventDefault();
                              setDetailRow(row);
                            }
                          }
                        }}>
                        {rows.map((row, index) => (
                          <AnswerItem
                            key={`${row.submission_id}-${row.criterion_id}`}
                            row={row}
                            index={index}
                            selected={index === selectedIndex}
                            showNames={showNames}
                            part={partOf.get(row.criterion_id) ?? ""}
                            levels={levels}
                            partLevels={rubricParts
                              .find((line) => line.criterion_id === row.criterion_id)
                              ?.score_levels.map((level) => level.name)}
                            runId={doc.run_id ?? ""}
                            onLanded={read.retry}
                          />
                        ))}
                      </ol>
                    )}
                    {detailRow !== null && (
                      <Dialog title="How this answer was graded"
                        onCancel={() => setDetailRow(null)}>
                        <p>
                          {detailRow.full_name ?? "This student"} · {detailRow.question_id ?? ""} ·
                          {" "}{detailRow.criterion_band ?? "no level"}
                        </p>
                        {(detailRow.quotes ?? []).length > 0 && (
                          <ul>
                            {(detailRow.quotes ?? []).map((quote) => (
                              <li key={quote}><blockquote>“<QuoteText text={quote} />”</blockquote></li>
                            ))}
                          </ul>
                        )}
                        <p className="step-note">
                          Each grader’s level and confidence are on the row; this panel is the
                          keyboard route to them.
                        </p>
                      </Dialog>
                    )}
                    {cursor !== null && (
                      <p className="answer-load-more">
                        <button type="button" className="button" onClick={loadMore}
                          disabled={loadingMore} aria-busy={loadingMore}>
                          Load more
                        </button>
                      </p>
                    )}
                  </div>
                  <aside className="questions-rubric" aria-label="Your rubric">
                    <Card title="Your rubric">
                      {rubricQuestion === undefined || rubricParts.length === 0 ? (
                        <p className="q-muted">The rubric for this question is not available.</p>
                      ) : (
                        rubricParts.map((line, i) => (
                          <div key={line.criterion_id} className="rubric-part" data-field="questions.rubric">
                            {rubricParts.length > 1 && <h3>Part {i + 1}</h3>}
                            <ul>
                              {line.score_levels.map((level) => (
                                <li key={level.name}>
                                  <strong>{level.name}</strong>
                                  {level.points == null ? "" : ` · ${level.points} ${level.points === 1 ? "point" : "points"}`}
                                  {level.descriptor !== "" && <span className="q-muted"> — {level.descriptor}</span>}
                                </li>
                              ))}
                            </ul>
                          </div>
                        ))
                      )}
                    </Card>
                  </aside>
                </div>
              </Tabs>
            )}
            <GradeFooter runId={doc.run_id} />
          </>
        );
      }}
    </ReadScreen>
  );
}
