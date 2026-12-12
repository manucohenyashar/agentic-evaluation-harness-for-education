import type { ReactNode } from "react";
import { Screen } from "./Screen";
import { Banner, Skeleton } from "../state/StateDisplay";
import { classifyReadFailure } from "../state/model";
import type { ScreenRead } from "../useScreenRead";

/**
 * The degradation wording (FR-UI-07): what a screen whose read failed tells the teacher.
 * The named refusal the API answered comes first — "the console service is running" names
 * the first thing to check, and no screen over a healthy API renders this (TC-UI-03).
 */
const RECOVERY_TEXT = "check that the console service is running";

/**
 * One destination screen over one read: the level-1 heading, then either the named failure
 * as a banner (FR-UI-14's screen tier: what failed, why, and the retry as its one click —
 * CT-UI-04's named, recoverable shape) or the screen's own content over the answered
 * document. A read still in flight is a skeleton placeholder, never a spinner in
 * mid-content (§3.3.8).
 */
export function ReadScreen<T>({
  title,
  subtitle,
  read,
  children,
}: {
  title: string;
  /** One line under the heading: what this screen is for (rebuild plan WP-20). */
  subtitle?: ReactNode;
  read: ScreenRead<T>;
  children: (data: T) => ReactNode;
}) {
  // The heading is the screen's loaded signal (`CT-UI-04`): a caller that waits for the
  // `main` h1 must never see the previous screen's heading or a half-mounted one. While the
  // read is in flight only the skeleton shows; the heading appears with the answer (or with
  // the named failure, which is itself the screen's settled state).
  if (read.error === null && read.data === null) {
    return <Skeleton />;
  }
  return (
    <Screen title={title} subtitle={subtitle}>
      {read.error !== null ? (
        <>
          <Banner
            message={{
              ...classifyReadFailure(read.error),
              why: `${read.error}. ${RECOVERY_TEXT}.`,
            }}
            onAction={read.retry}
          />
          <button type="button" className="button" onClick={read.retry}>
            Retry
          </button>
        </>
      ) : read.data === null ? (
        <Skeleton />
      ) : (
        children(read.data)
      )}
    </Screen>
  );
}
