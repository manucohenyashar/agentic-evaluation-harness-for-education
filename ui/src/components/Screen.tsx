import type { ReactNode } from "react";
import { OutcomeBanner } from "./Outcome";

/**
 * One routed screen's content: the level-1 heading that names it and what the screen shows.
 * The `main` landmark itself belongs to the shell (`App.tsx`), so the hub's cards stay in
 * place beside every screen and every destination keeps its one-click reach (FR-UI-02).
 */
export function Screen({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <>
      {/* `tabIndex={-1}`: the heading is the stable focus target the toast stack returns to
       * when its last toast is dismissed and no toast control remains (FR-UI-57, §4.8.8). */}
      <h1 tabIndex={-1}>{title}</h1>
      <OutcomeBanner />
      {children}
    </>
  );
}
