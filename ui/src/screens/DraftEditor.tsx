import { useMemo, useRef, useState, type DragEvent, type KeyboardEvent } from "react";
import { ArrowDown, ArrowUp, GripVertical, Plus } from "lucide-react";
import {
  performAction,
  type AuthoringDraftDoc,
  type DraftCriterion,
  type DraftQuestion,
  type ImpactDoc,
} from "../api";
import { ConfirmDialog, useActionState, useDialogKeys } from "../components/Confirm";
import { BusyButton, DisabledReason, textOutcome, useOutcome } from "../components/Outcome";
import {
  describedBy,
  errorIdFor,
  FieldError,
  FormatLine,
  formatIdFor,
} from "../components/Field";
import { ReadScreen } from "../components/ReadScreen";
import { useNavigate } from "../navigate";
import { useScreenRead, type ScreenRead } from "../useScreenRead";
import {
  checkField,
  entityStateLabel,
  entryFieldLabel,
  fillFieldFirst,
  fixFieldFirst,
  FORMAT_CHOOSE_ONE,
  FORMAT_EXPECTED_ANSWER,
  FORMAT_GRADED_QUESTION,
  FORMAT_KEY_OPTIONS,
  FORMAT_OPTION_LETTER,
  FORMAT_OPTION_WORDS,
  FORMAT_QUESTION_TEXT,
  FORMAT_REUSE_LEVELS,
  QUESTION_POINTS,
  questionTypeLabel,
} from "../wizard/vocabulary";
import { Button, Disclosure, IconButton, InfoTip, Menu, StatusPill } from "../components/ui";
import { plural } from "../components/ui/format";
import { draftPointName, draftQuestionTitle } from "./ReviewDraft";
import "../styles/screens/draft-editor.css";

/**
 * The editor (FR-UI-13, FR-UI-84): a list–detail over the draft's structure. The left list
 * holds the questions and grading points; the right pane edits **one** item. Every edit
 * works against the enumerated structured-edit surface — one operation at a time, each
 * through `edit draft package`. A field change is saved into "Your changes" and listed in
 * the teacher's language before the save is confirmed; reorders apply at once. The score
 * levels are band selections only, so no numeric entry ever stands on them, and a published
 * package's impact comes from the impact read before any edit begins. Validation renders
 * next to the field it is about, in the same vocabulary.
 */

type Draft = NonNullable<AuthoringDraftDoc["draft"]>;

/** One saved-but-not-sent change: the enumerated operation and its body, plus the
 * teacher-language line "Your changes" shows before the save. */
interface StagedOp {
  key: number;
  label: string;
  body: Record<string, unknown>;
}

/** What the right pane edits: one question, one grading point, or a new one. */
type Selection =
  | { kind: "question"; id: string }
  | { kind: "criterion"; id: string }
  | { kind: "add-question" }
  | { kind: "add-criterion" };

type StageFn = (label: string, body: Record<string, unknown>) => void;
type ApplyFn = (body: Record<string, unknown>) => void;

const QUESTION_TYPES = ["mcq", "mixed", "open"] as const;

/** The issues the draft already carries that are about one entry, so each renders next
 * to that entry's own form. */
function issuesFor(
  issues: { field: string; message: string }[],
  kind: string,
  id: string,
): { field: string; message: string }[] {
  const prefix = `${kind} '${id}'`;
  return issues.filter((issue) => issue.field.startsWith(prefix));
}

/** The dedupe key a change carries: editing the same field of the same entry twice
 * replaces the earlier change rather than listing two contradictory ones. */
function dedupeKey(body: Record<string, unknown>): string | null {
  const operation = typeof body.operation === "string" ? body.operation : "";
  if (operation === "edit question" || operation === "edit criterion") {
    const field = typeof body.field === "string" ? body.field : "";
    return `${operation}:${String(body.item_id)}:${field}`;
  }
  if (operation === "add option" || operation === "remove option") {
    return `${operation}:${String(body.item_id)}:${String(body.letter)}`;
  }
  return null;
}

/** The points a grading point shows: its own, or — when the draft stores none on it — the
 * most its score levels carry, so the field shows a value rather than an empty-looking
 * placeholder (VI-227). */
function criterionBaselinePoints(criterion: DraftCriterion): number | null {
  if (criterion.points !== null) return criterion.points;
  const carried = criterion.score_levels
    .map((band) => band.points)
    .filter((points): points is number => typeof points === "number");
  return carried.length === 0 ? null : Math.max(...carried);
}

// --- the panes' content keys -----------------------------------------------------------------

/** A question pane's React key: the entry's id **and** the server values the pane's form
 * fields initialize from. The pane keeps its edits in local state, so keying on the id
 * alone would let a refreshed read arrive with new server values while the form still
 * showed the old ones — and saving from that stale form would silently revert the
 * just-saved change. A changed server value changes the key, which remounts the pane. */
function questionCardKey(question: DraftQuestion): string {
  return [
    question.id,
    question.text,
    question.type,
    question.points === null ? "" : String(question.points),
    question.model_answer ?? "",
    question.options.join(","),
  ].join("|");
}

/** The grading-point pane's key, for the same reason: its form initializes from the
 * criterion's question, points, key and score levels, so all of them belong in it. */
function criterionCardKey(criterion: DraftCriterion): string {
  return [
    criterion.id,
    criterion.question,
    criterion.points === null ? "" : String(criterion.points),
    criterion.key === undefined || criterion.key === null
      ? "" : JSON.stringify(criterion.key),
    criterion.score_levels.map((band) => `${band.name}:${band.points}`).join(","),
  ].join("|");
}

// --- the pane's head: name, reorder, overflow -------------------------------------------------

function PaneHead({
  name,
  index,
  count,
  moveOperation,
  itemId,
  onApplyNow,
  menuItems,
  tip,
}: {
  name: string;
  index: number;
  count: number;
  moveOperation: "move question" | "move criterion";
  itemId: string;
  onApplyNow: ApplyFn;
  menuItems: { label: string; onSelect: () => void; danger?: boolean }[];
  tip: React.ReactNode;
}) {
  return (
    <div className="editor-pane-head">
      <h2>{name}</h2>
      <span className="editor-pane-tools">
        <InfoTip label={`About ${name}`}>{tip}</InfoTip>
        <IconButton
          label="Move up"
          disabled={index === 0}
          onClick={() => onApplyNow({ operation: moveOperation, item_id: itemId, position: index })}
        >
          <ArrowUp size={16} aria-hidden="true" />
        </IconButton>
        <IconButton
          label="Move down"
          disabled={index === count - 1}
          onClick={() => onApplyNow({ operation: moveOperation, item_id: itemId, position: index + 2 })}
        >
          <ArrowDown size={16} aria-hidden="true" />
        </IconButton>
        <Menu label={`More actions for ${name}`} items={menuItems} />
      </span>
    </div>
  );
}

