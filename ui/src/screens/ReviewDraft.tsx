import { useState } from "react";
import { CircleCheck } from "lucide-react";
import {
  performAction,
  type ActionResult,
  type AuthoringDraftDoc,
  type DraftPlaceholder,
  type PackageSummary,
  type SummaryPiece,
  type SummaryQuestion,
} from "../api";
import { scoringModelLabel } from "../components/Agreement";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import {
  describedBy,
  errorIdFor,
  FieldError,
  FormatLine,
  formatIdFor,
  useFieldIds,
} from "../components/Field";
import { BusyButton, DisabledReason, useOutcome, useSingleFlight } from "../components/Outcome";
import { ReadScreen } from "../components/ReadScreen";
import { useScreenRead } from "../useScreenRead";
import { useNavigate } from "../navigate";
import {
  checkField,
  FORMAT_FREE_TEXT,
  type FieldSpec,
  entryFieldLabel,
  missingPiecesLabel,
  placeholderLocationLabel,
  questionLabel,
  questionTypeLabel,
} from "../wizard/vocabulary";
import { plural } from "../components/ui/format";
import { RubricMatrix, type RubricRow } from "../components/ui/Data";
import { startFreshAction } from "./PackageAuthor";
import { positionName } from "./TestRubrics";
import "../styles/screens/review-draft.css";

/**
 * The review screen (FR-UI-12, FR-AUTHOR-31): the draft as the teacher reads it — the
 * outline with every missing piece highlighted in place, then the missing pieces asked
 * one plain question at a time ("A few questions before you approve"), the whole package
 * as it would be published (FR-UI-26), and the approve gate. After a successful approve
 * the screen shows FR-CONSOLE-73's banner with the Load papers link, and a reload keeps
 * it (the read serves the approved state). The read re-polls on the shell's cadence, so
 * an answer's effect shows without a reload (`ADR-47`).
 */

/** Where a missing piece stands in the outline: its question's or grading point's index
 * when the location names one, so the highlight lands inside that entry's own card. */
function placeholderEntry(location: string): { kind: string; index: number } | null {
  const match = /^(question|criterion)\[(\d+)\]/.exec(location.trim());
  return match === null ? null : { kind: match[1] ?? "", index: Number(match[2]) };
}

/** One outline card's inline highlight: a missing piece stands here, named by where it
 * is and what to supply — the wording the review walk itself uses. */
function PlaceholderMark({
  placeholder,
  items,
}: {
  placeholder: DraftPlaceholder;
  items: { id: string }[];
}) {
  return (
    <p className="placeholder-mark">
      <span className="placeholder-chip">Missing piece</span>{" "}
      {placeholderLocationLabel(placeholder.location, items)}
      {placeholder.supply ? ` — ${placeholder.supply}` : ""}
    </p>
  );
}

type DraftCriterion = NonNullable<AuthoringDraftDoc["draft"]>["criteria"][number];

/** FR-UI-54's two choices, in teacher words, one sentence each. */
const SCORING_CHOICES: { model: string; text: string }[] = [
  {
    model: "atomic",
    text: "A simple check: present or not; one grader decides unless graders disagree.",
  },
  {
    model: "holistic",
    text: "An overall judgement: three graders from the start; harder to accept without you.",
  },
];

const SCORING_CHOICE_FORMAT: FieldSpec = {
  kind: "choice",
  format: "Choose one. Approving keeps your choice; a line you leave stays as shown",
};

/** A judged line's model (FR-UI-37) and, beside a model chosen automatically, the
 * **Change** control (FR-UI-54): the two choices with their sentences. Picking either one
 * — even the one already shown — makes the line the teacher's when the draft is approved.
 * A line beyond the confirmation cap (`confirm === "list"`) is shown, not asked. */
