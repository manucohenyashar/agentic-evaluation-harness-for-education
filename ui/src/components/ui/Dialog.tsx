/**
 * Dialog (FR-UI-68, B.4): every confirmation is a native `<dialog>`, modal: centred over a
 * `scrim`, with the page behind it made `inert` — so Enter or a click on the page behind an
 * open "Delete this class" dialog does nothing (VI-170). The one region left live is the
 * notification stack (FR-UI-57): a toast raised while a dialog is open can still be read,
 * dismissed and cleared. (`showModal()` would make the stack inert too, so the modality is
 * the `inert` attribute on everything else, restored when the dialog closes.) Esc cancels (not while the action is in flight). Focus moves to the
 * dialog's first enabled button when it opens and returns to the control that opened it
 * when it closes, or to the screen's heading when that control is gone.
 *
 * Variants: `confirm` (the default), `danger` (the confirm button is red and the text names
 * the consequence) and `form`. The element keeps `role="dialog"`, `aria-modal`, its
 * accessible name and the `.dialog` class the tests read.
 *
 * a11y: the dialog is labelled by its title; Tab cycles through it and any live toast, and
 * never leaves for the browser's own controls; the
 * opener regains focus on close (NFR-UI-14).
 */

import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";

/** The control focused last outside any dialog: an opener that went disabled (and so lost
 * focus) while it priced its confirmation is still where focus goes back to. */
let lastFocused: HTMLElement | null = null;
if (typeof document !== "undefined") {
  document.addEventListener("focusin", (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.closest("dialog, [role=dialog]") === null) {
      lastFocused = target;
    }
  });
}

/** Where focus goes when a dialog closes: its opener when it can still take focus, else the
 * screen's heading, so focus is never dropped on the page body. */
