import { useCallback, useState, type ReactNode } from "react";
import { performAction, type ActionResult } from "../api";
import { BusyButton, outcomeOf, outcomeSentence, useOutcome, useSingleFlight } from "./Outcome";
import { Dialog, useModal } from "./ui/Dialog";

/**
 * A confirmation's keyboard behaviour (NFR-UI-07/14, TC-LIVE-UI-01's open → Esc → confirm),
 * for a screen that builds its own `<dialog>`: it opens modally, focus moves to its first
 * enabled button, Esc closes it (not while its action is in flight), and focus goes back to
 * the control that opened it. The returned ref goes on a `<dialog>` element (FR-UI-68).
 */
export function useDialogKeys(onEscape: () => void, busy: boolean) {
  return useModal(onEscape, busy);
}

/** Confirm labels that name an action the teacher cannot simply take back: their dialog is
 * the danger variant, its button red (FR-UI-67/68). */
const DESTRUCTIVE = /^(delete|remove|take off|cancel the|stop the|close)\b/i;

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
  /** An optional prominent block under the description — the priced figure a confirmation
   * repeats (FR-UI-86), rendered as the screen provides it. */
  detail?: ReactNode;
  /** The button's label for confirming: the action's verb, never a bare "OK". */
  confirm: string;
  /** The enumerated control action, verbatim (`CONTROL_SURFACE_ACTIONS`). */
  action: string;
  body: Record<string, unknown>;
  /** The success sentence in the teacher's words, when the server's own would carry
   * internal names (FR-UI-23) — or built from the result, to keep the server's own teacher
   * sentences that follow its internal opening. */
  said?: string | ((result: ActionResult) => string);
  /** The danger variant: the confirm button is red and the description names the
   * consequence. Defaults from the confirm label's verb (Delete, Remove, Take off, Cancel the,
   * Stop the, Close). */
  danger?: boolean;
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

  const danger = pending.danger ?? DESTRUCTIVE.test(pending.confirm);
  return (
    <Dialog
      title={pending.title}
      onCancel={onClose}
      busy={busy}
      variant={danger ? "danger" : "confirm"}
      actions={
        <>
          <button type="button" className="button button-secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <BusyButton
            className={danger ? "button button-danger" : "button button-primary"}
            onClick={run}
            busy={busy}
          >
            {pending.confirm}
          </BusyButton>
        </>
      }
    >
      <p>{pending.description}</p>
      {pending.detail}
    </Dialog>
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
