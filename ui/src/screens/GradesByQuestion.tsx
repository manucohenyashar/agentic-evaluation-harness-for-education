import { useMemo, useState } from "react";
import type { TestRubricsDoc } from "../api";
import { GradeFooter } from "../components/GradeFooter";
import { ReadScreen } from "../components/ReadScreen";
import { Card, StatusPill, Tabs, VoteDots, type Tone } from "../components/ui";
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

const BAND_LABEL: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };

function percent(value: number | null | undefined): string | null {
  return value == null ? null : `${Math.round(value * 100)}%`;
}

/** A grader's or the final confidence as words and a band colour (`ConfidenceText`). */
function ConfidenceText({ value, band, field }: { value: number | null; band?: string | null; field: string }) {
  const text = percent(value);
  if (text === null) return <span className="q-muted" data-field={field}>No confidence recorded</span>;
  return (
    <span className={`conf-chip conf-chip-${band ?? "medium"}`} data-field={field} data-band={band ?? ""}>
      {text}
    </span>
  );
}

/** The final confidence as a short meter, its band in words beside it (`ConfidenceMeter`). */
function ConfidenceMeter({ value, band }: { value: number | null; band: string | null }) {
  const text = percent(value);
  if (text === null) return <span className="q-muted" data-field="questions.final_confidence">No confidence recorded</span>;
  const name = BAND_LABEL[band ?? ""] ?? "";
  return (
    <span className="conf-meter" data-field="questions.final_confidence" data-band={band ?? ""}>
      <span
        className="conf-meter-track"
        role="meter"
        aria-label={`Final confidence ${text}${name === "" ? "" : `, ${name}`}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round((value ?? 0) * 100)}
      >
        <span className={`conf-meter-fill conf-meter-${band ?? "medium"}`} style={{ width: text }} />
      </span>
      <span>{text}{name === "" ? "" : ` · ${name}`}</span>
    </span>
  );
}

function statusOf(row: AnswerRow): { tone: Tone; label: string } {
  if (row.teacher_action === "changed") return { tone: "success", label: "Changed by you" };
  if (row.teacher_action === "confirmed") return { tone: "success", label: "Confirmed by you" };
  if (row.state === "final" && row.routing !== "queued") return { tone: "success", label: "Final" };
  if (row.routing === "queued") return { tone: "warning", label: "Waiting for you" };
  return { tone: "neutral", label: "Not final" };
}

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

  return (
    <ReadScreen title="Grades by question" subtitle="Each answer's level, votes and confidence." read={read}>
      {(doc) => {
        const active = doc.question ?? "";
        const levels = Object.keys(doc.distribution);
        const total = Object.values(doc.distribution).reduce((a, b) => a + b, 0);
        const rubricQuestion = rubric.data?.questions.find((q) => q.question_id === active);
        const partOf = new Map<string, string>();
        (rubricQuestion?.rubrics ?? []).forEach((line, i, all) => {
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
                    {doc.rows.length === 0 ? (
                      <p className="hub-state">No answers match this filter.</p>
                    ) : (
                      <ol className="answer-rows" aria-label="Answers" data-field="questions.rows">
                        {doc.rows.map((row, index) => {
                          const held = row.hidden_until_blind === true;
                          const status = statusOf(row);
                          const part = partOf.get(row.criterion_id) ?? "";
                          const levelNames = levels.length > 0 ? levels
                            : [...new Set((row.graders ?? []).map((g) => g.band ?? ""))];
                          return (
                            <li
                              key={`${row.submission_id}-${row.criterion_id}`}
                              className="answer-row"
                              data-field="questions.answer"
                              data-final-level={held ? "" : (row.criterion_band ?? "")}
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
                                      : (row.quotes ?? []).map((quote) => <blockquote key={quote}>{quote}</blockquote>)}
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
                                    <ConfidenceMeter value={row.confidence} band={row.confidence_band} />
                                    <span data-field="questions.status"><StatusPill tone={status.tone} label={status.label} size="sm" /></span>
                                  </div>
                                </>
                              )}
                            </li>
                          );
                        })}
                      </ol>
                    )}
                  </div>
                  <aside className="questions-rubric" aria-label="Your rubric">
                    <Card title="Your rubric">
                      {rubricQuestion === undefined || rubricQuestion.rubrics.length === 0 ? (
                        <p className="q-muted">The rubric for this question is not available.</p>
                      ) : (
                        rubricQuestion.rubrics.map((line, i) => (
                          <div key={line.criterion_id} className="rubric-part" data-field="questions.rubric">
                            {rubricQuestion.rubrics.length > 1 && <h3>Part {i + 1}</h3>}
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
