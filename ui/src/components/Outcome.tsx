/**
 * Where every action's outcome shows (FR-UI-14/24/25): one message tier per event. An
 * action's outcome is a toast — fixed top-right, so it is inside the viewport whatever the
 * scroll position the click was made from — carrying the whole sentence; a refusal's toast
 * stays until dismissed. The control that triggered the action changes state in place for
 * two seconds (`data-outcome="done" | "refused"`). The pressed control shows a spinner and
 * stays disabled while its request is in flight (`BusyButton`). `.outcome-banner` is kept
 * for persistent conditions only (the results banner, the marking-finished banner) — never
 * for an action's outcome, and never sticky over content (VI-031).
 *
 * A refusal reads as three sentences — what happened, why, what to do next — from the
 * server's own `what`/`why`/`next_action`; the shared vocabulary supplies the fallbacks.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { LoaderCircle } from "lucide-react";
import { performAction, type ActionResult } from "../api";
import { useToast } from "../state/StateDisplay";
import {
  OUTCOME_DONE_FALLBACK,
  OUTCOME_FALLBACK_NEXT,
  OUTCOME_FALLBACK_WHAT,
  OUTCOME_FALLBACK_WHY,
  OUTCOME_REFUSED_PREFIX,
} from "../wizard/vocabulary";

/** One action's outcome, in the three parts the banner shows. A success carries `what`
 * alone, or with the next step the server named. */
export interface Outcome {
  refused: boolean;
  what: string;
  why: string;
  next: string;
}

/**
 * Whether the console refused (or never reached) the action. `dispatched: false` alone is not
 * read as a refusal here: some actions answer an idempotent repeat that way and call it a
 * success (FR-CONSOLE-73's "Already published —"), and the reply carries nothing that tells
 * that apart from a no-op failure. A screen that needs a dispatch passes its own `ok`.
 */
export function isRefused(result: ActionResult): boolean {
  return (result.error !== undefined && result.error !== "") || result.refused === true;
}

/**
 * The banner's safety net (FR-UI-23): a server sentence that still carries an internal
 * reference — a run id, a `<package>@<hash>` version, a `pkg-…` ref, a file path, an
 * action's internal name quoted back — is said in plain words instead. The screens give
 * their own sentence for the actions they know (`PendingAction.said`); this catches the rest.
 */
export function plainText(text: string): string {
  return text
    .replace(/Nothing was changed: “[^”]*” did not go through\./g, OUTCOME_FALLBACK_WHAT)
    .replace(/\b(?:run-)?[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}\b/gi, "the run")
    .replace(/\b([A-Za-z0-9][\w.-]*)@[0-9a-f]{12}\b/g, (_all, name: string) =>
      name.startsWith("pkg-") ? "this test" : name)
    .replace(/\bpkg-[\w.-]+/g, "this test")
    .replace(/(?:[A-Za-z]:)?[\\/](?:[\w. -]+[\\/])+[\w.-]+/g, "the console's files");
}

/** An action's answer as the banner's three parts. */
export function outcomeOf(result: ActionResult, said?: string): Outcome {
  if (!isRefused(result)) {
    return {
      refused: false,
      what: said ?? plainText(result.detail || OUTCOME_DONE_FALLBACK),
      why: "",
      next: plainText(result.next_action ?? ""),
    };
  }
  return {
    refused: true,
    what: plainText(result.what || OUTCOME_FALLBACK_WHAT),
    why: plainText(result.why || result.error || result.detail || OUTCOME_FALLBACK_WHY),
    next: plainText(result.next_action || OUTCOME_FALLBACK_NEXT),
  };
}

/** A screen's own sentence as an outcome: a success, or a refusal whose sentence is the why. */
export function textOutcome(text: string, refused = false): Outcome {
  return refused
    ? { refused: true, what: OUTCOME_FALLBACK_WHAT, why: text, next: OUTCOME_FALLBACK_NEXT }
    : { refused: false, what: text, why: "", next: "" };
}