function IssueLines({ issues }: { issues: { field: string; message: string }[] }) {
  return (
    <>
      {issues.map((issue, i) => (
        <p key={i} className="field-error">
          {entryFieldLabel(issue.field)} — {issue.message}
        </p>
      ))}
    </>
  );
}

// --- the question pane ------------------------------------------------------------------------

function QuestionPane({
  question,
  name,
  index,
  count,
  issues,
  onStage,
  onApplyNow,
  onDelete,
}: {
  question: DraftQuestion;
  name: string;
  index: number;
  count: number;
  issues: { field: string; message: string }[];
  onStage: StageFn;
  onApplyNow: ApplyFn;
  onDelete: StageFn;
}) {
  const initialType = QUESTION_TYPES.includes(question.type as (typeof QUESTION_TYPES)[number])
    ? question.type : "open";
  const [text, setText] = useState(question.text);
  const [type, setType] = useState(initialType);
  const [points, setPoints] = useState(question.points === null ? "" : String(question.points));
  const pointsError = checkField(QUESTION_POINTS, points);
  const [answer, setAnswer] = useState(question.model_answer ?? "");
  const [newLetter, setNewLetter] = useState("");
  const [newLabel, setNewLabel] = useState("");
  const withOptions = question.options.length > 0 || type === "mcq" || type === "mixed";
  const optionReady = newLetter.trim() !== "" && newLabel.trim() !== "";

  const changed =
    text !== question.text ||
    type !== question.type ||
    (points !== "" && Number(points) !== question.points) ||
    answer !== (question.model_answer ?? "") ||
    optionReady;

  const save = (): void => {
    if (text !== question.text) {
      onStage(
        `${name} — the question text: "${question.text}" becomes "${text}"`,
        { operation: "edit question", item_id: question.id, field: "text", value: text },
      );
    }
    if (type !== question.type) {
      onStage(
        `${name} — the question type: ${questionTypeLabel(question.type)} becomes ${questionTypeLabel(type)}`,
        { operation: "edit question", item_id: question.id, field: "type", value: type },
      );
    }
    if (points !== "" && Number(points) !== question.points) {
      onStage(
        `${name} — the points: ${question.points ?? "none"} becomes ${Number(points)}`,
        { operation: "edit question", item_id: question.id, field: "points", value: Number(points) },
      );
    }
    if (answer !== (question.model_answer ?? "")) {
      onStage(
        `${name} — the expected answer: "${question.model_answer ?? "(none)"}" becomes "${answer}"`,
        { operation: "edit question", item_id: question.id, field: "model_answer", value: answer },
      );
    }
    if (optionReady) {
      const letter = newLetter.trim().toUpperCase();
      onStage(
        `${name} — added option ${letter}: "${newLabel.trim()}"`,
        { operation: "add option", item_id: question.id, letter, label: newLabel.trim() },
      );
    }
    setText(question.text);
    setType(initialType);
    setPoints(question.points === null ? "" : String(question.points));
    setAnswer(question.model_answer ?? "");
    setNewLetter("");
    setNewLabel("");
  };

  const menuItems = [
    ...question.options.map((letter) => ({
      label: `Remove option ${letter}`,
      onSelect: () => onStage(
        `${name} — removed option ${letter}`,
        { operation: "remove option", item_id: question.id, letter },
      ),
    })),
    {
      label: "Remove this question",
      danger: true,
      onSelect: () => onDelete(
        `${name} — removed, with the grading points that grade it`,
        { operation: "delete question", item_id: question.id },
      ),
    },
  ];

  return (
    <div className="editor-card" data-field="editor-question">
      <PaneHead
        name={name}
        index={index}
        count={count}
        moveOperation="move question"
        itemId={question.id}
        onApplyNow={onApplyNow}
        menuItems={menuItems}
        tip={
          <>
            Save change puts your edit in Your changes; nothing reaches the draft until you
            review and save them. Moving a question applies at once.
          </>
        }
      />
      <IssueLines issues={issues} />
      <label htmlFor={`q-text-${index}`}>The question</label>
      <textarea
        id={`q-text-${index}`} aria-describedby={formatIdFor(`q-text-${index}`)}
        data-field="question-text"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <FormatLine id={formatIdFor(`q-text-${index}`)} spec={FORMAT_QUESTION_TEXT} />
      <div className="editor-field-row">
        <span>
          <label htmlFor={`q-type-${index}`}>The question type</label>
          <select
            id={`q-type-${index}`} aria-describedby={formatIdFor(`q-type-${index}`)}
            data-field="question-type"
            value={type}
            onChange={(event) => setType(event.target.value)}
          >
            {QUESTION_TYPES.map((value) => (
              <option key={value} value={value}>
                {questionTypeLabel(value)}
              </option>
            ))}
          </select>
          <FormatLine id={formatIdFor(`q-type-${index}`)} spec={FORMAT_CHOOSE_ONE} />
        </span>
        <span>
          <label htmlFor={`q-points-${index}`}>The points</label>
          <input
            id={`q-points-${index}`} aria-describedby={describedBy(`q-points-${index}`, pointsError)}
            data-field="question-points"
            className="input-xs"
            type="text"
            aria-invalid={pointsError !== null || undefined}
            value={points}
            onChange={(event) => setPoints(event.target.value)}
          />
          <FormatLine id={formatIdFor(`q-points-${index}`)} spec={QUESTION_POINTS} />
          <FieldError id={errorIdFor(`q-points-${index}`)} error={pointsError} />
        </span>
      </div>
      <label htmlFor={`q-answer-${index}`}>The expected answer</label>
      <textarea
        id={`q-answer-${index}`} aria-describedby={formatIdFor(`q-answer-${index}`)}
        data-field="question-answer"
        value={answer}
        onChange={(event) => setAnswer(event.target.value)}
      />
      <FormatLine id={formatIdFor(`q-answer-${index}`)} spec={FORMAT_EXPECTED_ANSWER} />
      {withOptions && (
        <div className="editor-options">
          <h3>The answer options</h3>
          {question.options.length > 0 ? (
            <ul>
              {question.options.map((letter) => (
                <li key={letter} data-field="question-option">
                  {letter}. {question.option_labels?.[letter] ?? ""}
                </li>
              ))}
            </ul>
          ) : (
            <p className="editor-card-note">No options yet.</p>
          )}
          <div className="editor-field-row">
            <span>
              <label htmlFor={`q-newletter-${index}`}>New option's letter</label>
              <input
                id={`q-newletter-${index}`} aria-describedby={formatIdFor(`q-newletter-${index}`)}
                className="input-xs"
                type="text"
                maxLength={1}
                size={2}
                value={newLetter}
                onChange={(event) => setNewLetter(event.target.value)}
              />
              <FormatLine id={formatIdFor(`q-newletter-${index}`)} spec={FORMAT_OPTION_LETTER} />
            </span>
            <span className="editor-grow">
              <label htmlFor={`q-newlabel-${index}`}>What the option says</label>
              <input
                id={`q-newlabel-${index}`} aria-describedby={formatIdFor(`q-newlabel-${index}`)}
                type="text"
                value={newLabel}
                onChange={(event) => setNewLabel(event.target.value)}
              />
              <FormatLine id={formatIdFor(`q-newlabel-${index}`)} spec={FORMAT_OPTION_WORDS} />
            </span>
          </div>
        </div>
      )}
      <p className="editor-card-actions">
        <Button
          variant="primary"
          onClick={save}
          disabled={!changed || pointsError !== null}
          reason={pointsError !== null ? fixFieldFirst("The points") : "Change a field first."}
        >
          Save change
        </Button>
      </p>
    </div>
  );
}

