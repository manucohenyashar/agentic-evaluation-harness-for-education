/**
 * The three state tiers rendered (FR-UI-14, design delta §3.3.8): the toast a completed
 * action confirms in, the inline note beside the thing it is about, and the banner a
 * screen-level state persists in. Icon and label carry every state together with the
 * token colour (`CT-UI-10` — never colour alone), and no busy state is ever a spinner in
 * mid-content: content areas show skeletons, jobs show progress bars fed by the counts the
 * server's reads supply (`CT-UI-08`).
 */

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { CircleCheck, CircleX, TriangleAlert, X } from "lucide-react";
import { failureSentence, type StateMessage } from "./model";
import { OutcomeText, type Outcome } from "../components/Outcome";
import { TOAST_CLEAR, TOAST_DISMISS } from "../wizard/vocabulary";

/** The toast's auto-dismiss (§3.3.8: five seconds). One named constant, one meaning. */
const TOAST_AUTO_DISMISS_MS = 5000;

/** One toast raised somewhere in the shell; the host stacks them top-right. `id` is the
 * stable event id of a polled transition (FR-UI-57): a toast carrying one that this tab has
 * dismissed — one at a time or with Clear — is not raised again, while a later event with a
 * different id still is. */
export interface Toast {
  kind: "success" | "failure";
  text: string;
  id?: string;
  /** An action's outcome (FR-UI-24): the toast shows its whole sentence — what happened,
   * why (for a refusal) and what to do next. */
  outcome?: Outcome;
}

const ToastContext = createContext<(toast: Toast) => void>(() => undefined);

/** Raise a toast: the transient confirmation of a completed action (never the only
 * carrier of an error — a failure that matters also renders in its place). */
export function useToast(): (toast: Toast) => void {
  return useContext(ToastContext);
}

/** The host: stacks the toasts top-right and dismisses each after five seconds. Every toast
 * carries a **Dismiss notification** control and, while any are present, the stack carries a
 * **Clear notifications** one — both remove transient toasts only (CT-UI-14): the outcome
 * banner, the inline notes, the dialogs and the job reads live outside this host and Clear
 * touches none of them (FR-UI-57). Auto-dismiss pauses while focus is inside the stack and
 * resumes when it leaves; a removal that orphans the focus moves it to the next toast's
 * dismiss control or, when none remain, to the page heading. The host is the live region;
 * the outcome banner (FR-UI-24) is the one `status` a screen reader and a test find for an
 * action's outcome, so a toast repeating it is not a second one. */
export function ToastHost({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ key: number; toast: Toast }[]>([]);
  const nextKey = useRef(0);
  // The stable event ids this tab has dismissed (§4.8.8: clearing removes the existing
  // event, not future events — a *new* event's id was never dismissed and still shows).
  const dismissedIds = useRef(new Set<string>());
  const hostRef = useRef<HTMLDivElement | null>(null);
  // Set by a user-initiated dismissal while the focus was inside the stack; consumed by the
  // effect below once the removal has committed, so the focus is not left on a removed
  // control (NFR-UI-07).
  const restoreFocus = useRef(false);
  const [focusWithin, setFocusWithin] = useState(false);

  const raise = useCallback((toast: Toast) => {
    // A dismissed event does not come back, and one already on the stack does not duplicate.
    if (toast.id !== undefined && dismissedIds.current.has(toast.id)) return;
    const key = nextKey.current;
    nextKey.current += 1;
    setToasts((current) => {
      if (toast.id !== undefined && current.some((entry) => entry.toast.id === toast.id)) {
        return current;
      }
      return [...current, { key, toast }];
    });
  }, []);

  const remove = useCallback((key: number) => {
    setToasts((current) => current.filter((entry) => entry.key !== key));
  }, []);

  const dismiss = useCallback((key: number, id: string | undefined) => {
    restoreFocus.current = hostRef.current?.contains(document.activeElement) ?? false;
    if (id !== undefined) dismissedIds.current.add(id);
    remove(key);
  }, [remove]);

  const clearAll = useCallback(() => {
    restoreFocus.current = hostRef.current?.contains(document.activeElement) ?? false;
    // One pass over the entries about to go: only their events stop returning.
    setToasts((current) => {
      for (const { toast } of current) {
        if (toast.id !== undefined) dismissedIds.current.add(toast.id);
      }
      return [];
    });
  }, []);

  // The focus restore after a user-initiated removal: the next toast's dismiss control, or
  // the page's own heading (a stable visible target, §4.8.8) when the stack is empty.
  useEffect(() => {
    const host = hostRef.current;
    if (host === null) return;
    const active = host.ownerDocument.activeElement;
    const inside = active !== null && host.contains(active);
    // Removing the focused control fires no blur, so the pause is settled here: without this
    // a toast raised later would believe the teacher is still in the stack and never leave.
    setFocusWithin(inside);
    if (!restoreFocus.current) return;
    restoreFocus.current = false;
    if (inside) return; // focus stayed on a live control
    const nextControl = host.querySelector<HTMLElement>(".toast-dismiss");
    if (nextControl !== null) {
      nextControl.focus();
      return;
    }
    const heading =
      host.ownerDocument.querySelector<HTMLElement>("main h1") ??
      host.ownerDocument.querySelector<HTMLElement>("main");
    heading?.focus();
  }, [toasts]);

  return (
    <ToastContext.Provider value={raise}>
      {children}
      <div
        className="toast-host"
        aria-live="polite"
        ref={hostRef}
        onFocus={() => setFocusWithin(true)}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setFocusWithin(false);
          }
        }}
      >
        {/* Newest on top: the latest answer is the first thing in the stack. */}
        {[...toasts].reverse().map((entry) => (
          <ToastItem
            key={entry.key}
            entry={entry}
            paused={focusWithin}
            onDismiss={dismiss}
            onDone={remove}
          />
        ))}
        {toasts.length > 0 && (
          <button type="button" className="toast-clear" onClick={clearAll}>
            {TOAST_CLEAR}
          </button>
        )}
      </div>
    </ToastContext.Provider>
  );
}

