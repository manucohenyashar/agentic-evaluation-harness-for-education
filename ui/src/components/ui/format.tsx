/**
 * FR-UI-70: one way to say money, dates and counts, everywhere in the console.
 *
 * - Money is dollars to the cent ("$0.35"), and "< $0.01" for a cost under a cent but above
 *   zero — never six decimals, never a currency code after the number (VI-017).
 * - A date is day, month, year, then the 24-hour time ("9 Dec 2026, 20:38"), in the
 *   browser's own language and time zone, the same order on every screen (VI-015). A record
 *   whose seconds matter (a job's start, a log line) adds them ("9 Dec 2026, 20:38:57").
 * - A count with a noun agrees with its number ("1 point", "2 points"), never "point(s)"
 *   (VI-016).
 *
 * The plain functions are for sentences built in code; the components wrap them for JSX.
 */

import type { ReactNode } from "react";

/** Dollars to the cent; "< $0.01" for a positive cost under a cent; "—" when unknown. */
export function formatMoney(amount: number | string | null | undefined): string {
  const value = typeof amount === "string" ? Number(amount) : amount;
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value > 0 && value < 0.005) return "< $0.01";
  const rounded = Math.round(Math.abs(value) * 100) / 100;
  const figure = rounded.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${value < 0 ? "-" : ""}$${figure}`;
}

/**
 * A server sentence's money in the console's one format: "0.020000 USD", "USD 0.02" and
 * "$0.0042" become "$0.02", "$0.02" and "< $0.01". The server prices in its own notation; the teacher reads dollars.
 */
export function plainMoney(text: string): string {
  return text
    .replace(/\bUSD\s*(\d+(?:\.\d+)?)/g, (_all, figure: string) => formatMoney(Number(figure)))
    .replace(/\$?(\d+(?:\.\d+)?)\s*USD\b/g, (_all, figure: string) => formatMoney(Number(figure)))
    .replace(/\$(\d+\.\d{3,})/g, (_all, figure: string) => formatMoney(Number(figure)));
}

/** Stored timestamps without an offset are UTC, as on the server. */
function instantOf(value: string): string {
  return /^\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?$/.test(value)
    ? `${value.replace(" ", "T")}Z`
    : value;
}

const dateParts = new Intl.DateTimeFormat(undefined, {
  year: "numeric",
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

/**
 * "9 Dec 2026, 20:38" (or with `:57` when `seconds`), from the browser's own month names
 * and time zone, in one fixed order. `dateOnly` drops the time ("9 Dec 2026"). An unreadable
 * value is returned as it came, so nothing is silently invented.
 */
export function formatDate(
  value: string | number | Date | null | undefined,
  options: { seconds?: boolean; dateOnly?: boolean } = {},
): string {
  if (value === null || value === undefined || value === "") return "—";
  const stamp =
    value instanceof Date
      ? value.getTime()
      : typeof value === "number"
        ? value
        : Date.parse(instantOf(value));
  if (Number.isNaN(stamp)) return String(value);
  const part: Record<string, string> = {};
  for (const { type, value: text } of dateParts.formatToParts(stamp)) part[type] = text;
  const day = `${Number(part.day)} ${part.month} ${part.year}`;
  if (options.dateOnly) return day;
  const time = `${part.hour}:${part.minute}${options.seconds ? `:${part.second}` : ""}`;
  return `${day}, ${time}`;
}

/** "1 point", "2 points"; `plural` names an irregular plural ("1 query", "2 queries"). */
export function plural(
  count: number | string | null | undefined,
  noun: string,
  pluralNoun?: string,
): string {
  const shown = count === null || count === undefined || count === "" ? "—" : String(count);
  return `${shown} ${Number(count) === 1 ? noun : (pluralNoun ?? `${noun}s`)}`;
}

/** A search term with its regular-expression characters quoted, so it matches literally. */
function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Text with the reader's own search words marked (`<mark>`), the rest plain. Terms shorter
 * than two characters are ignored so a one-letter query does not mark half the page.
 */
export function Highlighted({ text, terms }: { text: string; terms: string[] }) {
  const clean = terms.map((term) => term.trim()).filter((term) => term.length >= 2);
  if (clean.length === 0 || text === "") return <>{text}</>;
  const pattern = new RegExp(`(${clean.map(escapeRegExp).join("|")})`, "gi");
  const wanted = new Set(clean.map((term) => term.toLowerCase()));
  return (
    <>
      {text.split(pattern).map((part, index) =>
        wanted.has(part.toLowerCase())
          ? <mark key={index}>{part}</mark>
          : <span key={index}>{part}</span>,
      )}
    </>
  );
}

/**
 * A quotation from a paper. The reader's unresolved-word markup is shown as an "unclear word"
 * token — a dotted word with a tooltip — never as the raw `<unresolved>` tag (VI-131). `terms`
 * are marked as `Highlighted` marks them.
 */
export function QuoteText({ text, terms = [] }: { text: string; terms?: string[] }) {
  return (
    <>
      {text.split(/(<unresolved>[\s\S]*?<\/unresolved>)/g).map((piece, index) => {
        const marked = /^<unresolved>([\s\S]*?)<\/unresolved>$/.exec(piece);
        return marked === null ? (
          // A malformed or unmatched tag still never reaches the teacher raw.
          <Highlighted key={index} text={piece.replace(/<\/?unresolved>/g, "")} terms={terms} />
        ) : (
          <span
            key={index}
            className="unclear"
            title="Unclear word — the reader was not sure of this word"
          >
            <Highlighted text={marked[1] ?? ""} terms={terms} />
          </span>
        );
      })}
    </>
  );
}

/** A money figure as text, in the one format. */
export function MoneyText({ amount, className }: { amount: number | string | null | undefined; className?: string }) {
  return <span className={className ? `money ${className}` : "money"}>{formatMoney(amount)}</span>;
}

/**
 * A date as a `<time>` element: the one readable format as its text, the recorded instant
 * in `dateTime` and the raw value in `title`, so the exact record stays inspectable.
 */
export function DateText({
  value,
  seconds = false,
  dateOnly = false,
  className,
  missing = "—",
}: {
  value: string | null | undefined;
  seconds?: boolean;
  dateOnly?: boolean;
  className?: string;
  missing?: ReactNode;
}) {
  if (!value || Number.isNaN(Date.parse(instantOf(value)))) {
    return <span className={className}>{missing}</span>;
  }
  return (
    <time className={className} dateTime={instantOf(value)} title={value}>
      {formatDate(value, { seconds, dateOnly })}
    </time>
  );
}

/** A count and its noun, agreeing. */
export function Plural({ count, noun, plural: pluralNoun }: { count: number | string | null; noun: string; plural?: string }) {
  return <>{plural(count, noun, pluralNoun)}</>;
}
