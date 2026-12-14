import { useEffect, useId, useState, type FormEvent } from "react";
import { BookOpen, CalendarCheck, ListChecks, ScrollText, Server } from "lucide-react";
import { Screen } from "../components/Screen";
import { FormatLine, formatIdFor } from "../components/Field";
import { askHelp, fetchManuals, type HelpAnswer, type HelpContext, type ManualsIndexDoc } from "../api";
import "../styles/screens/help.css";

/** The one line under each manual card. The manuals themselves are the packaged files the
 * server lists; the line names what each one covers in the teacher's words. */
const MANUAL_LINES: Record<string, string> = {
  "teacher-guide": "How grading works, in plain words. Start here.",
  "console-operating-tutorial": "Every screen of this console, step by step.",
  "logs-tutorial": "How to read the AI calls behind a grade.",
  "deployment-tutorial": "Setting up and running the console (for the operator).",
  "live-test-day-plan": "What to do on the day of a live test (for the operator).",
};

const MANUAL_ICONS = [BookOpen, ScrollText, ListChecks, Server, CalendarCheck];

function manualIcon(manualId: string) {
  const known = Object.keys(MANUAL_LINES).indexOf(manualId);
  return MANUAL_ICONS[known === -1 ? MANUAL_ICONS.length - 1 : known] ?? BookOpen;
}

type AskState =
  | { kind: "idle" }
  | { kind: "waiting" }
  | { kind: "answered"; answer: HelpAnswer }
  | { kind: "failed"; message: string };

/**
 * The citation link a grounded answer carries (FR-UI-06): a same-origin link into the
 * server-rendered manuals page, whose fragment is the section anchor the API named. The
 * target page renders each section with that anchor as its element id — the two sides of
 * that convention are declared in `aeh/console/manuals_page.py` and here, and nowhere else.
 */
function citationHref(manualId: string, anchor: string): string {
  return `/manuals/${encodeURIComponent(manualId)}#${anchor}`;
}

function citationLabel(manualId: string, anchor: string): string {
  const section = anchor.replaceAll("-", " ").trim();
  return `${manualId}: ${section}`;
}

/**
 * The grounded Q&A panel (FR-UI-06). The affordance is persistent — it is part of the
 * panel's markup, rendered before any question and still there after the answer (user
 * decision 2): the assistant answers questions and does not operate the system. The
 * panel's only network call is the ask (TC-REQ-129); a not-found answer renders the pointer
 * to the manuals page, and so does a failed ask — the recovery is always the same page.
 *
 * `context` is the asking screen's identity and the object refs it is reading (FR-HELP-06)
 * — the help-everywhere panel passes it, the help centre asks without one. `compact` drops
 * the panel's frame for the side panel, which carries its own.
 */