function ScoringModelLine({
  criterion,
  choice,
  onChoose,
}: {
  criterion: DraftCriterion;
  choice: string | null;
  onChoose: (criterionId: string, model: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const ids = useFieldIds();
  const shown = choice ?? criterion.scoring;
  const label = scoringModelLabel(shown);
  if (label === null) {
    return null;
  }
  const automatic = criterion.chosen_automatically === true;
  const asked = automatic && criterion.confirm === "ask";
  return (
    <>
      <p className="outline-meta scoring-model">
        {label}
        {choice !== null ? " (your choice)" : automatic ? " (chosen automatically)" : ""}
      </p>
      {asked && (
        <div className="scoring-change">
          <button
            type="button"
            className="button"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            Change
          </button>
          {open && (
            <div className="settings-row" role="radiogroup" aria-labelledby={ids.id}>
              <span id={ids.id} className="step-name">How this line is marked</span>
              <div className="choice-list">
                {SCORING_CHOICES.map((option) => (
                  <label key={option.model} className="choice">
                    <input
                      type="radio"
                      name={`scoring-${criterion.id}`}
                      value={option.model}
                      checked={choice === option.model}
                      aria-describedby={ids.formatId}
                      onChange={() => onChoose(criterion.id, option.model)}
                    />{" "}
                    {option.text}
                  </label>
                ))}
              </div>
              <FormatLine id={ids.formatId} spec={SCORING_CHOICE_FORMAT} />
            </div>
          )}
        </div>
      )}
    </>
  );
}

/** The lines beyond the confirmation cap (NFR-SETUP-01): listed, not asked (FR-UI-54). */
function ListedScoringLines({ draft }: { draft: NonNullable<AuthoringDraftDoc["draft"]> }) {
  const listed = draft.criteria.filter(
    (criterion) => criterion.chosen_automatically === true && criterion.confirm === "list",
  );
  if (listed.length === 0) {
    return null;
  }
  return (
    <p className="scoring-listed">
      {listed.length === 1 ? "One more grading point's" : `${listed.length} more grading points'`}{" "}
      marking was chosen automatically and stays as shown:{" "}
      {listed
        .map((criterion) => `${draftPointName(draft, criterion)} (${(scoringModelLabel(criterion.scoring) ?? "").toLowerCase()})`)
        .join(", ")}
      .
    </p>
  );
}

/** A draft question's teacher title: "Question n" from its id when the id is numbered,
 * else from its place in the draft — never the raw id (CLR-ID). */
export function draftQuestionTitle(draft: NonNullable<AuthoringDraftDoc["draft"]>, questionId: string): string {
  const labelled = questionLabel(questionId);
  if (labelled !== questionId.trim()) {
    return labelled;
  }
  const index = draft.items.findIndex((question) => question.id === questionId);
  return index >= 0 ? `Question ${index + 1}` : "A question";
}

/** A draft grading point's teacher name — the same position rule Test & rubrics uses
 * ("Question 1", "Question 1, part 2", "Question 1, whole question"), so a point reads one
 * name on both screens. A point not yet linked to a question is numbered in the draft. */
export function draftPointName(
  draft: NonNullable<AuthoringDraftDoc["draft"]>,
  criterion: DraftCriterion,
): string {
  if (criterion.question === "") {
    return `Grading point ${draft.criteria.indexOf(criterion) + 1}`;
  }
  const points = draft.criteria
    .filter((point) => point.question === criterion.question)
    .map((point) => ({ id: point.id, parent: point.component_of ?? "" }));
  return positionName(draftQuestionTitle(draft, criterion.question), points, criterion.id);
}

/** One grading point inside its question's group: its name, points, how it is marked (and
 * the Change control, FR-UI-54), its answer key, the descriptor lint's notes and the
 * missing pieces that stand on it. Its levels are in the question's RubricMatrix. */
function CriterionEntry({
  draft,
  criterion,
  index,
  choice,
  onChoose,
}: {
  draft: NonNullable<AuthoringDraftDoc["draft"]>;
  criterion: DraftCriterion;
  index: number;
  choice: string | null;
  onChoose: (criterionId: string, model: string) => void;
}) {
  const notes = criterion.score_levels.filter(
    (band) => band.note !== undefined && band.note !== null && band.note !== "",
  );
  return (
    <div className="outline-entry review-point" data-criterion={criterion.id}>
      <h3>{draftPointName(draft, criterion)}</h3>
      {criterion.points !== null && (
        <p className="outline-meta" data-field="criterion-points">{plural(criterion.points, "point")}</p>
      )}
      <ScoringModelLine criterion={criterion} choice={choice} onChoose={onChoose} />
      {criterion.key !== undefined && criterion.key !== null && (
        <p className="outline-meta" data-field="answer-key">
          Answer key: {Array.isArray(criterion.key) ? criterion.key.join(", ") : criterion.key}
        </p>
      )}
      {notes.map((band) => (
        <p key={band.name} className="descriptor-note">
          <span className="placeholder-chip">Note</span> {band.name}: {band.note}
        </p>
      ))}
      {draft.placeholders
        .map((placeholder, order) => ({ placeholder, order }))
        .filter(({ placeholder }) => {
          const entry = placeholderEntry(placeholder.location);
          return entry !== null && entry.kind === "criterion" && entry.index === index;
        })
        .map(({ placeholder, order }) => (
          <PlaceholderMark key={order} placeholder={placeholder} items={draft.items} />
        ))}
    </div>
  );
}

/** The draft (FR-UI-83): one collapsible group per question — its text, type, points,
 * options, expected answer and missing pieces, then its grading points' levels as one
 * RubricMatrix and each point's own line. A group opens by itself when something in it
 * waits on the teacher (a missing piece, or a marking choice to confirm). */
function DraftOutline({
  draft,
  scoringChoices,
  onChooseScoring,
}: {
  draft: NonNullable<AuthoringDraftDoc["draft"]>;
  scoringChoices: Record<string, string>;
  onChooseScoring: (criterionId: string, model: string) => void;
}) {
  const marksOn = (kind: string, index: number): boolean =>
    draft.placeholders.some((placeholder) => {
      const entry = placeholderEntry(placeholder.location);
      return entry !== null && entry.kind === kind && entry.index === index;
    });
  const groups: { key: string; title: string; questionIndex: number | null }[] = [
    ...draft.items.map((question, index) => ({
      key: question.id,
      title: draftQuestionTitle(draft, question.id),
      questionIndex: index,
    })),
  ];
  if (draft.criteria.some((criterion) => criterion.question === "")) {
    groups.push({ key: "", title: "Not yet linked to a question", questionIndex: null });
  }
  return (
    <div className="outline">
      <h2>The draft</h2>
      {groups.map((group) => {
        const question = group.questionIndex !== null ? draft.items[group.questionIndex] ?? null : null;
        const points = draft.criteria
          .map((criterion, index) => ({ criterion, index }))
          .filter(({ criterion }) => criterion.question === group.key);
        const rows: RubricRow[] = points
          .filter(({ criterion }) => criterion.score_levels.length > 0)
          .map(({ criterion }) => ({
            id: criterion.id,
            name: draftPointName(draft, criterion),
            levels: [...criterion.score_levels]
              .sort((a, b) => (a.points ?? 0) - (b.points ?? 0))
              .map((band) => ({ name: band.name, points: band.points, descriptor: band.descriptor })),
          }));
        // Only a standing open mark opens its question. A scoring-model "ask" is offered
        // when the teacher opens the question; opening every such group by default made the
        // page 3.5 screens tall and buried the questions that actually block approval.
        const waiting =
          (group.questionIndex !== null && marksOn("question", group.questionIndex)) ||
          points.some(({ index }) => marksOn("criterion", index)) ||
          // The first question starts open so the approver sees a scoring model without
          // expanding anything; opening every ask made the page 3.5 screens tall.
          (group.questionIndex === 0 && points.length > 0);
        return (
          <details key={group.key} className="outline-entry review-question" open={waiting}>
            <summary>
              <h3>{group.title}</h3>
              {question !== null && (
                <span className="outline-meta" data-field="question-meta">
                  {questionTypeLabel(question.type)}
                  {question.points !== null ? `, ${plural(question.points, "point")}` : ""}
                </span>
              )}
            </summary>
            {question !== null && (
              <>
                <p className="outline-text" data-field="question-text">
                  {question.text === "" ? "(no question text yet)" : question.text}
                </p>
                {question.options.length > 0 && (
                  <ul className="outline-options">
                    {question.options.map((letter) => (
                      <li key={letter}>
                        {letter}. {question.option_labels?.[letter] ?? ""}
                      </li>
                    ))}
                  </ul>
                )}
                {question.model_answer !== null && question.model_answer !== "" && (
                  <p className="outline-answer">Expected answer: {question.model_answer}</p>
                )}
                {draft.placeholders
                  .map((placeholder, order) => ({ placeholder, order }))
                  .filter(({ placeholder }) => {
                    const entry = placeholderEntry(placeholder.location);
                    return entry !== null && entry.kind === "question" &&
                      entry.index === group.questionIndex;
                  })
                  .map(({ placeholder, order }) => (
                    <PlaceholderMark key={order} placeholder={placeholder} items={draft.items} />
                  ))}
              </>
            )}
            {rows.length > 0 && (
              <details className="rubric-details">
                <summary>Levels and descriptors</summary>
                <RubricMatrix rows={rows} />
              </details>
            )}
            {points.map(({ criterion, index }) => (
              <CriterionEntry
                key={criterion.id}
                draft={draft}
                criterion={criterion}
                index={index}
                choice={scoringChoices[criterion.id] ?? null}
                onChoose={onChooseScoring}
              />
            ))}
          </details>
        );
      })}
      {draft.placeholders
        .map((placeholder, order) => ({ placeholder, order }))
        .filter(({ placeholder }) => placeholderEntry(placeholder.location) === null)
        .map(({ placeholder, order }) => (
          <PlaceholderMark key={order} placeholder={placeholder} items={draft.items} />
        ))}
      {draft.issues.length > 0 && (
        <div className="outline-issues">
          <h3>Things to check</h3>
          <ul>
            {draft.issues.map((issue, index) => (
              <li key={index}>
                {entryFieldLabel(issue.field)} — {issue.message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** The current question's answer form (FR-AUTHOR-31): one question at a time, the send
 * goes through the enumerated review control, and the read's next poll asks the next
 * question. The field's refusal is checked before anything is sent, and the typed value
 * stays while the refusal stands. */
function AnswerForm({
  placeholder,
  draft,
  onDone,
}: {
  placeholder: DraftPlaceholder;
  draft: NonNullable<AuthoringDraftDoc["draft"]>;
  onDone: (result: ActionResult) => void;
}) {
  const [value, setValue] = useState("");
  // FR-UI-55: one answer post at a time, whether sent by the button or Enter in the form.
  const { busy, start } = useSingleFlight();
  const { clear } = useOutcome();
  const spec = answerSpec(placeholder);
  const error = checkField(spec, value);
  const id = "answer-value";
  const send = (): void => {
    void start(() => {
      clear();
      return performAction("answer authoring review", {
        package_id: draft.package_id,
        item_id: placeholder.item_id,
        value,
      }).then(
        (result) => onDone(result),
        (failure: unknown) =>
          onDone({
            action: "answer authoring review",
            error: failure instanceof Error ? failure.message : String(failure),
          }),
      );
    });
  };
  const label = placeholder.question
    ? placeholder.question
    : `Your answer for ${placeholderLocationLabel(placeholder.location, draft.items)}`;
  const reason =
    value.trim() === "" ? "Type your answer first."
      : error !== null ? "Fix your answer first." : null;
  const control = {
    id,
    "aria-describedby": describedBy(id, error),
    "aria-invalid": error !== null || undefined,
    value,
    onChange: (event: { target: { value: string } }) => setValue(event.target.value),
  };
  return (
    <div className="answer-form">
      <label htmlFor={id}>{label}</label>
      {!placeholder.question && placeholder.supply !== "" && (
        <p className="answer-supply">{placeholder.supply}</p>
      )}
      {spec.kind === "whole_number" ? (
        <input {...control} type="text" className="whole-number-input" placeholder="e.g. 6" />
      ) : spec.kind === "text" && (spec.maxLength ?? Number.POSITIVE_INFINITY) <= SINGLE_LINE_MAX ? (
        // VI-215: a short value (the approver's name, 1–80 characters) is one line.
        <input {...control} type="text" className="answer-line" />
      ) : (
        <textarea {...control} />
      )}
      <FormatLine id={formatIdFor(id)} spec={spec} />
      <FieldError id={errorIdFor(id)} error={error} />
      <p>
        <BusyButton
          className="button button-primary"
          disabled={reason !== null}
          busy={busy}
          onClick={send}
        >
          Send the answer
        </BusyButton>
        <DisabledReason reason={busy ? null : reason} />
      </p>
    </div>
  );
}

/** The answer's one definition (FR-UI-36, FR-AUTHOR-31): the kind and limits the read
 * serves beside the gap, so the format line and the field's check say the same range the
 * server re-checks. A gap the read gives no kind for is free text. */
/** A text answer up to this many characters is a single-line input (VI-215). */
const SINGLE_LINE_MAX = 120;

function answerSpec(placeholder: DraftPlaceholder): FieldSpec {
  const hint = (placeholder.answer_hint ?? "").replace(/\.\s*$/, "");
  if (
    placeholder.answer_kind === "whole_number" &&
    typeof placeholder.answer_min === "number" &&
    typeof placeholder.answer_max === "number"
  ) {
    return {
      kind: "whole_number",
      min: placeholder.answer_min,
      max: placeholder.answer_max,
      format: hint || undefined,
    };
  }
  if (placeholder.answer_kind === "yes_no") {
    return { kind: "text", format: hint || "Yes or no", pattern: /^(yes|no)$/i };
  }
  return {
    kind: "text",
    format: hint || FORMAT_FREE_TEXT,
    minLength: placeholder.answer_min ?? undefined,
    maxLength: placeholder.answer_max ?? undefined,
  };
}

/** One summary value, as the read serves it: the display text and, when the teacher
 * supplied it at review, the "your answer" marker (FR-UI-26). A score-levels array reads
 * as one line ("full loop (2), broken loop (0)"); an unanswered value's text is the
 * served "Not answered yet". */
function SummaryValue({ piece }: { piece: { value: unknown; source: string | null } }) {
  const value = piece.value;
  const text = value === null || value === undefined ? "Not answered yet"
    : Array.isArray(value)
      ? (value.every((entry) => typeof entry === "string")
        ? (value as string[]).join(", ")
        : asScoreLevels(value))
      : typeof value === "object" ? "Not answered yet"
      : String(value);
  return (
    <>
      {text}
      {piece.source === "your answer" && <span className="summary-source"> (your answer)</span>}
    </>
  );
}

/** The whole package (FR-CONSOLE-72, FR-UI-26): the summary the read serves, above the
 * Approve button and in its reading order — Test, Approved by, the grade table, the
 * questions with their points and the total, and how each question is scored. Every
 * value's source travels with it; an unanswered piece reads "Not answered yet" in place. */
function PackageSummaryView({ summary }: { summary: PackageSummary }) {
  const passRow = summary.grades.rows.find(
    (row) => row.grade.trim().toLowerCase() === "pass" && row.answered,
  );
  return (
    <section aria-label="The whole package" className="summary-section">
      <h3>The whole package</h3>
      <p className="summary-line">
        <strong>Test</strong> <span data-field="test-name"><SummaryValue piece={summary.test} /></span>
      </p>
      <p className="summary-line">
        <strong>Approved by</strong> <span data-field="approver"><SummaryValue piece={summary.approver} /></span>
      </p>
      {passRow ? (
        <p className="summary-line">
          <strong>Passing score</strong> <span data-field="passing-score">{String(passRow.lowest_total)} of {summary.grades.max}</span>
          {passRow.source === "your answer" && <span className="summary-source"> (your answer)</span>}
        </p>
      ) : summary.grades.rows.length > 0 ? (
        <div className="summary-line">
          <strong>The grades</strong>
          <ul className="summary-grades">
            {summary.grades.rows.map((row) => (
              <li key={row.grade}>
                {row.grade}: {row.answered ? `${String(row.lowest_total)} of ${summary.grades.max}` : "Not answered yet"}
                {row.source === "your answer" && <span className="summary-source"> (your answer)</span>}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="summary-line">
          <strong>The grades</strong> {summary.grades.value ?? "Not answered yet"}
        </p>
      )}
      <div className="summary-line">
        <strong>Questions</strong>
        <ul className="summary-questions">
          {summary.questions.map((question) => (
            <li key={question.number}>
              {question.number}. <SummaryValue piece={question.text} /> —{" "}
              <SummaryValue piece={question.points} />
              {question.points.answered ? (Number(question.points.value) === 1 ? " point" : " points") : ""},{" "}
              <SummaryValue piece={question.type} />
              {question.correct_option !== undefined && question.correct_option.answered && (
                <>
                  {" "}
                  — correct answer <SummaryValue piece={question.correct_option} />
                </>
              )}
            </li>
          ))}
        </ul>
        <p>
          {summary.points_complete
            ? `${summary.total_points} points in total`
            : "Not answered yet — the total waits on a question's points"}
        </p>
      </div>
      <div className="summary-line">
        <strong>How each question is scored</strong>
        <ul className="summary-scoring">
          {summary.questions.map((question) => (
            <li key={question.number}>
              {question.number}.{" "}
              {/* Several rubrics on one question: one line each, or their levels run together. */}
              {scoredLines(question.rubric).length === 0
                ? "No grading point yet"
                : scoredLines(question.rubric).map((line, index, all) => (
                    <span key={line.criterion_id}
                      className={all.length > 1 ? "scoring-line" : undefined}>
                      {line.correct_option !== undefined && (
                        <SummaryValue piece={line.correct_option} />
                      )}
                      {line.correct_option !== undefined && line.levels !== undefined && ", "}
                      {line.levels !== undefined && (
                        <SummaryValue piece={line.levels} />
                      )}
                      {index < all.length - 1 && ";"}
                    </span>
                  ))}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** The rubric lines that say something (VI-082): a composite line is marked through its
 * parts and carries neither a correct option nor levels of its own, so listing it gave the
 * "Q1. ;" summary. Only lines with a value of their own are read out. */
function scoredLines(rubric: SummaryQuestion["rubric"]): SummaryQuestion["rubric"] {
  const said = (piece: SummaryPiece | undefined): boolean =>
    piece !== undefined && piece.value !== null && piece.value !== undefined &&
    !(Array.isArray(piece.value) && piece.value.length === 0) && piece.value !== "";
  return rubric.filter((line) => said(line.correct_option) || said(line.levels));
}

/** Score levels as the summary carries them — `[{name, points, descriptor}]` — read as
 * one line: "full loop (2), broken loop (0)". A non-array reads as its served text. */
function asScoreLevels(value: unknown): string {
  if (!Array.isArray(value)) {
    return typeof value === "string" ? value : "";
  }
  return value
    .map((band: { name?: unknown; points?: unknown }) =>
      `${String(band.name ?? "")}${band.points !== null && band.points !== undefined ? ` (${String(band.points)})` : ""}`)
    .join(", ");
}

/** The gaps in one queue (FR-AUTHOR-31): the placeholder gaps, then the question-points
 * gaps the read serves beside them — same shape, same answer action. A gap whose question
 * waits on another answer first (FR-AUTHOR-32: a grade floor needs the questions' points)
 * counts toward the total but takes no turn until its wait clears. */
function questionQueue(draft: NonNullable<AuthoringDraftDoc["draft"]>): DraftPlaceholder[] {
  return [...draft.placeholders, ...(draft.points_questions ?? [])];
}

export function ReviewDraft({ packageId }: { packageId: string | null }) {
  const navigate = useNavigate();
  const action = useActionState();
  const read = useScreenRead<AuthoringDraftDoc>(
    "/api/v1/authoring/draft",
    packageId ? { package_id: packageId } : undefined,
    3000,
  );

  // FR-UI-54: the teacher's Change choices, kept outside the read's render so a re-poll
  // never drops them; approving sends the ones for lines still asked in the draft.
  const [scoringChoices, setScoringChoices] = useState<Record<string, string>>({});
  const chooseScoring = (criterionId: string, model: string): void => {
    setScoringChoices((current) => ({ ...current, [criterionId]: model }));
  };

  const approve = (draft: NonNullable<AuthoringDraftDoc["draft"]>): void => {
    const asked = new Set(
      draft.criteria
        .filter((criterion) => criterion.chosen_automatically === true && criterion.confirm === "ask")
        .map((criterion) => criterion.id),
    );
    const scoring = Object.fromEntries(
      Object.entries(scoringChoices).filter(([criterionId]) => asked.has(criterionId)),
    );
    action.open({
      title: "Approve and build the package",
      description:
        "The console will build the package from the draft as it stands and record the " +
        "approval. A built package never changes afterwards.",
      confirm: "Approve the package",
      action: "approve draft package",
      body: { package_id: draft.package_id, scoring },
    });
  };

  return (
    <ReadScreen title="Review the draft" subtitle="Check the draft and approve it." read={read}>
      {(data) => {
        const draft = data.draft;
        if (draft === null) {
          return (
            <p data-field="draft.checklist">
              No draft stands here yet. Make one from your documents on the{" "}
              <a href="#/package/author" onClick={() => navigate("/package/author")}>
                authoring screen
              </a>
              .
            </p>
          );
        }
        const gaps = questionQueue(draft);
        const answerable = gaps.filter((gap) => (gap.waiting_on?.length ?? 0) === 0);
        const waiting = gaps.filter((gap) => (gap.waiting_on?.length ?? 0) > 0);
        const current: DraftPlaceholder | null = answerable.length > 0
          ? answerable[0] ?? null
          : null;
        const published = draft.published ?? null;
        return (
          <>
            {published !== null && (
              <div className="outcome-banner outcome-done">
                <CircleCheck size={18} aria-hidden="true" />
                <p role="status" className="action-outcome">
                  <strong className="outcome-what">{published.detail}</strong>
                </p>
              </div>
            )}
            <div className="review-layout">
              <aside className="review-rail" aria-label="Before you approve"
                data-field="draft.checklist">
                <h2>Before you approve</h2>
                <p className="rail-open" data-field="open-questions">
                  {gaps.length === 0
                    ? "No open questions"
                    : `${plural(gaps.length, "open question")}`}
                </p>
                {draft.summary !== undefined && <PackageSummaryView summary={draft.summary} />}
                <section aria-label="Approval" className="approve-section">
                  {published !== null ? (
                    <button
                      type="button"
                      className="button button-primary"
                      onClick={() => navigate(published.next.route)}
                    >
                      {published.next.label}
                    </button>
                  ) : gaps.length > 0 ? (
                    <>
                      {/* A disabled control cannot be the page's primary; the open
                          question's Send is. */}
                      <button type="button" className="button" disabled
                        aria-describedby="approve-reason">
                        Approve the package
                      </button>
                      <DisabledReason
                        id="approve-reason"
                        reason={`The package cannot be approved yet. ${missingPiecesLabel(gaps.length)} still stand in the draft. Answer them under A few questions before you approve, then approve.`}
                      />
                    </>
                  ) : (
                    <button
                      type="button"
                      className="button button-primary"
                      onClick={() => approve(draft)}
                    >
                      Approve the package
                    </button>
                  )}
                </section>
              </aside>
              <div className="review-content">
                <section aria-label="Questions to answer" className="gaps-section">
                  <h2>A few questions before you approve</h2>
                  {current === null && gaps.length === 0 ? (
                    <p>None — the draft is ready to approve.</p>
                  ) : current === null ? (
                    <>
                      {/* Every standing question waits on another answer first: each names
                          itself in its own served words and opens once its wait clears (the
                          read's next poll). No input here — the answer's range is not known
                          yet, which the question's own hint says. */}
                      {waiting.map((gap) => (
                        <div key={gap.item_id} className="answer-form">
                          <label>{gap.question}</label>
                          <p className="answer-supply">{gap.answer_hint}</p>
                        </div>
                      ))}
                    </>
                  ) : (
                    <>
                      <p>
                        Question {answerable.indexOf(current) + 1} of {answerable.length}.
                      </p>
                      <AnswerForm
                        key={current.item_id}
                        placeholder={current}
                        draft={draft}
                        onDone={(result) => {
                          action.finish(result);
                          // The answer either landed (the read's next poll asks the next
                          // question) or was not accepted (the console's own wording says
                          // so) — either way the form closes.
                        }}
                      />
                    </>
                  )}
                </section>
                <ListedScoringLines draft={draft} />
                <DraftOutline
                  draft={draft}
                  scoringChoices={scoringChoices}
                  onChooseScoring={chooseScoring}
                />
                <section aria-label="Start again" className="redraft-section">
                  <h2>Not what you meant?</h2>
                  <p>
                    You can make the draft again from your documents. The answers you
                    already gave are kept where the content still matches, and you will be
                    asked to confirm the kept ones.
                  </p>
                  <button
                    type="button"
                    className="button"
                    onClick={() => navigate("/package/author?view=upload")}
                  >
                    Re-draft from my documents
                  </button>{" "}
                  {published === null && (
                    <button
                      type="button"
                      className="button"
                      onClick={() => action.open(startFreshAction([draft.package_id]))}
                    >
                      Start fresh
                    </button>
                  )}{" "}
                  <a
                    href="#/package/edit"
                    onClick={() => navigate("/package/edit")}
                    className="stage-action"
                  >
                    Edit the draft instead
                  </a>
                </section>
              </div>
            </div>
            {action.pending !== null && (
              <ConfirmDialog
                pending={action.pending}
                onClose={action.close}
                onDone={(result) => {
                  const fresh = action.pending?.action === "discard draft package";
                  action.finish(result);
                  if (fresh && result.refused !== true && result.error === undefined) {
                    navigate("/package/author");
                  }
                }}
              />
            )}
          </>
        );
      }}
    </ReadScreen>
  );
}
