/**
 * Menu — the overflow "⋯ More actions" (FR-UI-69, B.4).
 *
 * The disclosure pattern: `button[aria-haspopup=menu][aria-expanded]` opens a `role=menu`
 * list of `role=menuitem` entries. Arrow keys move between items (Home/End jump), Esc closes
 * and returns focus to the trigger, a click outside closes it. Destructive items come last,
 * after a divider, in red. **Every item is a `button.button`**, so the action census
 * (TC-UI-25, B.1-6) still counts it.
 */

import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { MoreHorizontal } from "lucide-react";

export interface MenuItem {
  label: string;
  onSelect: () => void;
  /** A destructive item: listed last, after a divider, in red. */
  danger?: boolean;
  disabled?: boolean;
  /** Why a disabled item cannot be used, linked to it by `aria-describedby`. */
  reason?: string;
}

export function Menu({
  label,
  items,
  trigger,
  triggerClass = "icon-button menu-trigger",
  onOpenChange,
}: {
  /** The trigger's accessible name ("More actions for Ines Moreau"). */
  label: string;
  items: MenuItem[];
  trigger?: ReactNode;
  triggerClass?: string;
  onOpenChange?: (open: boolean) => void;
}) {
  const [open, setOpenState] = useState(false);
  /** The fixed position of the list, once its size is known. It opens in a portal so a
   * table's `overflow-x` scroll container cannot clip the last row's menu. */
  const [placed, setPlaced] = useState<{ top?: number; bottom?: number; left: number } | null>(null);
  const menuId = useId();
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);
  const ordered = [...items.filter((item) => !item.danger), ...items.filter((item) => item.danger)];
  const firstDanger = ordered.findIndex((item) => item.danger);

  const setOpen = (next: boolean): void => {
    setOpenState(next);
    onOpenChange?.(next);
  };

  const entries = (): HTMLButtonElement[] =>
    Array.from(listRef.current?.querySelectorAll<HTMLButtonElement>("[role=menuitem]:not(:disabled)") ?? []);

  // Measure before paint: the list is in the DOM (in a portal) but hidden until placed.
  useLayoutEffect(() => {
    if (!open) {
      setPlaced(null);
      return;
    }
    const trigger = triggerRef.current;
    const list = listRef.current;
    if (trigger === null || list === null) return;
    const rect = trigger.getBoundingClientRect();
    const box = list.getBoundingClientRect();
    const gap = 4;
    const margin = 8;
    const left = Math.max(margin, Math.min(rect.right - box.width, window.innerWidth - box.width - margin));
    const below = window.innerHeight - rect.bottom;
    if (below < box.height + gap && rect.top > box.height + gap) {
      setPlaced({ bottom: window.innerHeight - rect.top + gap, left });
    } else {
      setPlaced({ top: rect.bottom + gap, left });
    }
  }, [open, items.length]);

  useEffect(() => {
    if (!open) return;
    entries()[0]?.focus();
    const onDown = (event: PointerEvent): void => {
      const target = event.target as Node;
      if (!listRef.current?.contains(target) && !triggerRef.current?.contains(target)) setOpen(false);
    };
    // A fixed-position list would drift from its trigger, so a viewport change closes it.
    const onViewport = (): void => setOpen(false);
    // Esc closes the menu wherever the focus is: with every item unavailable, none can take it
    // and the list's own key handler never hears the key.
    const onEscape = (event: globalThis.KeyboardEvent): void => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      close();
    };
    document.addEventListener("keydown", onEscape);
    document.addEventListener("pointerdown", onDown);
    window.addEventListener("resize", onViewport);
    document.addEventListener("scroll", onViewport, true);
    return () => {
      document.removeEventListener("keydown", onEscape);
      document.removeEventListener("pointerdown", onDown);
      window.removeEventListener("resize", onViewport);
      document.removeEventListener("scroll", onViewport, true);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const close = (): void => {
    setOpen(false);
    triggerRef.current?.focus();
  };

  const onKey = (event: KeyboardEvent<HTMLDivElement>): void => {
    const list = entries();
    const at = list.indexOf(document.activeElement as HTMLButtonElement);
    const move = (index: number): void => list[(index + list.length) % list.length]?.focus();
    if (event.key === "ArrowDown") move(at + 1);
    else if (event.key === "ArrowUp") move(at - 1);
    else if (event.key === "Home") move(0);
    else if (event.key === "End") move(list.length - 1);
    else if (event.key === "Escape" || event.key === "Tab") {
      if (event.key === "Escape") event.preventDefault();
      close();
      return;
    } else return;
    event.preventDefault();
  };

  return (
    <span className="menu">
      <button
        ref={triggerRef}
        type="button"
        className={triggerClass}
        aria-label={label}
        title={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen(!open)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" && !open) {
            event.preventDefault();
            setOpen(true);
          }
        }}
      >
        {trigger ?? <MoreHorizontal size={18} aria-hidden="true" />}
      </button>
      {open && createPortal(
        <div
          ref={listRef}
          id={menuId}
          role="menu"
          aria-label={label}
          className="menu-list"
          style={menuStyle(placed)}
          onKeyDown={onKey}
        >
          {ordered.map((item, index) => (
            <span key={item.label} className="menu-entry">
              {index === firstDanger && firstDanger > 0 && <hr className="menu-divider" aria-hidden="true" />}
              <button
                type="button"
                role="menuitem"
                tabIndex={-1}
                disabled={item.disabled}
                aria-describedby={item.reason !== undefined
                  ? `${menuId}-reason-${index}` : undefined}
                className={`button menu-item${item.danger ? " menu-item-danger" : ""}`}
                onClick={() => {
                  close();
                  item.onSelect();
                }}
              >
                {item.label}
              </button>
              {item.reason !== undefined && (
                <span id={`${menuId}-reason-${index}`} className="disabled-reason">
                  {item.reason}
                </span>
              )}
            </span>
          ))}
        </div>,
        document.body,
      )}
    </span>
  );
}

/** The portal list's fixed position; it stays hidden for the single pre-measure paint. */
function menuStyle(placed: { top?: number; bottom?: number; left: number } | null): CSSProperties {
  return {
    position: "fixed",
    left: placed?.left ?? 0,
    top: placed?.top ?? "auto",
    bottom: placed?.bottom ?? "auto",
    right: "auto",
    visibility: placed === null ? "hidden" : "visible",
  };
}
