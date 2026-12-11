import { useEffect, useMemo, useRef, useState } from "react";
import {
  fetchRead,
  type ActionResult,
  type ContextDoc,
  type Papers as PapersDoc,
  type RunStartState as RunStartDoc,
} from "../api";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { ReadScreen } from "../components/ReadScreen";
import { BusyButton, useSingleFlight } from "../components/Outcome";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { newestRunFirst, type Selection } from "../wizard/derivation";
import { formatIdFor, FormatLine } from "../components/Field";
import { entityStateLabel, versionName } from "../wizard/vocabulary";
import { formatMoney, plural } from "../components/ui/format";

/**
 * The run-start screen (FR-UI-03d): what would start — the class, the test version and the
 * run's state — beside the start control. Starting is the console's "start run" control
 * behind its confirmation (FR-UI-05), and the confirmation's content is the priced preview
 * read (FR-CONSOLE-43). Two starts are offered:
 *
 * - a **new grading run** for the selected class against a published test version — the
 *   preview and the start both name the class and the version, under the console's own
 *   profile; this is what a fresh data folder needs, where no run exists yet;
 * - a **waiting run** (still pending) restarts under its own frozen configuration
 *   (FR-CONF-15): the run's id, no profile of its own.
 */
/** The preview's estimate in the teacher's words: the orchestrator's own figure, rounded to
 * the cent, or a plain statement that none could be made (never an invented zero). */
function estimateSentence(estimate: string | null): string {
  const value = estimate === null ? NaN : Number(estimate);
  return Number.isNaN(value)
    ? "No cost estimate is available for these settings."
    : `Estimated cost: about ${formatMoney(value)}.`;
}

/** The settings profile the preview priced the run under, read from the preview's own banner
 * (a restart's frozen profile, or the console's for a new run) — named, never the raw banner. */
function profileSentence(banner: string): string {
  const profile = /HARNESS_PROFILE:\s*(\S+)/.exec(banner)?.[1];
  return profile === undefined ? "" : `Settings profile: ${profile}. `;
}

/** The start's success sentence: the screen's own opening (the server's names the run and a
 * command), then the server's teacher sentences after it — the coming blind sample
 * (FR-CONSOLE-82) and, on a test whose clarified rubric is being checked, that this class is
 * graded with the original rubric (FR-CONSOLE-90). */
const STARTED = "The grading run has started. It keeps going if you close the browser.";
const SERVER_OPENING_END = "resumes it after a restart.";

function startedSentence(result: ActionResult): string {
  const detail = result.detail ?? "";
  const at = detail.indexOf(SERVER_OPENING_END);
  const rest = at === -1 ? "" : detail.slice(at + SERVER_OPENING_END.length).trim();
  return rest === "" ? STARTED : `${STARTED} ${rest}`;
}

