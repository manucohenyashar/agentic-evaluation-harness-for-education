import { useCallback, useEffect, useRef, useState } from "react";
import { performAction, type ActionResult } from "../api";
import { BusyButton, outcomeOf, outcomeSentence, useOutcome, useSingleFlight } from "./Outcome";

/** The control focused last outside any dialog: an opener that went disabled (and so lost
 * focus) while it priced its confirmation is still where focus goes back to. */
let lastFocused: HTMLElement | null = null;
if (typeof document !== "undefined") {
  document.addEventListener("focusin", (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.closest("[role=dialog]") === null) {
      lastFocused = target;
    }
  });
}

/** Open dialogs, newest last: Esc closes only the newest one. */
const openDialogs: symbol[] = [];

/** Where focus goes when a dialog closes: its opener when it can still take focus, else the
 * screen's heading, so focus is never dropped on the page body. */
function restoreFocus(opener: HTMLElement | null): void {
  if (opener !== null && opener.isConnected && !opener.matches(":disabled")) {
    opener.focus();
    return;
  }
  const heading = document.querySelector<HTMLElement>("main h1, h1");
  if (heading !== null) {
    if (!heading.hasAttribute("tabindex")) heading.setAttribute("tabindex", "-1");
    heading.focus();
  }
}

/**
 * A confirmation's keyboard behaviour (NFR-UI-07, TC-LIVE-UI-01's open → Esc → confirm):
 * focus moves to the dialog's first enabled button when it opens, Esc closes it (only the
 * newest open dialog, and not while its action is in flight), and focus goes back to the
 * control that opened it when it closes. Returns the ref the dialog element carries.
 */
export function useDialogKeys(onEscape: () => void, busy: boolean) {
  const dialog = useRef<HTMLDivElement | null>(null);
  const escape = useRef(onEscape);
  escape.current = onEscape;
  const blocked = useRef(busy);
  blocked.current = busy;
  useEffect(() => {
    const active = document.activeElement;
    const opener =
      active instanceof HTMLElement && active !== document.body ? active : lastFocused;
    const node = dialog.current;
    const id = Symbol("dialog");
    openDialogs.push(id);
    node?.querySelector<HTMLElement>("button:not([disabled])")?.focus();
    const onKey = (event: KeyboardEvent): void => {
      if (event.key !== "Escape" || openDialogs[openDialogs.length - 1] !== id) return;
      if (!blocked.current) {
        event.preventDefault();
        escape.current();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      openDialogs.splice(openDialogs.indexOf(id), 1);
      const focused = document.activeElement;
      const lost = focused === null || focused === document.body || node?.contains(focused);
      if (lost) restoreFocus(opener);
    };
  }, []);
  return dialog;
}

/**
 * The outcome's wording: a refused action is the console's own refusal, prefixed as
 * refused — the console never reports a refused action as done.
 */
export function outcomeText(result: ActionResult): string {
  return outcomeSentence(outcomeOf(result));
}

/**
 * One pending action behind a confirmation (FR-UI-05): what the teacher asked for, the
 * control it will run, and the body the confirmation posts — nothing posts until the
 * confirming button is pressed (TC-UI-05: while the dialog is open, and after it is
 * cancelled, the store does not change).
 */
export interface PendingAction {
  /** The dialog's own name — it must say what will happen ("Publish this package"). */
  title: string;
  /** What the action does, in the console's words, as the dialog's first paragraph. */
  description: string;
  /** The button's label for confirming: the action's verb, never a bare "OK". */
  confirm: string;
  /** The enumerated control action, verbatim (`CONTROL_SURFACE_ACTIONS`). */
  action: string;
  body: Record<string, unknown>;
  /** The success sentence in the teacher's words, when the server's own would carry
   * internal names (FR-UI-23) — or built from the result, to keep the server's own teacher
   * sentences that follow its internal opening. */
  said?: string | ((result: ActionResult) => string);
}

/**
 * The confirmation's dialog: a `role=dialog` that names the action, its Cancel button and
 * its confirming button. The result is reported back whatever it was: a refused action is
 * the console's own refusal, shown as it was refused, never reported as done.
 */
export function ConfirmDialog({
  pending,
  onClose,
  onDone,
}: {
  pending: PendingAction;
  onClose: () => void;
  onDone: (result: ActionResult) => void;
}) {
  const { busy, start } = useSingleFlight();
  const { clear } = useOutcome();
  const dialog = useDialogKeys(onClose, busy);

  // One confirmed action posts once (FR-UI-55): a second press, or Enter on the focused
  // button while the first is in flight, joins the pending one instead of posting again.
  const run = (): void => {
    void start(() => {
      clear();
      return performAction(pending.action, pending.body).then(
        (result) => onDone(result),
        (failure: unknown) =>
          onDone({
            action: pending.action,
            error: failure instanceof Error ? failure.message : String(failure),
          }),
      );
    });
  };

  return (
    <div
      ref={dialog}
      role="dialog"
      aria-modal="true"
      aria-label={pending.title}
      className="dialog"
    >
      <h2>{pending.title}</h2>
      <p>{pending.description}</p>
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onClose} disabled={busy}>
          Cancel
        </button>
        <BusyButton className="button button-primary" onClick={run} busy={busy}>
          {pending.confirm}
        </BusyButton>
      </div>
    </div>
  );
}

/**
 * One screen's action state: the pending confirmation it opened and the outcome of the last
 * one. `open` stages the dialog, `finish` reports the result whatever it was — in the
 * shell's outcome banner (FR-UI-24) with its toast; a refusal is the console's own
 * what / why / next, never reported as done (FR-UI-25).
 */
export function useActionState(afterDone?: () => void) {
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [outcome, setOutcome] = useState<string | null>(null);
  const { report } = useOutcome();

  const open = useCallback((next: PendingAction) => setPending(next), []);
  const close = useCallback(() => setPending(null), []);
  const finish = useCallback(
    (result: ActionResult) => {
      const own = pending?.said;
      const said = outcomeOf(result, typeof own === "function" ? own(result) : own);
      setPending(null);
      setOutcome(outcomeSentence(said));
      report(said);
      afterDone?.();
    },
    [afterDone, report, pending],
  );

  return { pending, outcome, open, close, finish };
}
