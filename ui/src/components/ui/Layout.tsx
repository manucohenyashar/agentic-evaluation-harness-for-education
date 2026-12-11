/**
 * Page structure and small display pieces (B.4): PageHeader, Card, Section, KeyValueList,
 * StatTile, EmptyState, Avatar, Disclosure, Tooltip/InfoTip. Token-only, one box level
 * (VI-009): a Card's rows are hairline-divided, never boxes in boxes.
 */

import { useId, useState, type ReactNode } from "react";
import { Info } from "lucide-react";

/** h1, a one-line subtitle, up to two header actions on the right, optional breadcrumbs. */
export function PageHeader({
  title,
  subtitle,
  actions,
  breadcrumbs,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  breadcrumbs?: ReactNode;
}) {
  return (
    <header className="page-header">
      {breadcrumbs !== undefined && <nav aria-label="Breadcrumb" className="breadcrumbs">{breadcrumbs}</nav>}
      <div className="page-header-row">
        <div>
          <h1 tabIndex={-1}>{title}</h1>
          {subtitle !== undefined && <p className="page-subtitle">{subtitle}</p>}
        </div>
        {actions !== undefined && <div className="page-header-actions">{actions}</div>}
      </div>
    </header>
  );
}

/** A surface card: optional header and footer, 20–24 px padding, the `sm` elevation. */
export function Card({
  title,
  actions,
  footer,
  className,
  children,
  ...rest
}: {
  title?: ReactNode;
  actions?: ReactNode;
  footer?: ReactNode;
  className?: string;
  children?: ReactNode;
} & Record<`data-${string}`, string | undefined>) {
  return (
    <section className={`kit-card${className ? ` ${className}` : ""}`} {...rest}>
      {(title !== undefined || actions !== undefined) && (
        <div className="card-head">
          {title !== undefined && <h2 className="card-title">{title}</h2>}
          {actions !== undefined && <div className="card-actions">{actions}</div>}
        </div>
      )}
      <div className="card-body">{children}</div>
      {footer !== undefined && <div className="card-foot">{footer}</div>}
    </section>
  );
}

/** An unboxed group with a heading. */
export function Section({ title, children, className }: { title: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <section className={`section${className ? ` ${className}` : ""}`}>
      <h2 className="section-title">{title}</h2>
      {children}
    </section>
  );
}

/** A two-column definition list for settings and summaries (VI-214: values on one column). */
export function KeyValueList({ rows }: { rows: Array<{ key: string; value: ReactNode; field?: string }> }) {
  return (
    <dl className="key-values">
      {rows.map((row) => (
        <div key={row.key} className="key-value">
          <dt>{row.key}</dt>
          <dd data-field={row.field}>{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Label, a large value in the display face, and a sub-line. */
export function StatTile({
  label,
  value,
  sub,
  field,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  field?: string;
}) {
  return (
    <div className="stat-tile">
      <span className="stat-label">{label}</span>
      <span className="stat-value" data-field={field}>
        {value}
      </span>
      {sub !== undefined && <span className="stat-sub">{sub}</span>}
    </div>
  );
}

/** An empty state: a small illustration, a title, one sentence, and one action. */
export function EmptyState({
  title,
  text,
  action,
  illustration,
}: {
  title: string;
  text?: ReactNode;
  action?: ReactNode;
  illustration?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <div className="empty-art" aria-hidden="true">
        {illustration ?? <EmptyArt />}
      </div>
      <h3 className="empty-title">{title}</h3>
      {text !== undefined && <p className="empty-text">{text}</p>}
      {action !== undefined && <div className="empty-action">{action}</div>}
    </div>
  );
}

/** The default empty-state line art: an open page, in the ink and brand tokens. */
function EmptyArt() {
  return (
    <svg width="64" height="48" viewBox="0 0 64 48" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M8 6h20l4 4h24v32H8z" strokeLinejoin="round" />
      <path d="M16 22h32M16 30h20" className="empty-art-accent" strokeLinecap="round" />
    </svg>
  );
}

/** Deterministic initials avatar: the teacher-facing name, never an id. */
export function Avatar({ name, size = "md" }: { name: string; size?: "sm" | "md" | "lg" }) {
  const words = name.trim().split(/\s+/).filter((word) => word !== "");
  const first = words[0] ?? "?";
  const last = words[words.length - 1] ?? "";
  const initials = (words.length > 1 ? first.charAt(0) + last.charAt(0) : first.slice(0, 2)).toUpperCase();
  let hash = 0;
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  return (
    <span className={`avatar avatar-${size} avatar-tone-${hash % 4}`} aria-hidden="true">
      {initials}
    </span>
  );
}

/** "Details", "How each line was scored", the raw extracted text: shown on demand. */
export function Disclosure({
  summary,
  children,
  defaultOpen = false,
  className,
}: {
  summary: ReactNode;
  children?: ReactNode;
  defaultOpen?: boolean;
  className?: string;
}) {
  return (
    <details className={`disclosure${className ? ` ${className}` : ""}`} open={defaultOpen || undefined}>
      <summary>{summary}</summary>
      <div className="disclosure-body">{children}</div>
    </details>
  );
}

/** A hover/focus tooltip on any control. */
export function Tooltip({ text, children }: { text: string; children: ReactNode }) {
  const id = useId();
  return (
    <span className="tooltip-anchor" aria-describedby={id}>
      {children}
      <span id={id} role="tooltip" className="tooltip">
        {text}
      </span>
    </span>
  );
}

/** "(i)": a button that opens a short explanation, instead of a paragraph above the work. */
export function InfoTip({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className="info-tip">
      <button
        type="button"
        className="icon-button info-tip-button"
        aria-label={label}
        title={label}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        onKeyDown={(event) => {
          if (event.key === "Escape" && open) {
            event.preventDefault();
            setOpen(false);
          }
        }}
      >
        <Info size={16} aria-hidden="true" />
      </button>
      {open && (
        <span id={id} role="note" className="info-tip-body">
          {children}
        </span>
      )}
    </span>
  );
}