/** The banner's sentence as one line — what the outcome paragraph reads. */
export function outcomeSentence(outcome: Outcome): string {
  const parts = outcome.refused
    ? [`${OUTCOME_REFUSED_PREFIX} ${outcome.what}`, outcome.why, outcome.next]
    : [outcome.what, outcome.next];
  return parts.filter((part) => part !== "").join(" ");
}

interface OutcomeApi {
  /** Show `outcome` in the banner; raise its toast unless the screen raises its own. */
  report: (outcome: Outcome, options?: { toast?: boolean }) => void;
  /** Clear the banner — a new action has started. */
  clear: () => void;
  current: Outcome | null;
}

const OutcomeContext = createContext<OutcomeApi>({
  report: () => undefined,
  clear: () => undefined,
  current: null,
});

/** The screen's handle on the banner. */
export function useOutcome(): OutcomeApi {
  return useContext(OutcomeContext);
}

/** How long the triggering control shows the outcome in place (FR-UI-24). */
const IN_PLACE_MS = 2000;

/** The control the teacher last pressed: where the in-place outcome shows. */
let lastTrigger: HTMLElement | null = null;
if (typeof document !== "undefined") {
  const remember = (event: Event): void => {
    const target = event.target instanceof Element ? event.target.closest("button, a") : null;
    if (target instanceof HTMLElement) lastTrigger = target;
  };
  document.addEventListener("pointerdown", remember, true);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") remember(event);
  }, true);
}

/**
 * The in-place half of FR-UI-24: the control that started the action — the dialog's opener
 * once a confirmation closes, else the control pressed — carries `data-outcome` for two
 * seconds, which the stylesheet draws as a success or refusal ring.
 */
function markInPlace(refused: boolean): void {
  window.setTimeout(() => {
    const active = document.activeElement;
    const candidate =
      active instanceof HTMLElement && active.matches("button, a") && active.isConnected
        ? active
        : lastTrigger;
    if (candidate === null || !candidate.isConnected) return;
    const mark = refused ? "refused" : "done";
    candidate.dataset.outcome = mark;
    window.setTimeout(() => {
      if (candidate.dataset.outcome === mark) delete candidate.dataset.outcome;
    }, IN_PLACE_MS);
  }, 0);
}

/**
 * Holds the one current outcome for the shell. Sits inside the `ToastHost`. `route` is the
 * screen the teacher stands on: moving to a different screen clears the current outcome.
 * Each report raises its toast (unless the screen raises its own) and marks the triggering
 * control in place.
 */
export function OutcomeHost({ route, children }: { route: string; children: ReactNode }) {
  const toast = useToast();
  const [current, setCurrent] = useState<Outcome | null>(null);
  const shownOn = useRef<{ outcome: Outcome | null; route: string }>({ outcome: null, route });
  useEffect(() => {
    if (current === null) {
      return;
    }
    if (shownOn.current.outcome !== current) {
      shownOn.current = { outcome: current, route };
    } else if (shownOn.current.route !== route) {
      setCurrent(null);
    }
  }, [current, route]);
  const report = useCallback(
    (outcome: Outcome, options?: { toast?: boolean }) => {
      setCurrent(outcome);
      markInPlace(outcome.refused);
      if (options?.toast !== false) {
        toast({ kind: outcome.refused ? "failure" : "success", text: outcome.what, outcome });
      }
    },
    [toast],
  );
  const clear = useCallback(() => setCurrent(null), []);
  const api = useMemo(() => ({ report, clear, current }), [report, clear, current]);
  return <OutcomeContext.Provider value={api}>{children}</OutcomeContext.Provider>;
}

/**
 * An outcome as the toast's text: what happened and what to do next; a refusal adds why.
 * The classes are the ones the screens' tests read (`p.action-outcome`, `.outcome-what`).
 */
