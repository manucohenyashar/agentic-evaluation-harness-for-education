import { useContext, useId, useRef, useState } from "react";
import {
  performAction,
  type ActionResult,
  type ConfidenceBasis,
  type PanelChoice,
  type QueueGroup,
  type QueueItem,
  type ReviewQueue as ReviewQueueDoc,
} from "../api";
import { FieldError, FormatLine, useFieldIds } from "../components/Field";
import { ContextDocContext, GradeFooter } from "../components/GradeFooter";
import {
  BusyButton,
  DisabledReason,
  isRefused,
  plainText,
  textOutcome,
  useOutcome,
  useSingleFlight,
} from "../components/Outcome";
import { ReadScreen } from "../components/ReadScreen";
import {
  ConfidenceMeter,
  QuoteText,
  SegmentedControl,
  VoteDots,
  confidenceBasisSentence,
} from "../components/ui";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { sharedNames, studentLabel } from "../studentNames";
import { useRunParams } from "../selection";
import { checkField, fillFieldFirst, fixFieldFirst, type FieldSpec } from "../wizard/vocabulary";
import "../styles/screens/review-queue.css";

/**
 * The review queue (FR-UI-90, the HLD's S9): "I have [ 30 ] minutes" with **Go** rebuilds the
 * queue for that budget through `GET /api/v1/review-queue` (FR-CONSOLE-91 — M-REVIEW ranks and
 * groups; this screen never re-sorts), and a 15/30/60/custom `SegmentedControl` sets the same
 * budget in one click. The header states the four numbers in the HLD's words; groups render
 * above items, each group with three of its papers side by side, the level choices with the
 * current one marked, **Apply to all <n>** (one `review group action`, FR-CONSOLE-92) and
 * **Review one by one**.
 *
 * Each answer shows, in the order FR-UI-90 and FR-UI-48 set: the student and the question by
 * the teacher's name, the feedback sentence, the evidence, the vote dots and each grader's
 * level with that grader's own confidence, the final level with the aggregate's
 * `ConfidenceMeter` and its "Based on" line, then the level choices ("Levels from your rubric
 * · v<n>") and **Accept / Change / Skip** (`review action`), then "Flagged because: …".
 * No numeric input anywhere (CT-UI-12): the budget is a text field checked against its stated
 * range, and the levels are radios. The blind sample is never listed here; it is its own
 * screen one click away (inv. 15).
 */

/** The budget field's spec, from the range the read serves (FR-CONSOLE-91: 1…480). */
function budgetSpec(range: [number, number] | undefined): FieldSpec {
  const [min, max] = range ?? [1, 480];
  return { kind: "whole_number", min, max, format: `A whole number from ${min} to ${max}` };
}

/** The header's three sentences (FR-UI-47), with the service's numbers. */
export function queueHeader(doc: ReviewQueueDoc): string {
  const budget = doc.budget_minutes ?? 0;
  const reserved = doc.reserved_for_blind_minutes;
  const shown = doc.shown_total ?? doc.shown.length;
  return (
    `${reserved} of those ${budget} minutes are reserved for the blind sample and spent there. ` +
    `These are the ${shown} highest-value answers of ${doc.flagged_total} flagged, in the other ` +
    `${Math.max(0, budget - reserved)}. ` +
    `The remaining ${doc.residual_provisional} stay provisional and in your queue.`
  );
}

/** "Levels from your rubric · v<n>" (FR-UI-90), from the run's own package version label. */
function levelsFromLabel(versionLabel: string | undefined): string {
  const version = (versionLabel ?? "").trim();
  return version === "" ? "Levels from your rubric" : `Levels from your rubric · v${version}`;
}

/**
 * One queue post: busy while in flight, the outcome reported to the banner in the screen's own
 * words — the server's accept/edit sentences carry internal references, so the screen says
 * what happened by the student's name — and the queue re-read after a landed action.
 */
