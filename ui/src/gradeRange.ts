import type { BoundaryFields } from "./api";

/**
 * Ranges (FR-UI-50, R58): a student whose unreviewed lines could move their grade reads
 * "<low>–<high> of <max> (<pct low>–<pct high>%) (<grade>) until <k> answers are checked"
 * instead of a point; with no boundary table the range reads in points (the delta's OQ-8
 * wording). The range and the letters are the served stored values (FR-CONSOLE-94) — the
 * screen formats, it never recomputes.
 */

/** A score as the teacher reads it: whole numbers bare, otherwise one decimal. */
export function scoreText(value: number): string {
  return Number.isInteger(value) ? String(value) : String(Math.round(value * 10) / 10);
}

/** A share of the test's maximum, out of 100: the teacher's percentage. */
export function percentText(points: number, max: number): string {
  if (!max) return "—";
  const value = Math.round((points / max) * 1000) / 10;
  return `${scoreText(value)}%`;
}

/** The line state of an answer the teacher has not checked yet. */
export const UNCHECKED_STATE = "provisional_unreviewed";

/** How many of a student's lines are still waiting for the teacher's check. */
export function uncheckedCount(lines: { state: string; hidden_until_blind?: boolean }[]): number {
  return lines.filter((line) => line.state === UNCHECKED_STATE && line.hidden_until_blind !== true)
    .length;
}

/** The range sentence, or null when the student's grade cannot move (then the grade shows). */
export function rangeText(fields: BoundaryFields, unchecked: number, max?: number | null): string | null {
  const low = fields.score_low;
  const high = fields.score_high;
  if (!fields.boundary_at_risk || low === null || low === undefined
      || high === null || high === undefined) {
    return null;
  }
  const until = unchecked > 0
    ? `until ${unchecked} ${unchecked === 1 ? "answer is" : "answers are"} checked`
    : "until the answers are checked";
  let span = `${scoreText(low)}–${scoreText(high)}`;
  if (max !== null && max !== undefined && max > 0) {
    span += ` of ${scoreText(max)} (${percentText(low, max)}–${percentText(high, max)})`;
  }
  // The letters are the grade label at each end. When both ends carry the same label, one
  // letter is the whole story — "(pass–pass)" asked the teacher to decode a non-difference.
  const letter = fields.grade_low && fields.grade_high
    ? (fields.grade_low === fields.grade_high ? fields.grade_low : `${fields.grade_low}–${fields.grade_high}`)
    : null;
  if (letter) {
    return `${span} (${letter}) ${until}`;
  }
  return `${span} points ${until}`;
}

/**
 * FR-UI-91 / VI-123: the range as the results table shows it — only on a grade that is not
 * final, as "Provisional (range 4–7)". A final grade never shows a range.
 */
export function provisionalRangeText(fields: BoundaryFields, state: string): string | null {
  const low = fields.score_low;
  const high = fields.score_high;
  if (state === "final" || !fields.boundary_at_risk || low === null || low === undefined
      || high === null || high === undefined) {
    return null;
  }
  return `Provisional (range ${scoreText(low)}–${scoreText(high)})`;
}
