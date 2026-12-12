/**
 * Data display (B.4): DataTable, ProgressBar, ProgressRing, SegmentedProgress, StatusPill,
 * Timeline, VoteDots, RubricMatrix. Right chart for the data (Tufte): tables for records,
 * bars for progress, a matrix for a rubric, a rail for a log.
 */

import { Fragment, useState, type ReactNode } from "react";
import { CircleCheck, CircleX, Clock, LoaderCircle, TriangleAlert, type LucideIcon } from "lucide-react";

// --- DataTable --------------------------------------------------------------------------

export interface Column<Row> {
  key: string;
  header: string;
  cell: (row: Row) => ReactNode;
  /** Sort value; a column without one is not sortable. */
  sortValue?: (row: Row) => string | number;
  numeric?: boolean;
  /** The FR-UI-101 hook the cell carries. */
  field?: string;
}

/**
 * A sortable table: sticky header, hover rows, right-aligned tabular numbers, `aria-sort`
 * on the sorted header, an optional trailing actions column (VI-205), and empty/loading
 * states. Under `md` it collapses to stacked rows (each cell labelled by its header).
 */
export function DataTable<Row>({
  columns,
  rows,
  rowKey,
  caption,
  captionClass,
  actions,
  empty,
  loading = false,
  rowClass,
  tableClass,
  rowDetail,
  rowHeader,
}: {
  columns: Column<Row>[];
  rows: Row[];
  rowKey: (row: Row) => string;
  caption?: string;
  captionClass?: string;
  actions?: (row: Row) => ReactNode;
  empty?: ReactNode;
  loading?: boolean;
  rowClass?: string;
  /** Extra classes on the `<table>` — the semantic class a screen's tests read. */
  tableClass?: string;
  /** A full-width row rendered under its data row, for the row's on-demand details. */
  rowDetail?: (row: Row) => ReactNode | null;
  /** The key of the column rendered as the row's `<th scope="row">` — the row's name. */
  rowHeader?: string;
}) {
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const column = sort === null ? undefined : columns.find((col) => col.key === sort.key);
  const sorted =
    column?.sortValue === undefined || sort === null
      ? rows
      : [...rows].sort((a, b) => {
          const x = column.sortValue!(a);
          const y = column.sortValue!(b);
          return (x < y ? -1 : x > y ? 1 : 0) * sort.dir;
        });
  const span = columns.length + (actions ? 1 : 0);
  return (
    <div className="data-table-wrap">
      <table className={`data-table${tableClass ? ` ${tableClass}` : ""}`}>
        {caption !== undefined && <caption className={captionClass}>{caption}</caption>}
        <thead>
          <tr>
            {columns.map((col) => {
              const active = sort?.key === col.key;
              return (
                <th
                  key={col.key}
                  scope="col"
                  className={col.numeric ? "numeric" : undefined}
                  aria-sort={active ? (sort!.dir === 1 ? "ascending" : "descending") : undefined}
                >
                  {col.sortValue !== undefined ? (
                    <button
                      type="button"
                      className="sort-button"
                      onClick={() => setSort({ key: col.key, dir: active && sort!.dir === 1 ? -1 : 1 })}
                    >
                      {col.header}
                    </button>
                  ) : (
                    col.header
                  )}
                </th>
              );
            })}
            {actions !== undefined && (
              <th scope="col" className="actions-col">
                <span className="visually-hidden">Actions</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {loading ? (
            <tr>
              <td colSpan={span}>
                <span className="skeleton-line" aria-label="Reading." />
              </td>
            </tr>
          ) : sorted.length === 0 ? (
            <tr>
              <td colSpan={span} className="data-table-empty">
                {empty ?? "Nothing here yet."}
              </td>
            </tr>
          ) : (
            sorted.map((row) => {
              const detail = rowDetail?.(row) ?? null;
              return (
                <Fragment key={rowKey(row)}>
                  <tr className={rowClass}>
                    {columns.map((col) => {
                      const body = col.cell(row);
                      const className = col.numeric ? "numeric" : undefined;
                      return col.key === rowHeader ? (
                        <th
                          key={col.key}
                          scope="row"
                          className={className}
                          data-label={col.header}
                          data-field={col.field}
                        >
                          {body}
                        </th>
                      ) : (
                        <td
                          key={col.key}
                          className={className}
                          data-label={col.header}
                          data-field={col.field}
                        >
                          {body}
                        </td>
                      );
                    })}
                    {actions !== undefined && <td className="actions-col">{actions(row)}</td>}
                  </tr>
                  {detail !== null && (
                    <tr className="data-table-detail-row">
                      <td colSpan={span}>{detail}</td>
                    </tr>
                  )}
                </Fragment>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}

// --- Progress ---------------------------------------------------------------------------

/** A determinate bar with its text label ("14 of 58 grading steps"). Never per student (R63). */
export function ProgressBar({
  done,
  total,
  label,
  unit = "done",
  zeroIsKnown = false,
}: {
  done: number | null;
  total: number | null;
  label: string;
  unit?: string;
  /** A 0-of-0 count is a real reading for this caller ("0 of 0 grading steps"), not
   * "nothing yet" — show the count instead of the label. */
  zeroIsKnown?: boolean;
}) {
  const known = done !== null && total !== null && (total > 0 || zeroIsKnown);
  const width = known && total! > 0 ? Math.min(100, Math.round((done! / total!) * 100)) : 0;
  return (
    <div className="progress-bar">
      <div
        className="progress-track"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={known ? total! : undefined}
        aria-valuenow={known ? done! : undefined}
      >
        <span className="progress-fill" style={{ width: `${width}%` }} data-width={width} />
      </div>
      <span className="progress-text">{known ? `${done} of ${total} ${unit}` : label}</span>
    </div>
  );
}

/** A small ring for one share ("12 of 30 marked examples"). */
export function ProgressRing({ done, total, label }: { done: number; total: number; label: string }) {
  const share = total > 0 ? Math.min(1, done / total) : 0;
  const circumference = 2 * Math.PI * 16;
  return (
    <span className="progress-ring" role="img" aria-label={`${label}: ${done} of ${total}`}>
      <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">
        <circle cx="20" cy="20" r="16" className="ring-track" fill="none" strokeWidth="4" />
        <circle
          cx="20"
          cy="20"
          r="16"
          className="ring-fill"
          fill="none"
          strokeWidth="4"
          strokeDasharray={`${circumference * share} ${circumference}`}
          transform="rotate(-90 20 20)"
        />
      </svg>
      <span className="ring-text">
        {done}/{total}
      </span>
    </span>
  );
}

export interface Segment {
  label: string;
  state: "done" | "current" | "pending" | "blocked";
  detail?: string;
}

/** One segment per stage ("Read files → Find questions → Draft rubric → Check"). */
export function SegmentedProgress({ segments, label }: { segments: Segment[]; label: string }) {
  return (
    <ol className="segmented-progress" aria-label={label}>
      {segments.map((segment) => (
        <li key={segment.label} className={`segment segment-${segment.state}`} aria-current={segment.state === "current" ? "step" : undefined}>
          <span className="segment-bar" aria-hidden="true" />
          <span className="segment-label">{segment.label}</span>
          {segment.detail !== undefined && <span className="segment-detail">{segment.detail}</span>}
        </li>
      ))}
    </ol>
  );
}

// --- StatusPill -------------------------------------------------------------------------

export type Tone = "success" | "info" | "warning" | "danger" | "neutral";

const TONE_GLYPH: Record<Tone, LucideIcon> = {
  success: CircleCheck,
  info: LoaderCircle,
  warning: TriangleAlert,
  danger: CircleX,
  neutral: Clock,
};

/**
 * Icon + label + colour, never colour alone (CT-UI-10). Keeps `span.badge` with an
 * `svg[aria-hidden]` and an inner `span` (TC-UI-20).
 */
export function StatusPill({ tone, label, size = "md" }: { tone: Tone; label: string; size?: "sm" | "md" }) {
  const Glyph = TONE_GLYPH[tone];
  return (
    <span className={`badge pill pill-${tone} pill-${size}`}>
      <Glyph size={size === "sm" ? 12 : 14} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

// --- Timeline ---------------------------------------------------------------------------

export interface TimelineEvent {
  key: string;
  when: ReactNode;
  text: ReactNode;
  tone?: Tone;
}

/** A vertical rail: an icon per event, the time, the message. */
export function Timeline({ events, label }: { events: TimelineEvent[]; label: string }) {
  return (
    <ol className="timeline" aria-label={label}>
      {events.map((event) => {
        const Glyph = TONE_GLYPH[event.tone ?? "neutral"];
        return (
          <li key={event.key} className={`timeline-event tone-${event.tone ?? "neutral"}`}>
            <span className="timeline-dot" aria-hidden="true">
              <Glyph size={14} />
            </span>
            <span className="timeline-when">{event.when}</span>
            <span className="timeline-text">{event.text}</span>
          </li>
        );
      })}
    </ol>
  );
}

// --- VoteDots ---------------------------------------------------------------------------

/**
 * Per level, one dot per grader that chose it; the majority's level highlighted. Each dot
 * carries `data-grader` and `data-grader-level` (FR-UI-101) unless the caller places those
 * hooks on its own grader rows (the review queue pairs each level with its confidence there).
 */
export function VoteDots({
  levels,
  votes,
  hooks = true,
}: {
  /** The rubric's levels, low → high. */
  levels: string[];
  /** One entry per grader: which level it chose. */
  votes: Array<{ grader: string; level: string }>;
  /** Whether each dot carries the FR-UI-101 grader hooks. */
  hooks?: boolean;
}) {
  const counts = levels.map((level) => votes.filter((vote) => vote.level === level).length);
  const top = Math.max(0, ...counts);
  return (
    <span className="vote-dots" role="img" aria-label={levels.map((level, i) => `${level}: ${counts[i]}`).join(", ")}>
      {levels.map((level, i) => (
        <span key={level} className={`vote-level${counts[i] === top && top > 0 ? " vote-majority" : ""}`}>
          <span className="vote-level-name">{level}</span>
          {votes
            .filter((vote) => vote.level === level)
            .map((vote) => (
              <span key={vote.grader} className="vote-dot"
                data-grader={hooks ? vote.grader : undefined}
                data-grader-level={hooks ? vote.level : undefined} />
            ))}
        </span>
      ))}
    </span>
  );
}

// --- RubricMatrix -----------------------------------------------------------------------

export interface RubricLevel {
  name: string;
  points: number | string | null;
  descriptor?: string;
}

export interface RubricRow {
  id: string;
  /** The teacher's name for the criterion — never an internal id (CLR-ID). */
  name: string;
  levels: RubricLevel[];
}

/**
 * Rows = criteria, columns = levels low → high, cells = descriptor + points. In selectable
 * mode each row is a radio group of large cells (R65: a band is chosen, never a number
 * typed); this is the only level-choice pattern in the console (VI-217).
 */
export function RubricMatrix({
  rows,
  selected,
  onSelect,
  name = "rubric",
}: {
  rows: RubricRow[];
  selected?: Record<string, string | null>;
  onSelect?: (rowId: string, level: string) => void;
  name?: string;
}) {
  return (
    <div className="rubric-matrix">
      {rows.map((row) => (
        <fieldset key={row.id} className="rubric-row" role={onSelect ? "radiogroup" : undefined} aria-label={row.name}>
          <span className="rubric-criterion">{row.name}</span>
          <span className="rubric-levels">
            {row.levels.map((level) => {
              const chosen = selected?.[row.id] === level.name;
              const body = (
                <>
                  <span className="rubric-level-name">{level.name}</span>
                  {level.points !== null && <span className="rubric-points">{level.points}</span>}
                  {level.descriptor !== undefined && level.descriptor !== "" && (
                    <span className="rubric-descriptor">{level.descriptor}</span>
                  )}
                </>
              );
              return onSelect ? (
                <label key={level.name} className={`rubric-cell selectable${chosen ? " chosen" : ""}`}>
                  <input
                    type="radio"
                    name={`${name}-${row.id}`}
                    value={level.name}
                    checked={chosen}
                    onChange={() => onSelect(row.id, level.name)}
                  />
                  {body}
                </label>
              ) : (
                <span key={level.name} className="rubric-cell">
                  {body}
                </span>
              );
            })}
          </span>
        </fieldset>
      ))}
    </div>
  );
}