export function QaPanel({ context, compact = false, suggestions = [] }: {
  context?: HelpContext;
  compact?: boolean;
  /** Questions the screen offers as one click; each fills the box, nothing is sent. */
  suggestions?: string[];
}) {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState<AskState>({ kind: "idle" });
  const questionId = useId();
  const askReasonId = useId();
  const askDisabled = state.kind === "waiting" || !question.trim();

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const asked = question.trim();
    if (!asked || state.kind === "waiting") {
      return;
    }
    setState({ kind: "waiting" });
    askHelp(asked, context).then(
      (answer) => setState({ kind: "answered", answer }),
      (error: unknown) => setState({
        kind: "failed",
        message: error instanceof Error ? error.message : "the assistant could not answer",
      }),
    );
  };

  return (
    <section className={compact ? "qa-panel qa-panel-compact" : "qa-panel"} aria-label="Ask the assistant">
      <p className="qa-affordance">
        This assistant answers questions; it does not operate the system.
      </p>
      {suggestions.length > 0 && (
        <div className="qa-suggestions" aria-label="Suggested questions">
          {suggestions.map((suggestion) => (
            <button
              key={suggestion}
              type="button"
              className="button button-sm button-tertiary"
              onClick={() => setQuestion(suggestion)}
            >
              {suggestion}
            </button>
          ))}
        </div>
      )}
      <form className="qa-form" onSubmit={submit}>
        <label htmlFor={questionId}>
          {context === undefined
            ? "Ask the manuals a question"
            : `Ask the manuals a question about this screen`}
        </label>
        <textarea
          id={questionId}
          aria-describedby={formatIdFor(questionId)}
          rows={2}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="e.g. What is the blind sample in the review queue for?"
        />
        <FormatLine id={formatIdFor(questionId)} spec="A question in your own words" />
        <button type="submit" disabled={askDisabled}
          aria-describedby={askDisabled ? askReasonId : undefined}>
          Ask the assistant
        </button>
        {askDisabled && (
          <span id={askReasonId} className="disabled-reason">
            Type a question; the assistant answers with the manual sections it checked.
          </span>
        )}
      </form>
      <div className="qa-answer" aria-live="polite">
        {state.kind === "waiting" && <p>Waiting for the answer…</p>}
        {state.kind === "failed" && (
          <p role="alert">
            {state.message}. Read the <a href="/manuals">manuals page</a> instead.
          </p>
        )}
        {state.kind === "answered" && (
          <>
            <p className="qa-answer-text">{state.answer.answer}</p>
            {state.answer.citations.length > 0 ? (
              <ul className="qa-citations">
                {state.answer.citations.map((citation, index) => (
                  <li key={`${citation.anchor}-${index}`}>
                    <a href={citationHref(citation.manual_id, citation.anchor)}>
                      {citationLabel(citation.manual_id, citation.anchor)}
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="qa-not-found">
                The manuals do not cover that. Read the{" "}
                <a href="/manuals">manuals page</a>.
              </p>
            )}
          </>
        )}
      </div>
    </section>
  );
}

/** The manuals index (FR-UI-21): every packaged manual, as the manuals read lists it. A
 * failed read is named with its own retry, and the screen's retry (`attempt`) reads it again
 * too, so a recovered console never keeps a stale error on screen (CT-UI-04). */
export function ManualsIndex({ attempt = 0 }: { attempt?: number }) {
  const [manuals, setManuals] = useState<ManualsIndexDoc | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ownAttempt, setOwnAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchManuals(controller.signal).then(
      (answer) => {
        if (!controller.signal.aborted) {
          setManuals(answer);
          setError(null);
        }
      },
      (failure: unknown) => {
        if (!controller.signal.aborted) {
          setError(failure instanceof Error ? failure.message : String(failure));
        }
      },
    );
    return () => controller.abort();
  }, [attempt, ownAttempt]);

  if (error !== null) {
    return (
      <>
        <p role="alert" className="screen-alert">
          The console could not read the manuals list ({error}). check that the console service
          is running.
        </p>
        <button type="button" className="button" onClick={() => setOwnAttempt((n) => n + 1)}>
          Try again
        </button>
      </>
    );
  }
  if (manuals === null) {
    return <p>Reading.</p>;
  }
  return (
    <section className="manuals-index" aria-label="The manuals">
      <h2>The manuals</h2>
      <p className="manual-hint">
        Start with the teacher guide; the operating tutorial walks the console screen by screen.
      </p>
      <ul className="manual-cards">
        {manuals.manuals.map((manual) => {
          const Icon = manualIcon(manual.manual_id);
          return (
            <li key={manual.manual_id}>
              <a className="manual-card" href={`/manuals/${encodeURIComponent(manual.manual_id)}`}>
                <span className="manual-icon" aria-hidden="true">
                  <Icon size={20} />
                </span>
                <span className="manual-text">
                  <span className="manual-title">{manual.title}</span>
                  <span className="manual-line">
                    {MANUAL_LINES[manual.manual_id] ?? "Read this manual."}
                  </span>
                </span>
              </a>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/**
 * The whole help destination — the help centre (FR-UI-21): the manuals index, the Q&A
 * panel, and the link to the manuals themselves — the pages the citations open (FR-HELP-01's
 * console page, served same-origin). The level-1 heading is the screen contract every
 * destination carries (`screens.tsx`). The screen reads nothing else of its own
 * (TC-REQ-129), so its degradation (FR-UI-07) rides the shell's context read's failure —
 * a named message and the context read's retry, the same recoverable shape every other
 * screen renders.
 */
const HELP_SUGGESTIONS = [
  "What does provisional mean?",
  "How do I export the marks?",
  "What is the blind sample for?",
];

export function Help({ failed = false, onRetry }: {
  failed?: boolean;
  onRetry?: () => void;
}) {
  const [attempt, setAttempt] = useState(0);
  const retryAll = (): void => {
    onRetry?.();
    setAttempt((n) => n + 1);
  };
  return (
    <Screen title="Manuals & help">
      {failed && (
        <>
          <p role="alert" className="screen-alert">
            The console could not read its state — check that the console service is
            running.
          </p>
          {onRetry && (
            <button type="button" className="button" onClick={retryAll}>
              Try again
            </button>
          )}
        </>
      )}
      <p className="page-subtitle">
        Ask the assistant about your class, your run or the console — or read the manuals.
      </p>
      <div className="help-layout">
        <div className="help-main">
          <QaPanel suggestions={HELP_SUGGESTIONS} />
          <p className="qa-manuals-link">
            Or read the <a href="/manuals">manuals page</a> directly.
          </p>
        </div>
        <ManualsIndex attempt={attempt} />
      </div>
    </Screen>
  );
}
