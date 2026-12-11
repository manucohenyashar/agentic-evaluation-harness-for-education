/**
 * Button, IconButton, SplitButton (FR-UI-67, B.4).
 *
 * Five variants, one look per role (VI-006): `primary` (brand fill — at most one visible per
 * view region), `secondary` (brand-subtle fill, brand text), `tertiary` (ghost), `danger`
 * (red fill — only inside a confirmation) and `danger-ghost` (red text — the trigger of a
 * destructive action). Three heights: `sm` 32, `md` 40, `lg` 48 px; below `md` every button
 * is at least 44 px tall (A11Y 2.5.8). A disabled primary keeps the primary shape in
 * `brandDisabled` (VI-237) and says why directly beneath it, linked by `aria-describedby`.
 *
 * Classes: every button keeps `button`, and the primary keeps `button-primary`, which the
 * action census (TC-UI-25) and the walk read.
 */

import { useId, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { ChevronDown, LoaderCircle } from "lucide-react";
import { Menu, type MenuItem } from "./Menu";

export type ButtonVariant = "primary" | "secondary" | "tertiary" | "danger" | "danger-ghost";
export type ButtonSize = "sm" | "md" | "lg";

/** The classes a variant and size carry; `button` always, `button-primary` for the primary. */
export function buttonClass(variant: ButtonVariant = "secondary", size: ButtonSize = "md"): string {
  return `button button-${variant} button-${size}`;
}

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  icon,
  reason,
  className,
  disabled,
  children,
  type = "button",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  icon?: ReactNode;
  /** Why the button is disabled, said under it. */
  reason?: string | null;
}) {
  const reasonId = useId();
  const showReason = disabled === true && reason !== undefined && reason !== null && reason !== "";
  const button = (
    <button
      {...rest}
      type={type}
      className={`${buttonClass(variant, size)}${className ? ` ${className}` : ""}`}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      aria-describedby={showReason ? reasonId : rest["aria-describedby"]}
    >
      {loading ? <LoaderCircle size={14} className="spin" aria-hidden="true" /> : icon}
      {children}
    </button>
  );
  if (!showReason) return button;
  return (
    <span className="button-with-reason">
      {button}
      <span id={reasonId} className="disabled-reason">
        {reason}
      </span>
    </span>
  );
}

/** A square icon-only button: the accessible name is required, and shown as a tooltip. */
export function IconButton({
  label,
  children,
  className,
  type = "button",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      {...rest}
      type={type}
      aria-label={label}
      title={label}
      className={`icon-button${className ? ` ${className}` : ""}`}
    >
      {children}
    </button>
  );
}

/** The main action with a menu of its alternatives ("Download ▾"). */
export function SplitButton({
  label,
  onClick,
  items,
  variant = "secondary",
  menuLabel,
}: {
  label: string;
  onClick: () => void;
  items: MenuItem[];
  variant?: ButtonVariant;
  menuLabel?: string;
}) {
  const [, setOpen] = useState(false);
  return (
    <span className="split-button">
      <button type="button" className={buttonClass(variant)} onClick={onClick}>
        {label}
      </button>
      <Menu
        label={menuLabel ?? `More ways to ${label.toLowerCase()}`}
        items={items}
        trigger={<ChevronDown size={16} aria-hidden="true" />}
        triggerClass={`${buttonClass(variant)} split-button-toggle`}
        onOpenChange={setOpen}
      />
    </span>
  );
}