function useQueueAction(onLanded: () => void) {
  const { report, clear } = useOutcome();
  // FR-UI-55: one queue post at a time; a second activation while one is pending posts nothing.
  const { busy, start } = useSingleFlight();
  const post = (
    action: string,
    body: Record<string, unknown>,
    said: (result: ActionResult) => string,
    refusedSaid: (result: ActionResult) => string,
  ): void => {
    void start(() => {
    clear();
    return performAction(action, body)
      .catch((failure: unknown): ActionResult => ({
        action,
        error: failure instanceof Error ? failure.message : String(failure),
      }))
      .then((result) => {
        // The generic action path reports a domain refusal as `dispatched: false` without
        // `refused`, so both count as "not marked".
        const landed = !isRefused(result) && result.dispatched !== false;
        report(landed ? textOutcome(said(result)) : textOutcome(refusedSaid(result), true));
        // A refusal re-reads too: whatever was refused (a stale or already-marked answer)
        // the queue the teacher sees must be the one standing now.
        onLanded();
      });
    });
  };
  return { busy, post };
}

export function Review() {
  const runParams = useRunParams();
  const context = useContext(ContextDocContext);
  const [budget, setBudget] = useState<number | null>(null);
  const read = useScreenRead<ReviewQueueDoc>(
    "/api/v1/review-queue",
    { ...(runParams ?? {}), ...(budget === null ? {} : { budget_minutes: String(budget) }) },
  );
  const navigate = useNavigate();
  return (
    <ReadScreen title="Review queue" read={read}>
      {(data) => {
        const entries = data.entries ?? [];
        const groups = entries.filter((entry): entry is QueueGroup => entry.kind === "group");
        const items = entries.filter((entry): entry is QueueItem => entry.kind === "item");
        const run = context?.runs.find((entry) => entry.run_id === data.run_id);
        const levelsFrom = levelsFromLabel(run?.provenance?.version_label);
        // One student appears once per flagged line, so names are told apart across distinct
        // students only — the same student twice is not two people sharing a name.
        const students = new Map<string, QueueItem>();
        for (const entry of [...items, ...groups.flatMap((group) => group.sample)]) {
          students.set(entry.student_ref ?? entry.submission_id, entry);
        }
        const shared = sharedNames([...students.values()]);
        return (
          <>
            <p className="hub-state review-header page-subtitle" data-review-header="">
              {queueHeader(data)}
            </p>
            <BudgetForm
              key={data.budget_minutes ?? "default"}
              current={data.budget_minutes ?? data.default_budget_minutes ?? 30}
              range={data.budget_range}
              onGo={(minutes) => {
                // Go always rebuilds: the same budget twice re-reads rather than doing nothing.
                if (minutes === budget) {
                  read.retry();
                } else {
                  setBudget(minutes);
                }
              }}
            />
            <p className="review-blind-link">
              <a href="#/review/blind" onClick={() => navigate("/review/blind")}>
                Open the blind sample
              </a>{" "}
              <span className="step-note">— it has its own screen and is never listed here.</span>
            </p>
            <div className="review-body" data-field="review.item">
              {entries.length === 0 && (
                <p className="panel">
                  {data.flagged_total === 0
                    ? "Nothing is flagged for review."
                    : "No answer fits in this time. Give the queue more minutes and press Go."}
                </p>
              )}
              {groups.length > 0 && (
                <ul className="review-groups">
                  {groups.map((group) => (
                    <li key={group.group_signature}>
                      <GroupCard group={group} runId={data.run_id} shared={shared}
                        levelsFrom={levelsFrom} onLanded={read.retry} />
                    </li>
                  ))}
                </ul>
              )}
              {items.length > 0 && (
                <ul className="review-items">
                  {items.map((item) => (
                    <li key={`${item.submission_id}-${item.criterion_id}`}>
                      <ItemCard item={item} runId={data.run_id} shared={shared}
                        levelsFrom={levelsFrom} onLanded={read.retry} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {/* FR-UI-51: the items' levels name what produced them. */}
            <GradeFooter runId={data.run_id} />
          </>
        );
      }}
    </ReadScreen>
  );
}

/** "Time you have [15 min][30 min][60 min][Custom]", then the custom field and **Go** — a
 * text field checked against the stated range (no numeric input, CT-UI-12). The segmented
 * choice rebuilds the queue in one click; Custom puts the caret in the field. */
function BudgetForm({
  current,
  range,
  onGo,
}: {
  current: number;
  range: [number, number] | undefined;
  onGo: (minutes: number) => void;
}) {
  const [value, setValue] = useState(String(current));
  const input = useRef<HTMLInputElement | null>(null);
  const spec = budgetSpec(range);
  const said = value.trim();
  // Checked as it is typed, like every other field: an emptied field only holds Go back.
  const error = checkField(spec, said);
  const ids = useFieldIds(error);
  const reasonId = useId();
  const blocked = error !== null ? fixFieldFirst("I have") : said === "" ? fillFieldFirst("I have") : null;
  const go = (): void => {
    if (blocked === null) onGo(Number(said));
  };
  const quick = (choice: string): void => {
    if (choice === "custom") {
      input.current?.focus();
      return;
    }
    setValue(choice);
    onGo(Number(choice));
  };
  // The segment reports the budget the queue is actually built for (the read's own), never
  // what is merely typed: a custom value becomes "Custom" when Go applies it.
  const selected = ["15", "30", "60"].includes(String(current)) ? String(current) : "custom";
  return (
    <form
      className="review-budget"
      onSubmit={(event) => {
        event.preventDefault();
        go();
      }}
    >
      <span className="review-budget-label">Time you have</span>
      <SegmentedControl
        label="Time you have"
        options={[
          { value: "15", label: "15 min" },
          { value: "30", label: "30 min" },
          { value: "60", label: "60 min" },
          { value: "custom", label: "Custom" },
        ]}
        value={selected}
        onChange={quick}
      />
      <label htmlFor={ids.id}>I have</label>{" "}
      <input
        {...ids.control}
        ref={input}
        type="text"
        name="budget-minutes"
        size={4}
        value={value}
        onChange={(event) => setValue(event.target.value)}
      />{" "}
      <span>minutes</span>{" "}
      <button type="submit" className="button" disabled={blocked !== null}
        aria-describedby={blocked !== null ? reasonId : undefined}>
        Go
      </button>
      <DisabledReason id={reasonId} reason={blocked} />
      <FormatLine id={ids.formatId} spec={spec} />
      <FieldError id={ids.errorId} error={error} />
    </form>
  );
}

/** The level choices (FR-UI-47): the package's own levels as radios, the current one checked,
 * and beside each the graders who chose it. The marks shown are all inside this control. */
function LevelChoices({
  name,
  legend,
  levels,
  proposed,
  chosen,
  panel,
  busy,
  onChoose,
}: {
  name: string;
  legend: string;
  levels: string[];
  proposed: string;
  chosen: string;
  panel: PanelChoice[];
  busy: boolean;
  onChoose: (band: string) => void;
}) {
  const ids = useFieldIds();
  const offered = levels.includes(proposed) || proposed === "" ? levels : [...levels, proposed];
  return (
    <fieldset
      className="review-levels"
      data-band-control=""
      aria-describedby={ids.formatId}
      aria-busy={busy || undefined}
    >
      <legend>{legend}</legend>
      {offered.map((level) => {
        const by = panel.filter((choice) => choice.band === level).map((choice) => choice.grader);
        return (
          <label key={level} className="review-level">
            <input
              type="radio"
              name={name}
              value={level}
              checked={chosen === level}
              disabled={busy}
              aria-describedby={ids.formatId}
              onChange={() => onChoose(level)}
            />{" "}
            <span className={level === proposed ? "band-value" : undefined}>{level}</span>
            {level === proposed && <span className="band-note"> (proposed)</span>}
            {by.length > 0 && <span className="review-panel"> — chosen by {by.join(", ")}</span>}
          </label>
        );
      })}
      <FormatLine id={ids.formatId} spec="Choose one level" />
    </fieldset>
  );
}

/** One grader's level with that grader's own confidence, and the final level with the
 * aggregate's meter and basis (FR-UI-90/93/94). */
function GradesBlock({
  levels,
  panel,
  confidence,
  band,
  finalLevel,
  basis,
  compact = false,
}: {
  levels: string[];
  panel: PanelChoice[];
  confidence: number | null | undefined;
  band: "high" | "medium" | "low" | null | undefined;
  finalLevel: string;
  basis: ConfidenceBasis | null | undefined;
  /** The group's sample papers: one line per paper, no heading. */
  compact?: boolean;
}) {
  const sentence = confidence != null && basis != null ? confidenceBasisSentence(basis) : "";
  return (
    <div className={`review-grades${compact ? " review-grades-compact" : ""}`}>
      <VoteDots levels={levels} hooks={false} votes={panel.map((choice) => ({
        grader: choice.grader,
        level: choice.band,
      }))} />
      <ul className="review-grader-list" aria-label="Each grader">
        {panel.map((choice, index) => (
          <li key={`${choice.grader}-${index}`} className="review-grader"
            data-grader={choice.grader} data-grader-level={choice.band}>
            <strong className="review-grader-name">{choice.grader}</strong>{" "}
            <span className="review-grader-level">{choice.band}</span>{" "}
            <ConfidenceMeter
              value={choice.confidence ?? null}
              band={null}
              label={`${choice.grader} confidence`}
            />
          </li>
        ))}
      </ul>
      <div className="review-final" data-final-level={finalLevel}
        title={compact && sentence !== "" ? `Based on: ${sentence}` : undefined}>
        <span className="review-final-label">Final</span>{" "}
        <strong className="review-final-level">{finalLevel}</strong>{" "}
        <ConfidenceMeter value={confidence ?? null} band={band ?? null}
          label="Final confidence" />
      </div>
      {/* The full "Based on" line is the single item's; a group's three papers carry their
          meters without three long sentences, so the group keeps the fold (TC-UI-46). */}
      {sentence !== "" && !compact && <p className="review-basis">Based on: {sentence}</p>}
    </div>
  );
}

/** One answer (FR-UI-90/48): the student and question, feedback, evidence, the graders'
 * votes and confidences, the final confidence, the level choices, Accept / Change / Skip,
 * then why it is flagged — in that DOM order. */
function ItemCard({
  item,
  runId,
  shared,
  levelsFrom,
  onLanded,
}: {
  item: QueueItem;
  runId: string;
  shared: Set<string>;
  levelsFrom: string;
  onLanded: () => void;
}) {
  const [chosen, setChosen] = useState(item.proposed_band);
  const changeReasonId = useId();
  const { busy, post } = useQueueAction(onLanded);
  const name = studentLabel(item, shared, "this student");
  const changed = chosen !== item.proposed_band;
  const body = {
    run_id: runId,
    submission_id: item.submission_id,
    criterion_id: item.criterion_id,
    revision: item.revision,
  };
  const refusedSaid = (result: ActionResult): string =>
    result.refresh_required === true
      ? `${name}'s answer changed since the queue was built, so it was not marked. ` +
        "The queue now shows it as it stands."
      : `${name}'s answer could not be marked; it may already be reviewed. The queue now ` +
        "shows what is still waiting.";
  return (
    <article className="criterion-card review-item" data-component="review-item">
      <h2 className="review-item-head">
        {name}{" "}
        <span className="step-note">
          · {item.question_label}
          {item.criterion_part ? ` · ${item.criterion_part}` : ""}
        </span>
      </h2>
      <p className="narrative-text review-feedback">
        {item.narrative !== null && item.narrative.trim() !== ""
          ? item.narrative
          : "No feedback was written for this answer."}
      </p>
      <Quotes quotes={item.quotes} />
      <GradesBlock
        levels={item.levels}
        panel={item.panel}
        confidence={item.confidence}
        band={item.confidence_band}
        finalLevel={item.proposed_band}
        basis={item.confidence_basis}
      />
      <LevelChoices
        name={`level-${item.submission_id}-${item.criterion_id}`}
        legend={levelsFrom}
        levels={item.levels}
        proposed={item.proposed_band}
        chosen={chosen}
        panel={item.panel}
        busy={busy}
        onChoose={setChosen}
      />
      <p className="review-actions">
        <BusyButton
          className="button button-primary"
          busy={busy}
          disabled={changed}
          onClick={() =>
            post("review action", { ...body, decision: "accept" },
              () => `${name}'s answer is marked ${item.proposed_band}, as proposed.`, refusedSaid)
          }
        >
          Accept
        </BusyButton>{" "}
        <BusyButton
          busy={busy}
          disabled={!changed}
          aria-describedby={changeReasonId}
          onClick={() =>
            post("review action", { ...body, decision: "edit", new_band: chosen },
              () => `${name}'s answer is marked ${chosen}, changed from ${item.proposed_band}.`,
              refusedSaid)
          }
        >
          Change
        </BusyButton>{" "}
        <BusyButton
          busy={busy}
          onClick={() =>
            post("review action", { ...body, decision: "skip" },
              () => `Skipped for now: ${name}'s answer stays in your queue.`,
              refusedSaid)
          }
        >
          Skip for now
        </BusyButton>{" "}
        <DisabledReason
          id={changeReasonId}
          reason={changed
            ? "You chose another level: press Change to mark it, or choose the proposed level to accept."
            : "Choose another level above to change it."}
        />
      </p>
      <p className="review-why">
        Flagged because:{" "}
        {item.why_flagged.length > 0
          ? item.why_flagged.join(", ")
          : "the system could not settle it on its own"}
      </p>
    </article>
  );
}

/** "What the paper shows": the quotes the graders cited. */
function Quotes({ quotes, limit = 4 }: { quotes: string[]; limit?: number }) {
  return (
    <div className="evidence">
      <h4>What the paper shows</h4>
      {quotes.length === 0 ? (
        <p className="step-note">The graders quoted nothing from the paper.</p>
      ) : (
        <ul>
          {quotes.slice(0, limit).map((quote, index) => (
            <li key={index}>
              <blockquote>“<QuoteText text={quote} />”</blockquote>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** One group (FR-UI-47/90): the pattern, three papers side by side — each with its student,
 * votes, graders' levels and confidence, final confidence and evidence — the level choices
 * with the current one marked, **Apply to all <n>** (one `review group action`) and **Review
 * one by one** (the members, each to its own student page). */
function GroupCard({
  group,
  runId,
  shared,
  levelsFrom,
  onLanded,
}: {
  group: QueueGroup;
  runId: string;
  shared: Set<string>;
  levelsFrom: string;
  onLanded: () => void;
}) {
  const navigate = useNavigate();
  const [chosen, setChosen] = useState(group.proposed_band);
  const [oneByOne, setOneByOne] = useState(false);
  const { busy, post } = useQueueAction(onLanded);
  const memberNames = sharedNames(group.members);
  return (
    <article className="criterion-card review-group" data-component="review-group">
      <h2 className="review-item-head">
        {group.size} students · {group.question_label} — all show the same pattern
      </h2>
      <p className="review-pattern">{group.pattern}</p>
      <ul className="review-sample">
        {group.sample.map((member) => (
          <li key={member.submission_id} className="review-paper">
            <strong>{studentLabel(member, shared, "A student")}</strong>
            {member.quotes.length > 0 ? (
              <blockquote>“<QuoteText text={member.quotes[0] ?? ""} />”</blockquote>
            ) : (
              <p className="step-note">No words quoted from this paper.</p>
            )}
            <GradesBlock
              levels={member.levels}
              panel={member.panel}
              confidence={member.confidence}
              band={member.confidence_band}
              finalLevel={member.proposed_band}
              basis={member.confidence_basis}
              compact
            />
          </li>
        ))}
      </ul>
      <LevelChoices
        name={`group-level-${group.group_signature}`}
        legend={`${levelsFrom} · for all ${group.size}`}
        levels={group.levels}
        proposed={group.proposed_band}
        chosen={chosen}
        panel={[]}
        busy={busy}
        onChoose={setChosen}
      />
      <p className="review-actions">
        <BusyButton
          className="button button-primary"
          busy={busy}
          onClick={() =>
            post(
              "review group action",
              { run_id: runId, group_signature: group.group_signature, band: chosen },
              (result) => plainText(result.detail ?? "") ||
                `${group.size} answers marked ${chosen} as one decision.`,
              (result) => plainText(result.detail || result.error || "") ||
                "Nothing was marked. The queue now shows what is still waiting.",
            )
          }
        >
          Apply to all {group.size}
        </BusyButton>{" "}
        <button
          type="button"
          className="button"
          aria-expanded={oneByOne}
          onClick={() => setOneByOne((open) => !open)}
        >
          Review one by one
        </button>
      </p>
      {oneByOne && (
        <ul className="rows-list review-members">
          {group.members.map((member) => (
            <li key={member.submission_id}>
              <a
                className="step-name"
                href={`#/results/students/${member.submission_id}`}
                onClick={() => navigate(`/results/students/${member.submission_id}`)}
              >
                {studentLabel(member, memberNames, "A student")}
              </a>
            </li>
          ))}
        </ul>
      )}
      <p className="review-why">
        Flagged because:{" "}
        {group.why_flagged.length > 0
          ? group.why_flagged.join(", ")
          : "the system could not settle these on its own"}
      </p>
    </article>
  );
}