function ToastItem({ entry, paused, onDismiss, onDone }: {
  entry: { key: number; toast: Toast };
  paused: boolean;
  onDismiss: (key: number, id: string | undefined) => void;
  onDone: (key: number) => void;
}) {
  const { key, toast } = entry;
  // Auto-dismiss while the focus is elsewhere; paused — with the timer dropped, not merely
  // held — while the teacher works inside the stack (§4.8.8). The callbacks are stable, so
  // an unrelated re-render neither restarts nor cancels the countdown.
  useEffect(() => {
    if (paused) return;
    const timer = window.setTimeout(() => onDone(key), TOAST_AUTO_DISMISS_MS);
    return () => window.clearTimeout(timer);
  }, [paused, key, onDone]);
  const Glyph = toast.kind === "success" ? CircleCheck : CircleX;
  return (
    <div className={`toast toast-${toast.kind}${toast.outcome ? " toast-outcome" : ""}`}
      data-outcome={toast.outcome ? (toast.outcome.refused ? "refused" : "done") : undefined}>
      <Glyph size={16} aria-hidden="true" />
      {toast.outcome ? <OutcomeText outcome={toast.outcome} /> : <span>{toast.text}</span>}
      <button
        type="button"
        className="toast-dismiss"
        aria-label={TOAST_DISMISS}
        title={TOAST_DISMISS}
        onClick={() => onDismiss(key, toast.id)}
      >
        <X size={14} aria-hidden="true" />
      </button>
    </div>
  );
}

/**
 * The banner (FR-CONSOLE-33's shape): top of the content area, persists until acted on,
 * and always names what failed, why, and the next action as its button. One template, one
 * click: the button is the message's `next_action` re-dispatching the same action.
 */
export function Banner({ message, onAction }: { message: StateMessage; onAction?: () => void }) {
  return (
    <div role="alert" className="banner banner-danger">
      <TriangleAlert size={16} aria-hidden="true" />
      <div className="banner-body">
        <strong>{message.what}</strong>
        {message.why !== "" && <span> — {message.why}</span>}
      </div>
      {message.next_action !== null && onAction !== undefined && (
        <button type="button" className="button" onClick={onAction}>
          {message.next_action}
        </button>
      )}
    </div>
  );
}

/**
 * The inline note: next to the thing it is about, staying until resolved. A field's
 * validation and a per-item status render here, with the failure sentence spoken.
 */
export function InlineNote({ message }: { message: StateMessage }) {
  const Glyph = message.kind === "failure" ? TriangleAlert : CircleCheck;
  return (
    <p role={message.kind === "failure" ? "alert" : "status"} className={`inline-note inline-${message.kind}`}>
      <Glyph size={14} aria-hidden="true" />
      <span>{failureSentence(message)}</span>
    </p>
  );
}

/**
 * The busy placeholder for a content area (§3.3.8): skeleton blocks, never a spinner in
 * mid-content. The text is said for the screen reader, spelled here so the wording is the
 * screens' one "Reading." line.
 */
export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="skeleton" aria-label="Reading.">
      {Array.from({ length: lines }, (_, index) => (
        <div key={index} className="skeleton-line" aria-hidden="true" />
      ))}
    </div>
  );
}

/**
 * The progress bar on a job: the counts the server's read supplied, nothing derived
 * (`CT-UI-08`). A read that names no total renders the label alone — no fabricated share.
 * The jobs screen is a later story's route (#766); this is the state model's bar it
 * renders, so a job's progress arrives as a labelled bar, never a spinner in mid-content.
 */
export function ProgressBar({ done, total, label }: {
  done: number | null;
  total: number | null;
  label: string;
}) {
  return (
    <div className="progress">
      <progress
        value={done === null || total === null || total === 0 ? undefined : done}
        max={total === null || total === 0 ? undefined : total}
        aria-label={label}
      />
      <span>
        {done !== null && total !== null ? `${done} of ${total} done` : label}
      </span>
    </div>
  );
}
