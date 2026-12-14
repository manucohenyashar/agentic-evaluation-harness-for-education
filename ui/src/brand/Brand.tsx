import markSvg from "./mark.svg?raw";
import noClass from "./empty/no-class.svg?raw";
import noTest from "./empty/no-test.svg?raw";
import noPapers from "./empty/no-papers.svg?raw";
import nothingParked from "./empty/nothing-parked.svg?raw";
import reviewEmpty from "./empty/review-empty.svg?raw";
import allDone from "./empty/all-done.svg?raw";
import { BRAND_NAME } from "../brand";

/**
 * FR-UI-65. The mark is one SVG (`mark.svg`), inlined so the token CSS variables colour it:
 * the ring is `secondary` (the overnight run), the check is `brand` (the teacher's verdict) and
 * the node is `highlight` (morning). Each falls back to `currentColor`. The files are trusted
 * build-time assets from this repository, never user content.
 */
export function BrandMark() {
  return <span className="brand-mark" aria-hidden="true" dangerouslySetInnerHTML={{ __html: markSvg }} />;
}

/** Mark + wordmark, as the top bar shows it. The name comes only from `brand.ts`. */
export function Wordmark() {
  return (
    <span className="brand-lockup">
      <BrandMark />
      <span className="brand-wordmark">{BRAND_NAME}</span>
    </span>
  );
}

/** The six empty-state illustrations (FR-UI-65): inline SVG, ≤ 4 KB, token-coloured only. */
export const EMPTY_ILLUSTRATIONS = {
  "no-class": noClass,
  "no-test": noTest,
  "no-papers": noPapers,
  "nothing-parked": nothingParked,
  "review-empty": reviewEmpty,
  "all-done": allDone,
} as const;

export type EmptyIllustrationKind = keyof typeof EMPTY_ILLUSTRATIONS;

/** Decorative: the empty state's own title and sentence carry the meaning. */
export function EmptyIllustration({ kind }: { kind: EmptyIllustrationKind }) {
  return (
    <span
      className="empty-illustration"
      data-illustration={kind}
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: EMPTY_ILLUSTRATIONS[kind] }}
    />
  );
}