export function restoreFocus(opener: HTMLElement | null): void {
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

/** The element that opened a dialog: what has focus now, else the last control focused. */
export function currentOpener(): HTMLElement | null {
  const active = typeof document === "undefined" ? null : document.activeElement;
  return active instanceof HTMLElement && active !== document.body ? active : lastFocused;
}

const TABBABLE = [
  "a[href]", "button:not([disabled])", "input:not([disabled])", "select:not([disabled])",
  "textarea:not([disabled])", "summary", "[tabindex]:not([tabindex='-1'])",
].join(", ");

/** The controls Tab visits while `dialog` is open: its own, then a live toast's. */
function tabStops(dialog: HTMLElement): HTMLElement[] {
  return [dialog, ...Array.from(document.querySelectorAll<HTMLElement>(LIVE_BEHIND))]
    .flatMap((region) => Array.from(region.querySelectorAll<HTMLElement>(TABBABLE)))
    .filter((control) => control.tabIndex >= 0 && control.getClientRects().length > 0);
}

/** The regions that stay live behind a modal dialog: the notification stack. */
const LIVE_BEHIND = ".toast-host";

/**
 * Makes everything in the document inert except `keep` and the live regions; returns the
 * undo. Only elements this call made inert are restored, so stacked dialogs unwind cleanly.
 */
function inertAllBut(keep: HTMLElement): () => void {
  const keepers = [keep, ...Array.from(document.querySelectorAll<HTMLElement>(LIVE_BEHIND))];
  const marked: HTMLElement[] = [];
  const visit = (parent: Element): void => {
    for (const child of Array.from(parent.children)) {
      if (!(child instanceof HTMLElement)) continue;
      if (keepers.includes(child)) continue;
      if (keepers.some((keeper) => child.contains(keeper))) {
        visit(child);
      } else if (!child.inert && child.tagName !== "SCRIPT" && child.tagName !== "STYLE") {
        child.inert = true;
        marked.push(child);
      }
    }
  };
  visit(document.body);
  return () => {
    for (const element of marked) element.inert = false;
  };
}

/**
 * The modal behaviour, for any `<dialog>` element: opens it on mount with the page behind
 * inert,
 * routes Esc to `onCancel` (ignored while `busy`), focuses the first enabled button, and on
 * unmount closes it and returns focus to the opener. Returns the ref the element carries.
 */
export function useModal(onCancel: () => void, busy: boolean, side?: boolean) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const cancel = useRef(onCancel);
  cancel.current = onCancel;
  const blocked = useRef(busy);
  blocked.current = busy;

  useLayoutEffect(() => {
    const node = ref.current;
    if (node === null) return;
    const opener = currentOpener();
    if (!node.open) {
      if (typeof node.show === "function") node.show();
      else node.setAttribute("open", "");
    }
    const release = inertAllBut(node);
    const first = node.querySelector<HTMLElement>(
      side ? "button:not([disabled]), a[href], input, select, textarea" : "button:not([disabled])",
    );
    first?.focus();
    const onNativeCancel = (event: Event): void => {
      // The browser's own Esc: keep the element open and let React decide.
      event.preventDefault();
      if (!blocked.current) cancel.current();
    };
    node.addEventListener("cancel", onNativeCancel);
    return () => {
      release();
      node.removeEventListener("cancel", onNativeCancel);
      const focused = document.activeElement;
      const lost = focused === null || focused === document.body || node.contains(focused);
      if (node.open && typeof node.close === "function") node.close();
      if (lost) restoreFocus(opener);
    };
    // The dialog opens once per mount; later prop changes reach the refs above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Esc closes the newest open dialog only (a non-modal `<dialog>` has no native Esc), and Tab
  // wraps from its last control to its first (Shift+Tab the other way).
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if ((event.key !== "Escape" && event.key !== "Tab") || event.defaultPrevented) return;
      const node = ref.current;
      if (node === null) return;
      const dialogs = Array.from(document.querySelectorAll("dialog[open]"));
      if (dialogs[dialogs.length - 1] !== node) return;
      if (event.key === "Tab") {
        const stops = tabStops(node);
        if (stops.length === 0) return;
        const edge = event.shiftKey ? stops[0] : stops[stops.length - 1];
        const focused = document.activeElement;
        if (focused !== edge && stops.includes(focused as HTMLElement)) return;
        event.preventDefault();
        (event.shiftKey ? stops[stops.length - 1] : stops[0])?.focus();
        return;
      }
      event.preventDefault();
      if (!blocked.current) cancel.current();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return ref;
}

export type DialogVariant = "confirm" | "danger" | "form";

/**
 * A modal dialog: its title as the heading and accessible name, its body, and its actions
 * row (Cancel first, the action last). Render it only while it is open; unmounting closes it.
 */
export function Dialog({
  title,
  onCancel,
  busy = false,
  variant = "confirm",
  actions,
  className,
  children,
}: {
  title: string;
  onCancel: () => void;
  busy?: boolean;
  variant?: DialogVariant;
  actions?: ReactNode;
  className?: string;
  children?: ReactNode;
}) {
  const ref = useModal(onCancel, busy);
  return (
    <dialog
      ref={ref}
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className={`dialog dialog-${variant}${className ? ` ${className}` : ""}`}
    >
      <h2>{title}</h2>
      {children}
      {actions !== undefined && <div className="dialog-actions">{actions}</div>}
    </dialog>
  );
}

/**
 * Drawer / Sheet (B.4): a side panel on the same modal element — the help drawer on the
 * right, the phone navigation on the left — over the scrim, sliding in at `duration.base`.
 */
export function Drawer({
  title,
  side = "right",
  onClose,
  className,
  children,
}: {
  title: string;
  side?: "left" | "right";
  onClose: () => void;
  className?: string;
  children?: ReactNode;
}) {
  const ref = useModal(onClose, false, true);
  return (
    <dialog
      ref={ref}
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className={`drawer drawer-${side}${className ? ` ${className}` : ""}`}
    >
      <div className="drawer-head">
        <h2>{title}</h2>
        <button type="button" className="icon-button" aria-label="Close" title="Close" onClick={onClose}>
          <span aria-hidden="true">✕</span>
        </button>
      </div>
      <div className="drawer-body">{children}</div>
    </dialog>
  );
}
