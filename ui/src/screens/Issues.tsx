import { useState, type ReactNode } from "react";
import { CircleHelp, Info, TriangleAlert } from "lucide-react";
import type { IssuesDoc } from "../api";
import { Screen } from "../components/Screen";
import { EmptyState } from "../components/ui";
import { ReadScreen } from "../components/ReadScreen";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { issueSeverityLabel, issueTone } from "../wizard/vocabulary";
import "../styles/screens/issues.css";

/**
 * The issues page (FR-UI-18, FR-UI-88, design delta §3.3.10): one severity-striped row per
 * issue this run raised, each saying what happened, what it affects, and the next step —
 * the three sentences the server's issues read already worded (`RS-04`: the console writes
 * the next step, the SPA never invents one). The row's severity is icon + label + colour
 * (CT-UI-10) and a stripe down its leading edge, derived from the server's own source word.
 * The filter chips count the severities and narrow the list as a view state, not a query.
 * Where the next step is something the console can do, the row carries that link.
 */

type Issue = IssuesDoc["issues"][number];
type Filter = "all" | "warning" | "info";

const FILTERS: ReadonlyArray<{ key: Filter; label: string }> = [
  { key: "all", label: "All" },
  { key: "warning", label: "Warning" },
  { key: "info", label: "Information" },
];

/** Every source that is not an information note is one the teacher must act on, so the
 * two chips partition the list (All = both counts). */
function severityBucket(source: string): Exclude<Filter, "all"> {
  return issueTone(source) === "info" ? "info" : "warning";
}

function SeverityBadge({ source }: { source: string }) {
  const tone = issueTone(source);
  const Glyph = tone === "info" ? Info : tone === "warning" ? TriangleAlert : CircleHelp;
  return (
    <span className={`badge badge-${tone}`}>
      <Glyph size={14} aria-hidden="true" />
      <span>{issueSeverityLabel(source)}</span>
    </span>
  );
}

/** A next step that navigates. It is a link, not a button, because its effect is a route
 * (FR-UI-98); the `button` class keeps the console's control look. */
function NextStepLink({ route, children }: { route: string; children: ReactNode }) {
  const navigate = useNavigate();
  return (
    <a
      className="button issue-next-link"
      href={`#${route}`}
      onClick={(event) => {
        event.preventDefault();
        navigate(route);
      }}
    >
      {children}
    </a>
  );
}

function IssueCard({ issue }: { issue: Issue }) {
  const tone = issueTone(issue.source);
  return (
    <li className={`issue-card issue-card-${tone}`}>
      <div className="issue-head">
        <SeverityBadge source={issue.source} />
        <span className="issue-source">{issue.source}</span>
      </div>
      <p className="issue-what">{issue.what}</p>
      <p className="issue-affects">{issue.affects}</p>
      <p className="issue-next">
        <span className="wizard-line-label">Next step:</span> {issue.next_step}
      </p>
      {issue.source === "grading step" && (
        <NextStepLink route={issue.next_route === "results" ? "/results" : "/monitor"}>
          {issue.next_route === "results" ? "Review the results" : "Open Monitor"}
        </NextStepLink>
      )}
      {issue.source === "parked paper" && (
        <NextStepLink route="/parked">Open the parked page</NextStepLink>
      )}
      {issue.source === "grading point" && (
        <NextStepLink route="/results">Review the results</NextStepLink>
      )}
    </li>
  );
}

/**
 * The issues page over the run in focus. Without a selected run there is no read at all —
 * the screen says what to do instead of failing (the shell mounts a read only when its
 * subject exists, `useScreenRead`).
 */
export function Issues({ runId }: { runId: string | null }) {
  const [filter, setFilter] = useState<Filter>("all");
  const read = useScreenRead<IssuesDoc>(
    runId === null ? null : "/api/v1/issues",
    runId === null ? undefined : { run_id: runId },
  );

  if (runId === null) {
    return (
      <Screen title="Issues" subtitle="Problems that stopped or held back the marking.">
        <p>Choose a grading run from the switcher above — the issues page reads the run in focus.</p>
      </Screen>
    );
  }

  return (
    <ReadScreen title="Issues" subtitle="Problems that stopped or held back the marking." read={read}>
      {(data) => {
        const counts: Record<Filter, number> = {
          all: data.issues.length,
          warning: data.issues.filter((issue) => severityBucket(issue.source) === "warning").length,
          info: data.issues.filter((issue) => severityBucket(issue.source) === "info").length,
        };
        const shown = filter === "all"
          ? data.issues
          : data.issues.filter((issue) => severityBucket(issue.source) === filter);
        return (
          <>
            {data.issues.length > 0 && (
              <div className="issue-filters" role="group" aria-label="Filter the issues">
                {FILTERS.map(({ key, label }) => (
                  <button
                    key={key}
                    type="button"
                    className={`button issue-filter${filter === key ? " issue-filter-on" : ""}`}
                    aria-pressed={filter === key}
                    onClick={() => setFilter(key)}
                  >
                    {label} <span className="issue-filter-count">{counts[key]}</span>
                  </button>
                ))}
              </div>
            )}
            {data.issues.length === 0 ? (
              <EmptyState
                title="Nothing went wrong in this run."
                text="Every grading step finished, and no paper is waiting."
                action={<NextStepLink route="/results">Review the results</NextStepLink>}
              />
            ) : shown.length === 0 ? (
              <p>No issue matches that filter.</p>
            ) : (
              <ul className="issues-list">
                {shown.map((issue) => (
                  <IssueCard key={issue.issue_id} issue={issue} />
                ))}
              </ul>
            )}
          </>
        );
      }}
    </ReadScreen>
  );
}