// --- the grading-point pane ----------------------------------------------------------------------

function CriterionPane({
  draft,
  criterion,
  name,
  index,
  count,
  issues,
  onStage,
  onApplyNow,
  onDelete,
}: {
  draft: Draft;
  criterion: DraftCriterion;
  name: string;
  index: number;
  count: number;
  issues: { field: string; message: string }[];
  onStage: StageFn;
  onApplyNow: ApplyFn;
  onDelete: StageFn;
}) {
  const items = draft.items;
  const criteria = draft.criteria;
  const owner = items.find((question) => question.id === criterion.question);
  const baseline = criterionBaselinePoints(criterion);
  const [questionId, setQuestionId] = useState(criterion.question);
  const [points, setPoints] = useState(baseline === null ? "" : String(baseline));
  const pointsError = checkField(QUESTION_POINTS, points);
  const [copyFrom, setCopyFrom] = useState("");

  const pointsChanged = points !== "" && Number(points) !== baseline;
  const changed = questionId !== criterion.question || pointsChanged || copyFrom !== "";

  const save = (): void => {
    if (questionId !== criterion.question) {
      onStage(
        `${name} — now grades ${draftQuestionTitle(draft, questionId)}`,
        { operation: "edit criterion", item_id: criterion.id, field: "question", value: questionId },
      );
    }
    if (pointsChanged) {
      onStage(
        `${name} — the points: ${criterion.points ?? "none"} becomes ${Number(points)}`,
        { operation: "edit criterion", item_id: criterion.id, field: "points", value: Number(points) },
      );
    }
    // The score levels are band selections only (`FR-UI-13`: no numeric entry, ever):
    // the teacher picks a set the draft already carries, and the set travels to the
    // server exactly as the read showed it.
    const source = criteria.find((entry) => entry.id === copyFrom);
    if (source !== undefined) {
      onStage(
        `${name} — the score levels become the levels of ${draftPointName(draft, source)}`,
        {
          operation: "edit criterion", item_id: criterion.id, field: "bands",
          value: source.score_levels.map((band) => ({
            name: band.name, points: band.points, descriptor: band.descriptor,
          })),
        },
      );
    }
    setQuestionId(criterion.question);
    setPoints(baseline === null ? "" : String(baseline));
    setCopyFrom("");
  };

  const setKey = (letters: string[]): void => {
    onStage(
      `${name} — the answer key: ${letters.join(", ")}`,
      { operation: "edit criterion", item_id: criterion.id, field: "key", value: letters },
    );
  };

  const chosenKey = criterion.key === undefined || criterion.key === null
    ? []
    : Array.isArray(criterion.key) ? criterion.key : [String(criterion.key)];

  return (
    <div className="editor-card" data-field="editor-criterion">
      <PaneHead
        name={name}
        index={index}
        count={count}
        moveOperation="move criterion"
        itemId={criterion.id}
        onApplyNow={onApplyNow}
        menuItems={[{
          label: "Remove this grading point",
          danger: true,
          onSelect: () => onDelete(
            `${name} — removed`,
            { operation: "delete criterion", item_id: criterion.id },
          ),
        }]}
        tip={
          <>
            The score levels are chosen, never typed: pick a set the draft already carries.
            To add a brand-new level, answer the draft's missing pieces on the review screen.
            Setting an answer key replaces the score levels; a graded point's score levels
            replace the key.
          </>
        }
      />
      <IssueLines issues={issues} />
      <div className="editor-field-row">
        <span>
          <label htmlFor={`c-question-${index}`}>The question it grades</label>
          <select
            id={`c-question-${index}`} aria-describedby={formatIdFor(`c-question-${index}`)}
            data-field="criterion-question"
            value={questionId}
            onChange={(event) => setQuestionId(event.target.value)}
          >
            {items.map((question) => (
              <option key={question.id} value={question.id}>
                {draftQuestionTitle(draft, question.id)}
              </option>
            ))}
          </select>
          <FormatLine id={formatIdFor(`c-question-${index}`)} spec={FORMAT_GRADED_QUESTION} />
        </span>
        <span>
          <label htmlFor={`c-points-${index}`}>The points</label>
          <input
            id={`c-points-${index}`} aria-describedby={describedBy(`c-points-${index}`, pointsError)}
            data-field="criterion-points"
            className="input-xs"
            type="text"
            aria-invalid={pointsError !== null || undefined}
            value={points}
            onChange={(event) => setPoints(event.target.value)}
          />
          <FormatLine id={formatIdFor(`c-points-${index}`)} spec={QUESTION_POINTS} />
          <FieldError id={errorIdFor(`c-points-${index}`)} error={pointsError} />
        </span>
      </div>
      {owner !== undefined && owner.options.length > 0 && (
        <div className="editor-options">
          <h3>The answer key</h3>
          {chosenKey.length > 0 && (
            <p className="editor-card-note" data-field="criterion-key">Chosen now: {chosenKey.join(", ")}</p>
          )}
          {owner.options.map((letter) => (
            <p key={letter} className="editor-check">
              <label>
                <input
                  type="checkbox"
                  aria-describedby={formatIdFor(`c-key-${index}`)}
                  checked={chosenKey.includes(letter)}
                  onChange={(event) => {
                    const next = event.target.checked
                      ? [...chosenKey.filter((item) => item !== letter), letter].sort()
                      : chosenKey.filter((item) => item !== letter);
                    if (next.length > 0) {
                      setKey(next);
                    }
                  }}
                />{" "}
                {letter}. {owner.option_labels?.[letter] ?? ""}
              </label>
            </p>
          ))}
          <FormatLine id={formatIdFor(`c-key-${index}`)} spec={FORMAT_KEY_OPTIONS} />
        </div>
      )}
      <div className="editor-options">
        <h3>The score levels</h3>
        {criterion.score_levels.length > 0 ? (
          <ul>
            {criterion.score_levels.map((band) => (
              <li key={band.name} data-field="criterion-level">
                {band.name} — {plural(band.points, "point")}
                {band.descriptor !== "" ? ` — ${band.descriptor}` : ""}
              </li>
            ))}
          </ul>
        ) : (
          <p className="editor-card-note">No score levels yet.</p>
        )}
        <label htmlFor={`c-bands-${index}`}>Use the score levels of</label>
        <select
          id={`c-bands-${index}`} aria-describedby={formatIdFor(`c-bands-${index}`)}
          value={copyFrom}
          onChange={(event) => setCopyFrom(event.target.value)}
        >
          <option value="">(choose a grading point)</option>
          {criteria
            .filter((entry) => entry.id !== criterion.id && entry.score_levels.length > 0)
            .map((entry) => (
              <option key={entry.id} value={entry.id}>
                {draftPointName(draft, entry)}
              </option>
            ))}
        </select>
        <FormatLine id={formatIdFor(`c-bands-${index}`)} spec={FORMAT_REUSE_LEVELS} />
      </div>
      <p className="editor-card-actions">
        <Button
          variant="primary"
          onClick={save}
          disabled={!changed || pointsError !== null}
          reason={pointsError !== null ? fixFieldFirst("The points") : "Change a field first."}
        >
          Save change
        </Button>
      </p>
    </div>
  );
}

