/**
 * Dialog (FR-UI-68, B.4): every confirmation is a native `<dialog>` opened with
 * `showModal()`. The browser centres it over a `scrim` backdrop and makes the page behind it
 * inert — so Enter or a click on the page behind an open "Delete this class" dialog does
 * nothing (VI-170). Esc cancels (not while the action is in flight). Focus moves to the
 * dialog's first enabled button when it opens and returns to the control that opened it
 * when it closes, or to the screen's heading when that control is gone.
 *
 * Variants: `confirm` (the default), `danger` (the confirm button is red and the text names
 * the consequence) and `form`. The element keeps `role="dialog"`, `aria-modal`, its
 * accessible name and the `.dialog` class the tests read.
 *
 * a11y: the dialog is labelled by its title; Tab cycles inside it (the page is inert); the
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

/**
 * The modal behaviour, for any `<dialog>` element: opens it with `showModal()` on mount,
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
      if (typeof node.showModal === "function") node.showModal();
      else node.setAttribute("open", "");
    }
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
      node.removeEventListener("cancel", onNativeCancel);
      const focused = document.activeElement;
      const lost = focused === null || focused === document.body || node.contains(focused);
      if (node.open && typeof node.close === "function") node.close();
      if (lost) restoreFocus(opener);
    };
    // The dialog opens once per mount; later prop changes reach the refs above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // A browser without a native Esc on `<dialog>` (or a dialog shown without showModal)
  // still closes on Esc: only the newest open dialog answers.
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      const node = ref.current;
      if (node === null) return;
      const dialogs = Array.from(document.querySelectorAll("dialog[open]"));
      if (dialogs[dialogs.length - 1] !== node) return;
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