export function OutcomeText({ outcome }: { outcome: Outcome }) {
  return (
    <p role="status" className="action-outcome">
      {outcome.refused ? (
        <>
          <strong className="outcome-what">
            {OUTCOME_REFUSED_PREFIX} {outcome.what}
          </strong>{" "}
          <span className="outcome-why">{outcome.why}</span>{" "}
          <span className="outcome-next">{outcome.next}</span>
        </>
      ) : (
        <>
          <strong className="outcome-what">{outcome.what}</strong>
          {outcome.next !== "" && (
            <>
              {" "}
              <span className="outcome-next">{outcome.next}</span>
            </>
          )}
        </>
      )}
    </p>
  );
}

/**
 * The pressed control's state (FR-UI-24(c)): disabled, with a spinner and `aria-busy`,
 * while its request is in flight.
 */
export function BusyButton({
  busy,
  disabled,
  children,
  className = "button",
  type = "button",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { busy: boolean }) {
  return (
    <button
      {...rest}
      type={type}
      className={className}
      disabled={busy || disabled}
      aria-busy={busy || undefined}
    >
      {busy && <LoaderCircle size={14} className="spin" aria-hidden="true" />}
      {children}
    </button>
  );
}

/**
 * One operation at a time (FR-UI-55): `start` runs `work` unless the same operation is
 * already in flight, in which case it hands back that operation's promise and dispatches
 * nothing. The guard is a ref, set before the first await, so two activations in one tick
 * (a double click, Enter then a click) cannot both get through before React re-renders the
 * busy state. Every placement that shares one guard shares its busy state and its outcome.
 */
export function useSingleFlight() {
  const inFlight = useRef(new Map<string, Promise<unknown>>());
  const [busy, setBusy] = useState(false);
  const start = useCallback(<T,>(work: () => Promise<T>, key = ""): Promise<T> => {
    const running = inFlight.current.get(key);
    if (running !== undefined) {
      return running as Promise<T>;
    }
    const settle = (): void => {
      inFlight.current.delete(key);
      setBusy(inFlight.current.size > 0);
    };
    const promise = Promise.resolve()
      .then(work)
      .finally(settle);
    inFlight.current.set(key, promise);
    setBusy(true);
    return promise;
  }, []);
  const pending = useCallback((key = ""): boolean => inFlight.current.has(key), []);
  return { busy, start, pending };
}

/**
 * One action a screen posts directly (no confirmation dialog): `busy` while in flight, the
 * outcome reported to the banner when it returns, a dropped connection reported as a
 * refusal. `ok` decides success (default: not refused); `said` replaces the success
 * sentence with the screen's own (its toast says the same). A second activation of the same
 * action with the same body while the first is pending posts nothing and resolves with the
 * first one's answer (FR-UI-55).
 */
export function useReportedAction() {
  const { report, clear } = useOutcome();
  const { busy, start } = useSingleFlight();
  const run = useCallback(
    (
      action: string,
      body: Record<string, unknown>,
      options: {
        ok?: (result: ActionResult) => boolean;
        said?: (result: ActionResult) => string;
        onDone?: (result: ActionResult) => void;
        toast?: boolean;
      } = {},
    ): Promise<ActionResult> =>
      start(() => {
        clear();
        return performAction(action, body)
          .catch(
            (failure: unknown): ActionResult => ({
              action,
              error: failure instanceof Error ? failure.message : String(failure),
            }),
          )
          .then((result) => {
            const ok = options.ok !== undefined ? options.ok(result) : !isRefused(result);
            const outcome = outcomeOf(ok ? result : { ...result, refused: true });
            if (ok && options.said !== undefined) {
              outcome.what = options.said(result);
            }
            report(outcome, { toast: options.toast });
            if (ok) {
              options.onDone?.(result);
            }
            return result;
          });
      }, `${action}\u0000${JSON.stringify(body)}`),
    [report, clear, start],
  );
  return { busy, run };
}

/** Why the submit button beside it is disabled, said in words (FR-UI-36). */
export function DisabledReason({ id, reason }: { id?: string; reason: string | null }) {
  if (reason === null || reason === "") {
    return null;
  }
  return (
    <span id={id} className="disabled-reason">
      {reason}
    </span>
  );
}
