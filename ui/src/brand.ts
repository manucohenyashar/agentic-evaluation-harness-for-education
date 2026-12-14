/**
 * FR-UI-65: the product name lives here and nowhere else. The top bar, the document title (via
 * `vite.config.ts`, which substitutes `%BRAND_TITLE%` in `index.html`, and `main.tsx`, which
 * sets `document.title`) and every other visible use read these constants, so renaming the
 * product is this one edit plus `ui/src/brand/mark.svg` if the mark changes.
 *
 * "Daymark" was chosen on 2026-12-10 and still needs a trademark and domain check before
 * public use.
 */
export const BRAND_NAME = "Daymark";

/** `<title>` text: "Daymark — grading console". */
export const BRAND_TITLE = `${BRAND_NAME} — grading console`;

/** The one-line promise, for empty states and About. */
export const BRAND_TAGLINE = "Feedback for every student, by morning.";