// --- the add panes ------------------------------------------------------------------------------

/** A new question's form: saved as one "add question" operation, with its options when the
 * teacher wrote any. */
function AddQuestionPane({ onStage }: { onStage: StageFn }) {
  const [text, setText] = useState("");
  const [type, setType] = useState("open");
  const [points, setPoints] = useState("");
  const pointsError = checkField(QUESTION_POINTS, points);
  const [answer, setAnswer] = useState("");
  const [labels, setLabels] = useState<string[]>(["", "", "", ""]);
  const LETTERS = ["A", "B", "C", "D"];
  const options = labels
    .map((label, index) => [LETTERS[index] ?? "", label] as const)
    .filter(([, label]) => label.trim() !== "");
  const add = (): void => {
    onStage(
      `Added a question: "${text.trim()}"`,
      {
        operation: "add question",
        text: text.trim(),
        type,
        ...(points !== "" ? { points: Number(points) } : {}),
        ...(options.length > 0
          ? { options: Object.fromEntries(options.map(([letter, label]) => [letter, label.trim()])) }
          : {}),
        ...(answer.trim() !== "" ? { model_answer: answer.trim() } : {}),
      },
    );
    setText("");
    setType("open");
    setPoints("");
    setAnswer("");
    setLabels(["", "", "", ""]);
  };
  return (
    <div className="editor-card" data-field="editor-add-question">
      <div className="editor-pane-head">
        <h2>Add a question</h2>
      </div>
      <label htmlFor="add-q-text">The question</label>
      <textarea
        id="add-q-text" aria-describedby={formatIdFor("add-q-text")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <FormatLine id={formatIdFor("add-q-text")} spec={FORMAT_QUESTION_TEXT} />
      <div className="editor-field-row">
        <span>
          <label htmlFor="add-q-type">The question type</label>
          <select id="add-q-type" aria-describedby={formatIdFor("add-q-type")} value={type} onChange={(event) => setType(event.target.value)}>
            {QUESTION_TYPES.map((value) => (
              <option key={value} value={value}>
                {questionTypeLabel(value)}
              </option>
            ))}
          </select>
          <FormatLine id={formatIdFor("add-q-type")} spec={FORMAT_CHOOSE_ONE} />
        </span>
        <span>
          <label htmlFor="add-q-points">The points</label>
          <input
            id="add-q-points" aria-describedby={describedBy("add-q-points", pointsError)}
            className="input-xs"
            type="text"
            aria-invalid={pointsError !== null || undefined}
            value={points}
            onChange={(event) => setPoints(event.target.value)}
          />
          <FormatLine id={formatIdFor("add-q-points")} spec={QUESTION_POINTS} />
          <FieldError id={errorIdFor("add-q-points")} error={pointsError} />
        </span>
      </div>
      <label htmlFor="add-q-answer">The expected answer</label>
      <textarea
        id="add-q-answer" aria-describedby={formatIdFor("add-q-answer")}
        value={answer}
        onChange={(event) => setAnswer(event.target.value)}
      />
      <FormatLine id={formatIdFor("add-q-answer")} spec={FORMAT_EXPECTED_ANSWER} />
      {type !== "open" && (
        <div className="editor-options">
          <h3>The answer options</h3>
          {LETTERS.map((letter, index) => (
            <p key={letter}>
              <label htmlFor={`add-q-opt-${letter}`}>{letter}</label>{" "}
              <input
                id={`add-q-opt-${letter}`} aria-describedby={formatIdFor(`add-q-opt-${letter}`)}
                type="text"
                value={labels[index] ?? ""}
                onChange={(event) => setLabels(labels.map((item, i) =>
                  i === index ? event.target.value : item))}
              />
              <FormatLine id={formatIdFor(`add-q-opt-${letter}`)} spec={FORMAT_OPTION_WORDS} />
            </p>
          ))}
        </div>
      )}
      <p className="editor-card-actions">
        <Button
          variant="primary"
          disabled={text.trim() === "" || pointsError !== null}
          onClick={add}
          reason={
            text.trim() === "" ? fillFieldFirst("The question")
              : pointsError !== null ? fixFieldFirst("The points") : null
          }
        >
          Save change
        </Button>
      </p>
    </div>
  );
}

/** A new grading point's form. A grading point grades one question by one of two shapes,
 * and the server's `add criterion` takes exactly those two: by the question's answer key
 * (the chosen options, with the points a right answer carries) or by a set of score levels
 * the draft already carries — copied, never typed, because the score levels are band
 * selections only (`FR-UI-13`). When the question carries no options and the draft carries
 * no score levels, neither shape can stand, and the form says where score levels come from
 * rather than taking a grading point it could not grade with. */
function AddCriterionPane({ draft, onStage }: { draft: Draft; onStage: StageFn }) {
  const items = draft.items;
  const [questionId, setQuestionId] = useState(items[0]?.id ?? "");
  const [points, setPoints] = useState("");
  const pointsError = checkField(QUESTION_POINTS, points);
  const [copyFrom, setCopyFrom] = useState("");
  const [keyLetters, setKeyLetters] = useState<string[]>([]);
  const owner = items.find((question) => question.id === questionId);
  const withLevels = draft.criteria.filter((entry) => entry.score_levels.length > 0);
  const keyPossible = owner !== undefined && owner.options.length > 0;
  const [shape, setShape] = useState<"key" | "levels">(keyPossible ? "key" : "levels");
  const by = keyPossible && (shape === "key" || withLevels.length === 0) ? "key" : "levels";
  const title = draftQuestionTitle(draft, questionId);

  const add = (): void => {
    if (by === "key") {
      if (owner === undefined || keyLetters.length === 0) return;
      const letters = [...keyLetters].sort();
      onStage(
        `Added a grading point for ${title} — graded by its answer key: ${letters.join(", ")}`,
        {
          operation: "add criterion",
          question: questionId,
          key: letters,
          ...(points !== "" ? { points: Number(points) } : {}),
        },
      );
      setKeyLetters([]);
      setPoints("");
      return;
    }
    const source = withLevels.find((entry) => entry.id === copyFrom);
    if (source === undefined) return;
    onStage(
      `Added a grading point for ${title} — graded by the score levels of ${draftPointName(draft, source)}`,
      {
        operation: "add criterion",
        question: questionId,
        bands: source.score_levels.map((band) => ({
          name: band.name, points: band.points, descriptor: band.descriptor,
        })),
      },
    );
    setCopyFrom("");
  };

  const head = (
    <div className="editor-pane-head">
      <h2>Add a grading point</h2>
    </div>
  );
  if (items.length === 0) {
    return (
      <div className="editor-card" data-field="editor-add-criterion">
        {head}
        <p className="editor-card-note">A grading point grades one of the questions. Add a question first.</p>
      </div>
    );
  }
  const reason = by === "key"
    ? keyLetters.length === 0 ? "Tick at least one correct option first."
      : pointsError !== null ? fixFieldFirst("The points a right answer carries") : null
    : copyFrom === "" ? fillFieldFirst("Use the score levels of") : null;
  return (
    <div className="editor-card" data-field="editor-add-criterion">
      {head}
      <label htmlFor="add-c-question">The question it grades</label>
      <select
        id="add-c-question" aria-describedby={formatIdFor("add-c-question")}
        value={questionId}
        onChange={(event) => setQuestionId(event.target.value)}
      >
        {items.map((question) => (
          <option key={question.id} value={question.id}>
            {draftQuestionTitle(draft, question.id)}
          </option>
        ))}
      </select>
      <FormatLine id={formatIdFor("add-c-question")} spec={FORMAT_GRADED_QUESTION} />
      {keyPossible && withLevels.length > 0 && (
        <>
          <label htmlFor="add-c-shape">How it is graded</label>
          <select
            id="add-c-shape" aria-describedby={formatIdFor("add-c-shape")}
            value={by}
            onChange={(event) => setShape(event.target.value === "key" ? "key" : "levels")}
          >
            <option value="key">By its answer key</option>
            <option value="levels">By score levels</option>
          </select>
          <FormatLine id={formatIdFor("add-c-shape")} spec={FORMAT_CHOOSE_ONE} />
        </>
      )}
      {keyPossible && by === "key" && owner !== undefined && (
        <div className="editor-options">
          <h3>Grade it by its answer key</h3>
          {owner.options.map((letter) => (
            <p key={letter} className="editor-check">
              <label>
                <input
                  type="checkbox"
                  aria-describedby={formatIdFor("add-c-key")}
                  checked={keyLetters.includes(letter)}
                  onChange={(event) =>
                    setKeyLetters(event.target.checked
                      ? [...keyLetters, letter]
                      : keyLetters.filter((item) => item !== letter))}
                />{" "}
                {letter}. {owner.option_labels?.[letter] ?? ""}
              </label>
            </p>
          ))}
          <FormatLine id={formatIdFor("add-c-key")} spec={FORMAT_KEY_OPTIONS} />
          <label htmlFor="add-c-points">The points a right answer carries</label>
          <input
            id="add-c-points" aria-describedby={describedBy("add-c-points", pointsError)}
            className="input-xs"
            type="text"
            aria-invalid={pointsError !== null || undefined}
            value={points}
            onChange={(event) => setPoints(event.target.value)}
          />
          <FormatLine id={formatIdFor("add-c-points")} spec={QUESTION_POINTS} />
          <FieldError id={errorIdFor("add-c-points")} error={pointsError} />
        </div>
      )}
      {by === "levels" && withLevels.length > 0 && (
        <div className="editor-options">
          <h3>Grade it by score levels</h3>
          <label htmlFor="add-c-bands">Use the score levels of</label>
          <select
            id="add-c-bands" aria-describedby={formatIdFor("add-c-bands")}
            value={copyFrom}
            onChange={(event) => setCopyFrom(event.target.value)}
          >
            <option value="">(choose a grading point)</option>
            {withLevels.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {draftPointName(draft, entry)}
              </option>
            ))}
          </select>
          <FormatLine id={formatIdFor("add-c-bands")} spec={FORMAT_REUSE_LEVELS} />
        </div>
      )}
      {!keyPossible && withLevels.length === 0 ? (
        <p className="editor-card-note">
          A written question is graded by score levels, and this draft carries none to copy.
          Score levels come from your documents: start the draft from your files on the
          authoring screen, or give the question answer choices and grade it by its key.
        </p>
      ) : (
        <p className="editor-card-actions">
          <Button variant="primary" disabled={reason !== null} reason={reason} onClick={add}>
            Save change
          </Button>
        </p>
      )}
    </div>
  );
}

