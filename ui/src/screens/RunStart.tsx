import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  fetchRead,
  type ActionResult,
  type ConfigDoc,
  type ContextDoc,
  type Papers as PapersDoc,
  type RunStartState as RunStartDoc,
  type TestRubricsDoc,
} from "../api";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { ReadScreen } from "../components/ReadScreen";
import { BusyButton, DisabledReason, useSingleFlight } from "../components/Outcome";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { newestRunFirst, type Selection } from "../wizard/derivation";
import { formatIdFor, FormatLine } from "../components/Field";
import { versionName } from "../wizard/vocabulary";
import { formatMoney, MoneyText, plural } from "../components/ui/format";
import { Card, KeyValueList } from "../components/ui";
import "../styles/screens/run-start.css";

/**
 * The run-start screen (FR-UI-86, rebuild plan WP-14): a summary of what a new grading run
 * would do — the papers it would grade, the questions and graders it would use, and the
 * estimated cost as the page's largest figure — beside the settings in the teacher's words.
 * The cost is the preview read's own figure (FR-CONSOLE-43), fetched for the current class,
 * test version and settings profile, so the confirmation repeats exactly the figure the page
 * showed. No settings profile id is rendered (FR-UI-86, CLR-ID): the deployment profile is
 * said as "On this computer" or "Online AI service".
 *
 * Starting is the console's "start run" control behind its confirmation (FR-UI-05): the
 * trigger **Start a new grading run** opens a modal dialog whose **Start** posts the preview
 * the teacher saw. A **waiting** run (still pending) restarts under its own frozen
 * configuration (FR-CONF-15): its own banner above the summary offers **Start the run**, and
 * the new-run summary stays on the page, so the teacher can still start a fresh run instead.
 */
const STARTED = "The grading run has started. It keeps going if you close the browser.";
const SERVER_OPENING_END = "resumes it after a restart.";
/** A refused preview in the teacher's words: what happened and what it means for starting.
 * The server's raw error is not shown — it can name a settings profile (FR-UI-86). */
const PRICE_FAILED_SUMMARY =
  "The console could not price this run. Starting it may be refused for the same reason. " +
  "The run keeps going if you close the browser.";

/** What a preview read has said about one subject, if anything. */
type PriceState =
  | { key: string; state: "priced"; estimate: string | null }
  | { key: string; state: "failed" };

/** The preview's estimate in the teacher's words: the orchestrator's own figure, rounded to
 * the cent, or a plain statement that none could be made (never an invented zero). */
function estimateSub(
  key: string | null,
  priced: PriceState | null,
  limit: string | null,
): string {
  if (key === null) return "Choose a class and a test to see the cost.";
  if (priced === null) return "Working out the cost…";
  if (priced.state === "failed" || priced.estimate === null) {
    return "No cost estimate is available for these settings.";
  }
  return limit === null ? "For this class and test" : `For this class and test · limit ${limit}`;
}

/** The start's success sentence: the screen's own opening (the server's names the run and a
 * command), then the server's teacher sentences after it — the coming blind sample
 * (FR-CONSOLE-82) and, on a test whose clarified rubric is being checked, that this class is
 * graded with the original rubric (FR-CONSOLE-90). */
function startedSentence(result: ActionResult): string {
  const detail = result.detail ?? "";
  const at = detail.indexOf(SERVER_OPENING_END);
  const rest = at === -1 ? "" : detail.slice(at + SERVER_OPENING_END.length).trim();
  return rest === "" ? STARTED : `${STARTED} ${rest}`;
}

/** One cost estimate: the figure as the page's (or the dialog's) largest number. */
function CostFigure({
  estimate,
  sub,
  label = "Estimated cost",
  className = "run-cost-tile",
  children,
}: {
  estimate: string | null;
  sub: ReactNode;
  label?: string;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <section className={className} aria-label={label}>
      <span className="run-cost-label">{label}</span>
      <MoneyText amount={estimate} className="run-cost-value" />
      <span className="run-cost-sub">{sub}</span>
      {children}
    </section>
  );
}

/**
 * One preview subject's price (FR-CONSOLE-43): fetched when the subject changes, and
 * replaced by the fresh figure the confirmation priced. A generation guard makes the
 * confirmation's result win: a slower on-load read can never overwrite it, and a
 * confirmation that fails leaves the page's current figure alone.
 */
