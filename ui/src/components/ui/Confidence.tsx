/**
 * Confidence on every grade (FR-UI-93/94, rebuild plan B.4/B.7b): `ConfidenceMeter` shows a
 * bar, an integer percentage and the band's word; `ConfidenceText` is its text-only form for
 * dense spots. The band always comes from the cell's served `confidence_band` — this module
 * holds no threshold, so the meter and the routing can never disagree (ADR-69, CT-UI-21).
 *
 * A null confidence renders "—" with "Not recorded"; it is never shown as 0%. The colours
 * live only in `styles/confidence.css` and only inside `.conf` / `.conf-t`, so a level chip or
 * score bar cannot borrow a confidence hue (FR-UI-95, CT-UI-20).
 */

import "../../styles/confidence.css";
import type { ConfidenceBasis } from "../../api";

export type ConfidenceBand = "high" | "medium" | "low" | null | undefined;

const BAND_WORD: Record<"high" | "medium" | "low", string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
};

/** A confidence as the teacher reads it: a whole percentage, or null when none was recorded. */
export function confidencePercent(value: number | null | undefined): string | null {
  return value === null || value === undefined ? null : `${Math.round(value * 100)}%`;
}

/** The band's word (High / Medium / Low), or "" when the read held no band. */
export function confidenceWord(band: ConfidenceBand): string {
  return band === null || band === undefined ? "" : BAND_WORD[band];
}

/**
 * "Based on: …" (FR-UI-94), built from FR-CONSOLE-107's served signals in the order the
 * design words them. The screen formats these fields; it never recomputes a confidence and
 * never holds a band threshold.
 */
export function confidenceBasisSentence(basis: ConfidenceBasis): string {
  const parts: string[] = [];
  if (basis.graders_total > 0) {
    parts.push(`graders agreed ${basis.graders_agreed} of ${basis.graders_total}`);
  }
  const low = basis.grader_confidence_min;
  const high = basis.grader_confidence_max;
  if (low != null && high != null) {
    const lowPct = Math.round(low * 100);
    const highPct = Math.round(high * 100);
    parts.push(lowPct === highPct
      ? `their own confidence ${highPct}%`
      : `their own confidence ${lowPct}–${highPct}%`);
  }
  parts.push(basis.evidence_quoted ? "evidence quoted" : "no evidence quoted");
  if (basis.reading_confidence != null) {
    parts.push(`handwriting read ${Math.round(basis.reading_confidence * 100)}%`);
  }
  for (const cap of basis.caps_fired ?? []) parts.push(cap);
  return parts.join(" · ");
}

/** The "--" a null confidence renders, with the sentence that explains it. The component's
 * class is kept so a census can still see a ConfidenceMeter/ConfidenceText here. */
function NotRecorded({ component, field }: { component: "conf" | "conf-t"; field?: string }) {
  return (
    <span className={`${component} conf-none`} data-field={field}
      title="Not recorded" aria-label="Not recorded">
      —
    </span>
  );
}

/** A grader's or a final confidence as text plus its band word (`ConfidenceText`, FR-UI-93).
 * With no band served (a grader's own self-confidence carries none) it stays neutral. */
export function ConfidenceText({ value, band, className, field }: {
  value: number | null | undefined;
  band?: ConfidenceBand;
  className?: string;
  /** The FR-UI-101 hook this value answers for, when the caller has one. */
  field?: string;
}) {
  const text = confidencePercent(value);
  if (text === null) return <NotRecorded component="conf-t" field={field} />;
  const word = confidenceWord(band);
  return (
    <span className={`conf-t${band === null || band === undefined ? "" : ` conf-t-${band}`}${className === undefined ? "" : ` ${className}`}`}
      data-field={field} data-band={band ?? ""}>
      {text}
      {word !== "" && <span className="conf-t-word"> · {word}</span>}
    </span>
  );
}

/**
 * A confidence band as one small square (`ConfidenceSwatch`, FR-UI-94/95): the aggregate form
 * the legends and the overview map use. Its colour comes only from the `conf*` tokens, and its
 * band word is its accessible name, so a confidence is never colour alone (CT-UI-10). A null
 * band is the neutral track, named "Not recorded".
 */
export function ConfidenceSwatch({ band, label, className }: {
  band: ConfidenceBand;
  /** The accessible name: what the square is a share of ("Low confidence at Q3"). */
  label: string;
  className?: string;
}) {
  return (
    <span
      className={`conf-swatch conf-swatch-${band ?? "none"}${className === undefined ? "" : ` ${className}`}`}
      role="img"
      aria-label={label}
      title={label}
    />
  );
}

/**
 * A final confidence: the bar, the integer percentage and the band's word, in one element
 * (`role=meter` names the value for a screen reader). Callers place it inside the element that
 * carries `data-final-level` so the FR-UI-101 census can pair the two.
 */
export function ConfidenceMeter({ value, band, label = "Confidence", className, field }: {
  value: number | null | undefined;
  band: ConfidenceBand;
  /** The accessible name's subject: "Final confidence", "Question confidence", … */
  label?: string;
  className?: string;
  /** The FR-UI-101 hook this value answers for, when the caller has one. */
  field?: string;
}) {
  const text = confidencePercent(value);
  if (text === null) return <NotRecorded component="conf" field={field} />;
  const word = confidenceWord(band);
  const tone = band === null || band === undefined ? "" : ` conf-${band}`;
  return (
    <span className={`conf${tone}${className === undefined ? "" : ` ${className}`}`}
      data-field={field} data-band={band ?? ""}>
      <span
        className="conf-track"
        role="meter"
        aria-label={`${label} ${text}${word === "" ? "" : `, ${word}`}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round((value ?? 0) * 100)}
      >
        <span className={`conf-fill conf-fill-${band ?? "none"}`} style={{ width: text }} />
      </span>
      <span className="conf-figure">
        {text}
        {word !== "" && <span className="conf-word"> · {word}</span>}
      </span>
    </span>
  );
}