// --- the outline (the left list) ------------------------------------------------------------------

interface OutlineRow {
  id: string;
  name: string;
  detail: string;
  points: number | null;
  issues: number;
  changed: boolean;
}

/** One list of the outline as a listbox: a click or Enter selects the row into the pane,
 * the arrow keys move between rows, and a row drags onto another to reorder (the ↑/↓
 * buttons in the pane do the same from the keyboard). */
function OutlineList({
  label,
  kind,
  rows,
  selected,
  onSelect,
  onReorder,
}: {
  label: string;
  kind: "question" | "criterion";
  rows: OutlineRow[];
  selected: string | null;
  onSelect: (id: string) => void;
  onReorder: (id: string, position: number) => void;
}) {
  const [dragging, setDragging] = useState<string | null>(null);
  const listRef = useRef<HTMLUListElement | null>(null);
  const focusRow = (index: number): void => {
    const row = rows[(index + rows.length) % rows.length];
    if (row === undefined) return;
    onSelect(row.id);
    listRef.current?.querySelectorAll<HTMLLIElement>("[role=option]")[(index + rows.length) % rows.length]?.focus();
  };
  const onKey = (event: KeyboardEvent<HTMLLIElement>, index: number, id: string): void => {
    if (event.key === "ArrowDown") focusRow(index + 1);
    else if (event.key === "ArrowUp") focusRow(index - 1);
    else if (event.key === "Enter" || event.key === " ") onSelect(id);
    else return;
    event.preventDefault();
  };
  const drop = (event: DragEvent<HTMLLIElement>, index: number): void => {
    event.preventDefault();
    const id = event.dataTransfer.getData(`text/x-${kind}`);
    setDragging(null);
    const from = rows.findIndex((row) => row.id === id);
    if (id === "" || from < 0 || from === index) return;
    onReorder(id, index + 1);
  };
  return (
    <ul ref={listRef} role="listbox" aria-label={label} className="editor-outline-list">
      {rows.map((row, index) => {
        const isSelected = row.id === selected;
        return (
          <li
            key={row.id}
            role="option"
            aria-selected={isSelected}
            tabIndex={isSelected || (selected === null && index === 0) ? 0 : -1}
            className={`editor-outline-row${isSelected ? " is-selected" : ""}${dragging === row.id ? " is-dragging" : ""}`}
            draggable
            onDragStart={(event) => {
              event.dataTransfer.setData(`text/x-${kind}`, row.id);
              event.dataTransfer.effectAllowed = "move";
              setDragging(row.id);
            }}
            onDragEnd={() => setDragging(null)}
            onDragOver={(event) => {
              if (event.dataTransfer.types.includes(`text/x-${kind}`)) event.preventDefault();
            }}
            onDrop={(event) => drop(event, index)}
            onClick={() => onSelect(row.id)}
            onKeyDown={(event) => onKey(event, index, row.id)}
          >
            <GripVertical size={14} aria-hidden="true" className="editor-grip" />
            <span className="editor-outline-text">
              <span className="editor-outline-name">{row.name}</span>
              <span className="editor-outline-detail">{row.detail}</span>
            </span>
            <span className="editor-outline-meta">
              <span data-field={`${kind}-points`}>
                {row.points === null ? "No points" : plural(row.points, "point")}
              </span>
              {row.issues > 0 && <StatusPill tone="warning" size="sm" label="Needs a fix" />}
              {row.changed && <StatusPill tone="info" size="sm" label="Changed" />}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

// --- the save confirm ---------------------------------------------------------------------------

/** The save's confirm: the changes listed before/after, in the teacher's language, and
 * nothing posted until the confirming button is pressed. The apply itself sends the
 * changes one at a time, so this dialog only decides. */
function SaveConfirmDialog({
  staged,
  onClose,
  onConfirm,
}: {
  staged: StagedOp[];
  onClose: () => void;
  onConfirm: () => void;
}) {
  const dialog = useDialogKeys(onClose, false);
  return (
    <dialog ref={dialog} role="dialog" aria-modal="true" aria-label="Save your changes" className="dialog">
      <h2>Save your changes</h2>
      <p>
        The console will apply these changes to the draft, in the order listed. The
        draft is re-validated after the save; anything it still refuses comes back
        named.
      </p>
      <ul className="change-list">
        {staged.map((op) => (
          <li key={op.key}>{op.label}</li>
        ))}
      </ul>
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onClose}>
          Cancel
        </button>
        <button type="button" className="button button-primary" onClick={onConfirm}>
          Save the changes
        </button>
      </div>
    </dialog>
  );
}

/** The item ids a change is about, so the outline can mark the rows it touches. */
function touchedIds(op: StagedOp): string[] {
  const id = op.body.item_id;
  return typeof id === "string" ? [id] : [];
}

export function DraftEditor({
  packageId,
  publishedVersion,
  impact,
}: {
  packageId: string | null;
  publishedVersion: string | null;
  impact: ScreenRead<ImpactDoc>;
}) {
  const navigate = useNavigate();
  const action = useActionState();
  const { report, clear } = useOutcome();
  const read = useScreenRead<AuthoringDraftDoc>(
    "/api/v1/authoring/draft",
    packageId ? { package_id: packageId } : undefined,
  );
  const [staged, setStaged] = useState<StagedOp[]>([]);
  const [nextKey, setNextKey] = useState(1);
  const [applying, setApplying] = useState(false);
  // FR-UI-55: one edit operation at a time; set before the first await, so a second activation
  // in the same tick (Enter then a click) cannot post the same change twice.
  const applyingNow = useRef(false);
  const [applied, setApplied] = useState<string[] | null>(null);
  const [saveOpen, setSaveOpen] = useState(false);
  const [deletePending, setDeletePending] = useState<StagedOp | null>(null);
  const [selection, setSelection] = useState<Selection | null>(null);

  // A change to the same field of the same entry replaces the earlier one — the list
  // never shows two contradictory intentions for one spot.
  const stage = (label: string, body: Record<string, unknown>): void => {
    const key = dedupeKey(body);
    setStaged((current) => [
      ...current.filter((op) => key === null || dedupeKey(op.body) !== key),
      { key: nextKey, label, body },
    ]);
    setNextKey((n) => n + 1);
  };

  // One immediate operation — a move — applied at once through the same enumerated
  // surface, and the read re-run so the outline moves with it. A dropped connection is
  // caught here, not left as an unhandled rejection with the saving state stuck on: the
  // change was not sent, and the screen says so.
  const applyNow = async (body: Record<string, unknown>): Promise<void> => {
    const draftId = read.data?.draft?.package_id ?? "";
    if (applyingNow.current) return;
    applyingNow.current = true;
    setApplying(true);
    try {
      const result = await performAction("edit draft package", {
        package_id: draftId, ...body,
      });
      action.finish(result);
      // The read re-runs whatever the console answered: a landed op must show; a refusal
      // changed nothing, and the re-read proves it; an errored one may or may not have
      // landed, and the server's state is the truth. Only a change that was never sent
      // skips the read (the catch below).
      read.retry();
    } catch (failure: unknown) {
      action.finish({
        action: "edit draft package",
        error: `the console could not be reached (${
          failure instanceof Error ? failure.message : String(failure)
        }); the change was not sent. Check that the console service is running.`,
      });
    } finally {
      applyingNow.current = false;
      setApplying(false);
    }
  };

  const saveAll = async (): Promise<void> => {
    const ops = staged;
    const draftId = read.data?.draft?.package_id ?? "";
    if (applyingNow.current) return;
    applyingNow.current = true;
    setSaveOpen(false);
    setApplying(true);
    clear();
    const lines: string[] = [];
    let stopped = false;
    try {
      for (const op of ops) {
        const result = await performAction("edit draft package", {
          package_id: draftId, ...op.body,
        });
        if (result.refused === true || result.error !== undefined) {
          lines.push(
            `Refused: ${result.error ?? result.detail ?? "the console gave no reason."} — ` +
              "the changes after this one were not sent.",
          );
          stopped = true;
          break;
        }
        lines.push(result.detail ?? "done.");
      }
    } catch (failure: unknown) {
      lines.push(
        `The console could not be reached (${
          failure instanceof Error ? failure.message : String(failure)
        }) — the changes after this one were not sent. Check that the console service ` +
          "is running, then save again.",
      );
      stopped = true;
    } finally {
      applyingNow.current = false;
      setApplying(false);
    }
    setApplied(lines);
    report(
      stopped
        ? {
            refused: true,
            what: "Not every change was saved.",
            why: (lines[lines.length - 1] ?? "").replace(/^Refused: /, ""),
            next: "Correct the change named here, then save again.",
          }
        : textOutcome(`Your ${ops.length === 1 ? "change is" : `${ops.length} changes are`} saved.`),
    );
    // A save that was refused or interrupted part-way keeps the changes it never
    // sent, so the teacher can correct and save again; a complete save clears the list.
    if (!stopped) {
      setStaged([]);
    }
    read.retry();
  };

  const draft = read.data?.draft ?? null;
  const generalIssues = useMemo(
    () =>
      (draft?.issues ?? []).filter(
        (issue) =>
          !draft?.items.some((question) =>
            issue.field.startsWith(`question '${question.id}'`)) &&
          !draft?.criteria.some((criterion) =>
            issue.field.startsWith(`criterion '${criterion.id}'`)),
      ),
    [draft],
  );

  // The pane's item: the chosen one while it still stands in the draft (a refreshed read,
  // a move or a removal keeps or drops it by id), else the first question, else the add form.
  const current: Selection | null = (() => {
    if (draft === null) return null;
    if (selection !== null) {
      if (selection.kind === "question" && draft.items.some((q) => q.id === selection.id)) return selection;
      if (selection.kind === "criterion" && draft.criteria.some((c) => c.id === selection.id)) return selection;
      if (selection.kind === "add-question" || selection.kind === "add-criterion") return selection;
    }
    const first = draft.items[0];
    return first !== undefined ? { kind: "question", id: first.id } : { kind: "add-question" };
  })();

  const changedIds = new Set(staged.flatMap(touchedIds));

  return (
    <ReadScreen title="Edit the package" subtitle="Change the draft's questions and grading points." read={read}>
      {() => {
        if (draft === null || current === null) {
          return (
            <p>
              No draft stands here yet. Make one from your documents, or start an empty
              one, on the{" "}
              <a href="#/package/author" onClick={() => navigate("/package/author")}>
                authoring screen
              </a>
              .
            </p>
          );
        }
        const questionRows: OutlineRow[] = draft.items.map((question) => ({
          id: question.id,
          name: draftQuestionTitle(draft, question.id),
          detail: question.text,
          points: question.points,
          issues: issuesFor(draft.issues, "question", question.id).length,
          changed: changedIds.has(question.id),
        }));
        const criterionRows: OutlineRow[] = draft.criteria.map((criterion) => ({
          id: criterion.id,
          name: draftPointName(draft, criterion),
          detail: criterion.score_levels.length > 0
            ? plural(criterion.score_levels.length, "score level")
            : "Graded by its answer key",
          points: criterionBaselinePoints(criterion),
          issues: issuesFor(draft.issues, "criterion", criterion.id).length,
          changed: changedIds.has(criterion.id),
        }));
        const onDelete = (label: string, body: Record<string, unknown>): void =>
          setDeletePending({ key: 0, label, body });

        let pane: React.ReactNode = null;
        if (current.kind === "question") {
          const index = draft.items.findIndex((q) => q.id === current.id);
          const question = draft.items[index];
          if (question !== undefined) {
            pane = (
              <QuestionPane
                key={questionCardKey(question)}
                question={question}
                name={draftQuestionTitle(draft, question.id)}
                index={index}
                count={draft.items.length}
                issues={issuesFor(draft.issues, "question", question.id)}
                onStage={stage}
                onApplyNow={(body) => void applyNow(body)}
                onDelete={onDelete}
              />
            );
          }
        } else if (current.kind === "criterion") {
          const index = draft.criteria.findIndex((c) => c.id === current.id);
          const criterion = draft.criteria[index];
          if (criterion !== undefined) {
            pane = (
              <CriterionPane
                key={criterionCardKey(criterion)}
                draft={draft}
                criterion={criterion}
                name={draftPointName(draft, criterion)}
                index={index}
                count={draft.criteria.length}
                issues={issuesFor(draft.issues, "criterion", criterion.id)}
                onStage={stage}
                onApplyNow={(body) => void applyNow(body)}
                onDelete={onDelete}
              />
            );
          }
        } else if (current.kind === "add-question") {
          pane = <AddQuestionPane onStage={stage} />;
        } else {
          pane = <AddCriterionPane draft={draft} onStage={stage} />;
        }

        return (
          <>
            {publishedVersion !== null && (
              <div role="alert" className="impact-banner">
                {impact.data !== null ? (
                  <p>
                    This package version is published: {plural(impact.data.runs, "grading run")}
                    {" "}have used it and {plural(impact.data.students, "student")} were graded under
                    it. {impact.data.regrading.detail}
                  </p>
                ) : impact.error !== null ? (
                  <p>
                    The impact read did not answer ({impact.error}). Check that the
                    console service is running.
                  </p>
                ) : (
                  <p>Reading the published version's impact.</p>
                )}
                <Disclosure summary="What editing a published version means">
                  <p>
                    Editing the draft does not change the published version — a built
                    package is never changed. Approving this edited draft will not publish
                    it over the published version: the console will ask for the edits to go
                    out as a new draft under a new package name instead. The published
                    version stays exactly as it is, and the runs already graded under it
                    stay graded under it.
                  </p>
                  {impact.data !== null && impact.data.run_records.length > 0 && (
                    <>
                      <h3>The runs already graded under it</h3>
                      <ul className="change-list">
                        {impact.data.run_records.map((record) => (
                          <li key={record.run_id}>
                            Class {record.cohort_id} — {entityStateLabel(record.state)}
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                </Disclosure>
              </div>
            )}
            {generalIssues.length > 0 && (
              <div className="outline-issues">
                <h2>Things to check</h2>
                <ul>
                  {generalIssues.map((issue, index) => (
                    <li key={index}>
                      {entryFieldLabel(issue.field)} — {issue.message}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div className="editor-layout">
              <nav aria-label="The package's outline" className="editor-outline">
                <div className="editor-outline-head">
                  <h2>Questions</h2>
                  <Menu
                    label="Add to the package"
                    triggerClass="button button-secondary button-sm"
                    trigger={<><Plus size={14} aria-hidden="true" /> Add</>}
                    items={[
                      { label: "Add a question", onSelect: () => setSelection({ kind: "add-question" }) },
                      { label: "Add a grading point", onSelect: () => setSelection({ kind: "add-criterion" }) },
                    ]}
                  />
                </div>
                {questionRows.length === 0 ? (
                  <p className="editor-card-note">No questions stand in the draft yet.</p>
                ) : (
                  <OutlineList
                    label="Questions"
                    kind="question"
                    rows={questionRows}
                    selected={current.kind === "question" ? current.id : null}
                    onSelect={(id) => setSelection({ kind: "question", id })}
                    onReorder={(id, position) => void applyNow({ operation: "move question", item_id: id, position })}
                  />
                )}
                <h2>Grading points</h2>
                {criterionRows.length === 0 ? (
                  <p className="editor-card-note">No grading points stand in the draft yet.</p>
                ) : (
                  <OutlineList
                    label="Grading points"
                    kind="criterion"
                    rows={criterionRows}
                    selected={current.kind === "criterion" ? current.id : null}
                    onSelect={(id) => setSelection({ kind: "criterion", id })}
                    onReorder={(id, position) => void applyNow({ operation: "move criterion", item_id: id, position })}
                  />
                )}
              </nav>
              <div className="editor-detail">{pane}</div>
            </div>
            <section
              aria-label="Your changes"
              className={`pending-section editor-changes${staged.length > 0 ? " is-sticky" : ""}`}
            >
              <div className="editor-changes-head">
                <h2>Your changes ({staged.length})</h2>
                {staged.length > 0 && (
                  <BusyButton
                    className="button button-primary"
                    busy={applying}
                    onClick={() => setSaveOpen(true)}
                  >
                    Review changes ({staged.length})
                  </BusyButton>
                )}
                {applying && <span>Saving.</span>}
              </div>
              {staged.length === 0 && applied === null && <p>Nothing changed yet.</p>}
              {staged.length > 0 && (
                <ul className="change-list">
                  {staged.map((op) => (
                    <li key={op.key}>{op.label}</li>
                  ))}
                </ul>
              )}
              {applied !== null && (
                <div className="change-list change-list-applied">
                  <h3>What the last save changed</h3>
                  <ul>
                    {applied.map((line, index) => (
                      <li key={index}>{line}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
            {saveOpen && (
              <SaveConfirmDialog
                staged={staged}
                onClose={() => setSaveOpen(false)}
                onConfirm={() => void saveAll()}
              />
            )}
            {deletePending !== null && (
              <ConfirmDialog
                pending={{
                  title: "Remove it from the draft",
                  description: `${deletePending.label}. The draft on disk keeps everything else.`,
                  confirm: "Remove",
                  danger: true,
                  action: "edit draft package",
                  body: deletePending.body,
                }}
                onClose={() => setDeletePending(null)}
                onDone={(result) => {
                  setDeletePending(null);
                  action.finish(result);
                  // The same rule as the moves: whatever the console answered, the read
                  // re-runs — the server's state is the truth.
                  read.retry();
                }}
              />
            )}
            <p className="editor-footer">
              <a href="#/package/review" onClick={() => navigate("/package/review")}>
                Back to the review
              </a>{" "}·{" "}
              <a href="#/" onClick={() => navigate("/")}>
                Back to home
              </a>
            </p>
          </>
        );
      }}
    </ReadScreen>
  );
}