function usePreviewPrice(
  key: string | null,
  query: Record<string, string> | null,
): {
  price: PriceState | null;
  record: (estimate: string | null) => void;
  invalidate: () => void;
} {
  const [price, setPrice] = useState<PriceState | null>(null);
  const generation = useRef(0);
  const latestQuery = useRef(query);
  latestQuery.current = query;
  useEffect(() => {
    if (key === null || latestQuery.current === null) {
      setPrice(null);
      return;
    }
    const mine = ++generation.current;
    fetchRead<{ banner: string; estimate: string | null }>(
      "/api/v1/run-start-preview",
      undefined,
      latestQuery.current,
    ).then(
      (next) => {
        if (generation.current === mine) {
          setPrice({ key, state: "priced", estimate: next.estimate });
        }
      },
      () => {
        if (generation.current === mine) setPrice({ key, state: "failed" });
      },
    );
    // `key` encodes every value the query names, so the captured query is current.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const record = useCallback(
    (estimate: string | null) => {
      generation.current += 1;
      if (key !== null) setPrice({ key, state: "priced", estimate });
    },
    [key],
  );
  const invalidate = useCallback(() => {
    generation.current += 1;
  }, []);
  return { price, record, invalidate };
}

/** The class's teacher label from the context read, else the selection's own key. */
function classLabelOf(context: ContextDoc | null, classId: string | null): string {
  if (classId === null) return "this class";
  const entry = [...(context?.classes ?? []), ...(context?.cohorts ?? [])].find(
    (candidate) => candidate.cohort_id === classId,
  );
  return entry?.label ?? classId;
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
  // The settings in the teacher's words (FR-UI-86, §4): the deployment profile, the
  // spending limit and the second-opinion seats. A configuration that cannot project
  // leaves the rows out rather than naming a raw key.
  const config = useScreenRead<ConfigDoc>("/api/v1/config").data;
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

  // The loaded test's questions (FR-CONSOLE-104), for the summary tile.
  const testRead = useScreenRead<TestRubricsDoc>(
    version === "" ? null : "/api/v1/packages/test",
    version === "" ? undefined : { package_version: version },
  );

  const classRuns = useMemo(
    () =>
      newestRunFirst((context?.runs ?? []).filter((r) => r.cohort_id === selection.classId)),
    [context, selection.classId],
  );

  // Two subjects can be on the page at once: the new run the summary describes, and a
  // waiting run's own restart. Each preview is its own price, so neither figure can stand
  // in for the other's confirmation.
  const data = read.data;
  const newSubject =
    data !== null && selection.classId !== null && version !== "" && data.profile !== null
      ? {
          key: `new:${selection.classId}:${version}:${data.profile}`,
          query: { cohort_id: selection.classId, package_version: version, profile: data.profile },
        }
      : null;
  const waitingSubject =
    data !== null && data.run_id !== null && data.status === "pending"
      ? { key: `run:${data.run_id}`, query: { run_id: data.run_id } }
      : null;
  const newPrice = usePreviewPrice(newSubject?.key ?? null, newSubject?.query ?? null);
  const waitingPrice = usePreviewPrice(waitingSubject?.key ?? null, waitingSubject?.query ?? null);
  const currentNew = newPrice.price?.key === newSubject?.key ? newPrice.price : null;
  const estimate = currentNew?.state === "priced" ? currentNew.estimate : null;
  const currentWaiting =
    waitingPrice.price?.key === waitingSubject?.key ? waitingPrice.price : null;
  const waitingEstimate = currentWaiting?.state === "priced" ? currentWaiting.estimate : null;

  // FR-UI-55: each start is priced one activation at a time (its own busy state, so the two
  // starts never stand in for each other); a new run's price that comes back after the class
  // or test changed opens nothing.
  const openingWaiting = useSingleFlight();
  const openingNew = useSingleFlight();
  const shown = useRef({ classId: selection.classId, version });
  shown.current = { classId: selection.classId, version };
  const shownWaiting = useRef<string | null>(null);
  shownWaiting.current = waitingSubject?.key ?? null;

  const openStart = (
    title: string,
    summary: string,
    previewQuery: Record<string, string>,
    body: Record<string, unknown>,
    limit: string | null,
    currentEstimate: string | null,
    record: (estimate: string | null) => void,
    invalidate: () => void,
  ): void => {
    if (action.pending !== null) return;
    if (typeof body["run_id"] === "string") {
      // The waiting run must still be the one the page shows when its price returns.
      const askedWaiting = `run:${body["run_id"]}`;
      void openingWaiting.start(() =>
        priceAndOpen(title, summary, previewQuery, body, () =>
          shownWaiting.current === askedWaiting, limit, currentEstimate, record, invalidate));
      return;
    }
    const asked = { classId: selection.classId, version };
    void openingNew.start(() =>
      priceAndOpen(title, summary, previewQuery, body, () =>
        shown.current.classId === asked.classId && shown.current.version === asked.version,
        limit, currentEstimate, record, invalidate));
  };

  const priceAndOpen = async (
    title: string,
    summary: string,
    previewQuery: Record<string, string>,
    body: Record<string, unknown>,
    stillCurrent: () => boolean,
    limit: string | null,
    currentEstimate: string | null,
    record: (estimate: string | null) => void,
    invalidate: () => void,
  ): Promise<void> => {
    // The confirmation re-prices the run as it will start (FR-CONSOLE-43): papers may have
    // finished intake and settings may have changed while the page was open. Its fresh
    // figure replaces the page's hero, so the dialog repeats what the page shows. A refused
    // preview opens the dialog with a plain refusal — never the raw error, which can name a
    // settings profile (FR-UI-86's no-profile-id rule).
    invalidate();
    try {
      const preview = await fetchRead<{ banner: string; estimate: string | null }>(
        "/api/v1/run-start-preview",
        undefined,
        previewQuery,
      );
      if (!stillCurrent()) return;
      record(preview.estimate);
      openWithCost(title, summary, preview.estimate, body, limit);
    } catch {
      if (!stillCurrent()) return;
      openWithCost(title, PRICE_FAILED_SUMMARY, currentEstimate, body, limit);
    }
  };

  const openWithCost = (
    title: string,
    summary: string,
    priced: string | null,
    body: Record<string, unknown>,
    limit: string | null,
  ): void => {
    action.open({
      title,
      description: summary,
      detail: (
        <CostFigure
          className="dialog-cost"
          estimate={priced}
          sub={
            priced === null
              ? "No cost estimate is available."
              : limit === null
                ? "Priced under the run's own settings."
                : `Limit ${limit}`
          }
        />
      ),
      confirm: "Start",
      action: "start run",
      body,
      said: startedSentence,
    });
  };

  return (
    <ReadScreen title="Start a run" read={read}>
      {(state) => {
        const classLabel = classLabelOf(context, state.cohort_id ?? selection.classId);
        const testLabel = versionName(version, context?.packages);
        const canStartNew =
          selection.classId !== null && version !== "" && state.profile !== null;
        const settings = config?.settings ?? [];
        const valueOf = (field: string): string | null => {
          const row = settings.find((candidate) => candidate.field === field);
          return row === undefined || row.value === "" ? null : row.value;
        };
        const deployment = valueOf("deployment_profile");
        const whereText =
          deployment === null
            ? null
            : deployment === "edge-local"
              ? "On this computer"
              : "Online AI service";
        const ceiling = valueOf("cost_ceiling");
        const limit =
          ceiling === null
            ? settings.length > 0
              ? "No limit set"
              : null
            : `${formatMoney(Number(ceiling))} per run`;
        const judgeSeats = settings.filter((row) => row.field.startsWith("judge_seat_")).length;
        const escalationSeats = settings.filter((row) =>
          row.field.startsWith("escalation_judge_seat_")).length;
        const gradersValue =
          judgeSeats === 0
            ? "—"
            : escalationSeats > 0
              ? `${judgeSeats} + ${escalationSeats}`
              : String(judgeSeats);
        const gradersSub =
          settings.length === 0
            ? "The graders could not be read."
            : escalationSeats > 0
              ? "per paper, plus second opinions"
              : "per paper";
        const secondOpinionText =
          settings.length === 0
            ? null
            : escalationSeats > 0
              ? "Asked when a grade needs another look"
              : "Not used";
        const summary = papers?.summary;
        const sheets = papers?.sheets ?? [];
        // What the run will actually grade (FR-ORCH-22): a matched paper that is not parked.
        // A parked paper is in the class but generates no scoring work until it is released;
        // a paper closed as unresolvable is not gradable either, but it is no longer parked.
        const gradable = summary === undefined
          ? null
          : sheets.length > 0
            ? sheets.filter((sheet) => sheet.matched === true && !sheet.parked).length
            : summary.with_paper;
        const closed = sheets.filter((sheet) => sheet.status === "incomplete").length;
        const parked = sheets.filter(
          (sheet) => sheet.parked && sheet.status !== "incomplete").length;
        const without = summary?.without_paper ?? [];
        const papersValue = gradable ?? "—";
        const papersSub =
          summary === undefined
            ? "The papers could not be read."
            : [
                without.length > 0
                  ? `${plural(without.length, "student")} with no paper yet: ${without.join(", ")}`
                  : null,
                parked > 0 ? `${plural(parked, "paper")} parked, not included` : null,
                closed > 0
                  ? `${plural(closed, "paper")} closed as unresolvable, not included`
                  : null,
              ]
                .filter((part): part is string => part !== null)
                .join(" · ") || "Every student has a paper";
        const questionCount = testRead.data?.questions.length ?? null;
        const questionsValue = questionCount ?? "—";
        const questionsSub =
          questionCount === null ? "The test could not be read." : "in this test";
        const costSub = estimateSub(newSubject?.key ?? null, currentNew, limit);
        const waitingCostSub =
          currentWaiting === null
            ? "Working out the cost…"
            : currentWaiting.state === "failed" || currentWaiting.estimate === null
              ? "No cost estimate is available for these settings."
              : "Priced under the run's own settings";
        const noPaper =
          summary === undefined
            ? ""
            : [
                without.length > 0
                  ? `${plural(without.length, "student")} ${
                      without.length === 1 ? "has" : "have"
                    } no paper and ${without.length === 1 ? "gets" : "get"} no result from this run.`
                  : null,
                parked > 0
                  ? `${plural(parked, "paper")} ${parked === 1 ? "is" : "are"} parked and ${
                      parked === 1 ? "is" : "are"
                    } not included.`
                  : null,
                closed > 0
                  ? `${plural(closed, "paper")} ${closed === 1 ? "is" : "are"} closed as ` +
                    `unresolvable and ${closed === 1 ? "is" : "are"} not included.`
                  : null,
              ]
                .filter((part): part is string => part !== null)
                .join(" ");
        const papersPhrase =
          gradable === null
            ? `Every paper read for ${classLabel}`
            : gradable > 0
              ? `${plural(gradable, "paper")} from ${classLabel}`
              : null;
        const newSummary =
          papersPhrase === null
            ? `No papers are ready to grade for ${classLabel} yet.` +
              `${noPaper === "" ? "" : ` ${noPaper}`} The run keeps going if you close the browser.`
            : `${papersPhrase} will be graded against ${testLabel}.` +
              `${noPaper === "" ? "" : ` ${noPaper}`} The run keeps going if you close the browser.`;
        const newBody = {
          cohort_id: selection.classId ?? "",
          package_version: version,
          profile: state.profile ?? "",
        };
        const disabledReason = canStartNew
          ? null
          : selection.classId === null
            ? "Choose a class first — set up a class."
            : versions.length === 0
              ? "No test is published yet — set up the test first."
              : "The console was started without a settings profile, so it cannot start a run.";
        const settingRows = [
          { key: "Class", value: classLabel },
          ...(whereText !== null ? [{ key: "Where grading runs", value: whereText }] : []),
          ...(secondOpinionText !== null
            ? [{ key: "Second opinion", value: secondOpinionText }]
            : []),
          ...(limit !== null ? [{ key: "Spending limit", value: limit }] : []),
        ];
        // The confirmation belongs to both starts (a new run and a waiting one): render it
        // beside the page, never inside one branch only.
        const confirmation = action.pending !== null && (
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
        );
        const waitingTest = versionName(state.package_version_id, context?.packages);
        const waitingSummary =
          `The waiting run for ${classLabel} against ${waitingTest} starts grading under ` +
          "the settings it was made with. The run keeps going if you close the browser.";

        return (
          <>
            <p className="page-subtitle">
              Check what will be graded and what it costs. The run keeps going if you close
              the browser.
            </p>
            {waitingSubject !== null && state.run_id !== null && (
              <Card title="A grading run is waiting">
                <p>
                  The grading run for class <strong>{state.cohort_id}</strong>, test{" "}
                  <strong>{waitingTest}</strong>, is waiting to start. It starts under the
                  settings it was made with.
                </p>
                <CostFigure
                  estimate={waitingEstimate}
                  sub={waitingCostSub}
                  label="Estimated cost of the waiting run"
                >
                  <div className="run-cost-actions">
                    <BusyButton
                      type="button"
                      className="button button-primary"
                      aria-haspopup="dialog"
                      busy={openingWaiting.busy}
                      onClick={() =>
                        openStart(
                          "Start the run?",
                          waitingSummary,
                          { run_id: state.run_id as string },
                          { run_id: state.run_id },
                          null,
                          waitingEstimate,
                          waitingPrice.record,
                          waitingPrice.invalidate,
                        )}
                    >
                      Start the run
                    </BusyButton>
                  </div>
                </CostFigure>
              </Card>
            )}
            <form
              className="run-start-form"
              onSubmit={(event) => {
                event.preventDefault();
                if (!canStartNew) return;
                openStart(
                  "Start a new grading run?",
                  newSummary,
                  newBody,
                  newBody,
                  limit,
                  estimate,
                  newPrice.record,
                  newPrice.invalidate,
                );
              }}
            >
              <div className="run-summary" data-field="run.summary">
                <div className="run-tiles">
                  <div className="run-tile">
                    <span className="run-tile-label">Papers to grade</span>
                    <span className="run-tile-value">{papersValue}</span>
                    <span className="run-tile-sub">{papersSub}</span>
                  </div>
                  <div className="run-tile">
                    <span className="run-tile-label">Questions</span>
                    <span className="run-tile-value">{questionsValue}</span>
                    <span className="run-tile-sub">{questionsSub}</span>
                  </div>
                  <div className="run-tile">
                    <span className="run-tile-label">Graders</span>
                    <span className="run-tile-value">{gradersValue}</span>
                    <span className="run-tile-sub">{gradersSub}</span>
                  </div>
                  <CostFigure estimate={estimate} sub={costSub}>
                    <div className="run-cost-actions">
                      <BusyButton
                        type="submit"
                        className={
                          waitingSubject === null
                            ? "button button-primary"
                            : "button"
                        }
                        aria-haspopup="dialog"
                        disabled={!canStartNew}
                        aria-describedby={
                          disabledReason === null ? undefined : "run-start-disabled"
                        }
                        busy={openingNew.busy}
                      >
                        Start a new grading run
                      </BusyButton>
                    </div>
                    <DisabledReason id="run-start-disabled" reason={disabledReason} />
                    <p className="run-cost-note">
                      You'll confirm once more before anything is spent.
                    </p>
                  </CostFigure>
                </div>
                <Card title="What happens">
                  <ol className="run-stages">
                    <li className="run-stage">
                      <span className="run-stage-name">Read answers</span>
                      <span className="run-stage-note">from the scans</span>
                    </li>
                    <li className="run-stage">
                      <span className="run-stage-name">Grade</span>
                      <span className="run-stage-note">
                        {judgeSeats > 0 ? `${plural(judgeSeats, "grader")} per part` : "every rubric part"}
                      </span>
                    </li>
                    <li className="run-stage">
                      <span className="run-stage-name">Second opinion</span>
                      <span className="run-stage-note">when a grade needs another look</span>
                    </li>
                    <li className="run-stage">
                      <span className="run-stage-name">Combine</span>
                      <span className="run-stage-note">into one grade per part</span>
                    </li>
                    <li className="run-stage">
                      <span className="run-stage-name">Feedback</span>
                      <span className="run-stage-note">for every student</span>
                    </li>
                  </ol>
                  <p className="step-note">
                    Progress is shown per stage and per rubric part, never per student.
                  </p>
                </Card>
                <Card
                  title="Settings for this run"
                  actions={
                    <a
                      href="#/settings"
                      onClick={(event) => {
                        event.preventDefault();
                        navigate("/settings");
                      }}
                    >
                      Change in Settings
                    </a>
                  }
                >
                  <div className="run-field">
                    <label htmlFor="run-version">Test version</label>
                    <select
                      id="run-version"
                      aria-describedby={formatIdFor("run-version")}
                      value={version}
                      onChange={(event) => setVersion(event.target.value)}
                    >
                      {versions.map((candidate) => (
                        <option key={candidate} value={candidate}>
                          {versionName(candidate, context?.packages)}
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
                      This class already has {plural(classRuns.length, "grading run")}; a new
                      one grades its papers again.
                    </p>
                  )}
                  <KeyValueList rows={settingRows} />
                </Card>
              </div>
            </form>
            {confirmation}
          </>
        );
      }}
    </ReadScreen>
  );
}