export function RunStart({
  context,
  selection,
}: {
  context: ContextDoc | null;
  selection: Selection;
}) {
  const runParams = selection.runId === null ? undefined : { run_id: selection.runId };
  const read = useScreenRead<RunStartDoc>("/api/v1/run-start-state", runParams);
  const action = useActionState(read.retry);
  // FR-CONSOLE-69: who has no paper yet, by name, before the teacher starts grading.
  const papers = useScreenRead<PapersDoc>(
    selection.classId === null ? null : "/api/v1/papers",
    selection.classId === null ? undefined : { cohort_id: selection.classId },
  ).data;
  const navigate = useNavigate();

  // The published test versions a run can grade against, the selected package's first.
  const versions = useMemo(() => {
    const published = (context?.packages ?? []).filter((p) => p.published_version_id !== null);
    published.sort((a, b) =>
      a.package_id === selection.packageId ? -1 : b.package_id === selection.packageId ? 1 : 0);
    return published.map((p) => p.published_version_id as string);
  }, [context, selection.packageId]);
  const [version, setVersion] = useState<string>("");
  useEffect(() => {
    if (version === "" || !versions.includes(version)) setVersion(versions[0] ?? "");
  }, [versions, version]);

  const classRuns = useMemo(
    () =>
      newestRunFirst((context?.runs ?? []).filter((r) => r.cohort_id === selection.classId)),
    [context, selection.classId],
  );

  // FR-UI-55: each start is priced one activation at a time (its own busy state, so the two
  // starts never stand in for each other); a new run's price that comes back after the class
  // or test changed opens nothing.
  const openingWaiting = useSingleFlight();
  const openingNew = useSingleFlight();
  const shown = useRef({ classId: selection.classId, version });
  shown.current = { classId: selection.classId, version };

  const openStart = (
    title: string,
    summary: string,
    previewQuery: Record<string, string>,
    body: Record<string, unknown>,
  ): void => {
    if (action.pending !== null) return;
    if (typeof body["run_id"] === "string") {
      void openingWaiting.start(() => priceAndOpen(title, summary, previewQuery, body, () => true));
      return;
    }
    const asked = { classId: selection.classId, version };
    void openingNew.start(() =>
      priceAndOpen(title, summary, previewQuery, body, () =>
        shown.current.classId === asked.classId && shown.current.version === asked.version));
  };

  const priceAndOpen = async (
    title: string,
    summary: string,
    previewQuery: Record<string, string>,
    body: Record<string, unknown>,
    stillCurrent: () => boolean,
  ): Promise<void> => {
    // The confirmation's content is the API's (FR-CONSOLE-43): the preview read priced on
    // the configuration the start will run under. A refused preview opens the dialog with
    // the refusal named, so the teacher sees why before deciding.
    try {
      const preview = await fetchRead<{ banner: string; estimate: string | null }>(
        "/api/v1/run-start-preview", undefined, previewQuery);
      if (!stillCurrent()) return;
      action.open({
        title,
        description: `${summary} ${profileSentence(preview.banner)}${estimateSentence(preview.estimate)}`,
        confirm: "Start",
        action: "start run",
        body,
        said: startedSentence,
      });
    } catch (failure: unknown) {
      if (!stillCurrent()) return;
      action.open({
        title,
        description: `The console could not price this run (${failure instanceof Error ? failure.message : String(failure)}). Starting it may be refused for the same reason.`,
        confirm: "Start",
        action: "start run",
        body,
        said: startedSentence,
      });
    }
  };

  return (
    <ReadScreen title="Start a run" read={read}>
      {(data) => {
        const waiting = data.run_id !== null && data.status === "pending";
        const canStartNew =
          selection.classId !== null && version !== "" && data.profile !== null;
        return (
          <>
            <p className="hub-state">
              {data.run_id === null
                ? "No grading run has started for this class yet."
                : `The grading run for class ${data.cohort_id}, test ` +
                  `${versionName(data.package_version_id, context?.packages)}, is ` +
                  `${(data.status ? entityStateLabel(data.status) : "Not known yet").toLowerCase()}.`}
            </p>
            {data.run_id !== null && (
              <BusyButton
                type="button"
                className={waiting ? "button button-primary" : "button"}
                aria-haspopup="dialog"
                busy={openingWaiting.busy}
                onClick={() => {
                  if (data.run_id === null) return;
                  void openStart(
                    "Start this run",
                    "The waiting run starts grading under the settings it was made with.",
                    { run_id: data.run_id },
                    { run_id: data.run_id },
                  );
                }}
              >
                Start the run
              </BusyButton>
            )}
            <section className="panel" aria-label="Start a new grading run">
              <h2>Start a new grading run</h2>
              {papers?.summary !== undefined && papers.summary.without_paper.length > 0 && (
                <p className="settings-error" aria-label="Students without a paper">
                  {papers.summary.without_paper.length} of {papers.summary.listed} students have
                  no paper read yet: {papers.summary.without_paper.join(", ")}. They get no
                  result from this run.{" "}
                  <a href="#/papers" onClick={() => navigate("/papers")}>
                    Load their papers first
                  </a>{" "}
                  if you have them.
                </p>
              )}
              {selection.classId === null ? (
                <p>
                  Choose a class first —{" "}
                  <a href="#/class" onClick={() => navigate("/class")}>
                    set up a class
                  </a>
                  .
                </p>
              ) : versions.length === 0 ? (
                <p>
                  No test is published yet —{" "}
                  <a href="#/package" onClick={() => navigate("/package")}>
                    set up the test
                  </a>{" "}
                  first.
                </p>
              ) : (
                <form
                  className="settings-form"
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (!canStartNew || selection.classId === null) return;
                    void openStart(
                      `Grade class ${selection.classId}`,
                      `Every paper read for class ${selection.classId} is graded against ` +
                        `test ${versionName(version, context?.packages)}, with the models in this console's settings. The run ` +
                        "keeps going if you close the browser.",
                      {
                        cohort_id: selection.classId,
                        package_version: version,
                        profile: data.profile ?? "",
                      },
                      {
                        cohort_id: selection.classId,
                        package_version: version,
                        profile: data.profile ?? "",
                      },
                    );
                  }}
                >
                  <div className="settings-row">
                    <span className="step-name">Class</span>
                    <span>{selection.classId}</span>
                  </div>
                  {data.profile !== null && (
                    <div className="settings-row">
                      <span className="step-name">Settings profile</span>
                      <span>{data.profile}</span>
                    </div>
                  )}
                  <div className="settings-row">
                    <label htmlFor="run-version">Test version</label>
                    <select
                      id="run-version"
                      aria-describedby={formatIdFor("run-version")}
                      value={version}
                      onChange={(event) => setVersion(event.target.value)}
                    >
                      {versions.map((v) => (
                        <option key={v} value={v}>
                          {versionName(v, context?.packages)}
                        </option>
                      ))}
                    </select>
                    <FormatLine
                      id={formatIdFor("run-version")}
                      spec="Choose the published test these papers are graded against"
                    />
                  </div>
                  {classRuns.length > 0 && (
                    <p className="step-note">
                      This class already has {plural(classRuns.length, "grading run")}; a new one grades
                      its papers again.
                    </p>
                  )}
                  {data.profile === null && (
                    <p className="settings-error">
                      The console was started without a settings profile, so it cannot start a
                      run. Ask the person who started the console to set one.
                    </p>
                  )}
                  <div className="settings-actions">
                    <BusyButton
                      type="submit"
                      className="button button-primary"
                      aria-haspopup="dialog"
                      disabled={!canStartNew}
                      busy={openingNew.busy}
                    >
                      Start a new grading run
                    </BusyButton>
                  </div>
                </form>
              )}
            </section>
            {action.pending !== null && (
              <ConfirmDialog
                pending={action.pending}
                onClose={action.close}
                onDone={(result) => {
                  action.finish(result);
                  if (result.dispatched === true && result.refused !== true) {
                    // The started run, by id: the outcome's own sentence names it ("run <id>
                    // started …"); a restart keeps the run it named. The class rides along,
                    // so the monitor shows exactly this run, never the launch-time one.
                    const started = /^run (\S+) started/.exec(result.detail ?? "")?.[1];
                    const restarted = action.pending?.body["run_id"];
                    navigate("/monitor", {
                      class: selection.classId,
                      run: started ?? (typeof restarted === "string" ? restarted : null),
                    });
                  }
                }}
              />
            )}
          </>
        );
      }}
    </ReadScreen>
  );
}
