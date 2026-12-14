import type { ReactNode } from "react";
import type { BlindBand } from "../api";
import { FormatLine, useFieldIds } from "./Field";

/**
 * The seat (FR-UI-40, rebuild plan WP-17): one answer to mark without the system's mark —
 * whose answer and which question, the answer on a paper-styled surface (with its page note
 * outside the quote, VI-218), and the question's levels as large selectable cards, each with
 * its description. Shared by the blind sample and the marked examples step (FR-UI-44), hence
 * one `data-component` for both. The seat holds no state of its own: the caller owns the
 * choice and what choosing does (a draft saved at once on the blind sample; a form saved per
 * paper on the examples step).
 *
 * Nothing the system decided about the answer reaches this component: the blind screen's
 * census (TC-UI-45) holds it to levels, answer text and page links only.
 */
export function SeatCard({
  heading,
  answer,
  pages,
  pageNote,
  name,
  bands,
  chosen,
  busy = false,
  onChoose,
  format,
}: {
  heading: string;
  answer: string | null;
  pages?: ReactNode;
  /** "Page 1 of 1", outside the quote (FR-UI-89). */
  pageNote?: string;
  /** The radio group's name — unique on the page. */
  name: string;
  bands: BlindBand[];
  chosen: string | null;
  busy?: boolean;
  onChoose: (band: string) => void;
  /** The format line under the levels: how to choose and when it is saved. */
  format: string;
}) {
  const ids = useFieldIds();
  return (
    <article className="blind-seat" data-component="blind-seat">
      <h2 className="blind-seat-head">{heading}</h2>
      <div className="blind-paper">
        <blockquote className="blind-answer">
          {answer !== null && answer.trim() !== ""
            ? answer
            : "No answer text could be read for this question; view the page to read it."}
        </blockquote>
        {pageNote !== undefined && <p className="blind-page-note">{pageNote}</p>}
      </div>
      {pages}
      <fieldset className="blind-levels" aria-describedby={ids.formatId} aria-busy={busy || undefined}>
        <legend className="blind-levels-legend">Which level fits best?</legend>
        {bands.map((band) => (
          <label key={band.name} className="blind-level blind-level-card">
            <input
              type="radio"
              name={name}
              value={band.name}
              checked={chosen === band.name}
              disabled={busy}
              onChange={() => onChoose(band.name)}
            />{" "}
            <span className="blind-level-text">
              <strong className="blind-level-name">{band.name}</strong>
              {band.descriptor ? <span className="blind-descriptor"> — {band.descriptor}</span> : null}
            </span>
          </label>
        ))}
      </fieldset>
      <FormatLine id={ids.formatId} spec={format} />
    </article>
  );
}
