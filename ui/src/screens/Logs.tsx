import { useEffect, useState } from "react";
import { CircleDot, Copy, Flag, TriangleAlert } from "lucide-react";
import type { AiCallBlock, AiCallDisplay, AiCallRow, AiCallSection, AiCallsDoc, JobsDoc, LogsDoc }
  from "../api";
import { Screen } from "../components/Screen";
import { ShortTimestamp } from "../components/ShortTimestamp";
import { EmptyState, IconButton, Tabs } from "../components/ui";
import { useScreenRead } from "../useScreenRead";
import { useNavigate } from "../navigate";
import { durationLabel } from "../wizard/vocabulary";
import "../styles/screens/logs.css";

/**
 * The logs page (FR-UI-18, FR-UI-34/35, FR-UI-88): three tabs over the run in focus.
 *
 * **AI decisions** is the default tab, the answer-level view (FR-UI-96). It is built by
 * its own issue; this screen reserves the tab and the route state so that view can land
 * without reshuffling the screen. **Run log** is the run's stage-by-stage records as a
 * timeline — an icon and a time per event, a search field, and "Copy for support" as an
 * icon button with a tooltip. The same "grading steps" count Monitor and Jobs show sits
 * above it (VI-224). **AI calls** is the journal of the model calls the run made
 * (FR-CONSOLE-78): one row per call, opening to the call's human projection (FR-UI-58) —
 * labeled sections whose multiline text keeps its own line layout, and, for a made
 * decision, the logical request and reply as separately copyable pretty JSON. The UI
 * renders the read model as returned (CT-UI-15): what the journal does not hold is
 * labeled as absent, and a recorded reply is never dressed up as a confirmed grade
 * decision. The tab (and any filters) ride the address, so a link from a student's page
 * opens the right view directly.
 */

/** Which two panels an expanded row shows (FR-UI-35): the grading calls are named for
 * who answered; every other kind takes the general titles. */
const PANEL_TITLES: Record<string, [string, string]> = {
  jev_decision: ["Question sent to Jev", "Jev's answer"],
  ai_judge: ["Question sent to the judge", "The judge's answer"],
};

/** The display projection's format tag, copied from the console's `call_display` module
 * (the SPA has no seam into the console's Python): the UI checks it before reading the
 * sections and falls back to the raw record when the served shape is not this one. */
const DISPLAY_FORMAT = "aeh.console/call-display/1";

/** The absence words the projection itself uses (FR-UI-58): the UI says what the journal
 * does not hold instead of inventing a result. */
const ABSENT_WORDS: Record<string, string> = {
  not_recorded: "(not recorded)",
  unavailable: "(not available)",
};

/** What a Copy JSON action says (§4.8.8): the complete recorded field may contain the
 * student's work — copying it is the explicitly labeled action, never the default. */
const JSON_WARNING =
  "Copy JSON takes the complete recorded call, which may contain the student's work.";

/** A verbatim payload as the fallback panels show it: the journal's own JSON,
 * pretty-printed; a recorded string stays the string it is. */
function verbatim(payload: unknown): string {
  return typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
}

/** The copy button (FR-UI-35): the panel's text onto the clipboard, with the same
 * refusal sentence the support copy uses when the browser says no. The plain **Copy**
 * takes the panel's visible human text; the explicitly named **Copy JSON** takes the
 * complete recorded field and carries the student-work warning with it (§4.8.8). */
function CopyButton({ text, label = "Copy", warn = false }:
                    { text: string; label?: string; warn?: boolean }) {
  const [copied, setCopied] = useState<string | null>(null);
  const refused = "The browser refused the copy — select the text by hand.";
  return (
    <>
      <button
        type="button"
        className="button"
        onClick={() => {
          if (navigator.clipboard === undefined) {
            setCopied(refused);
            return;
          }
          navigator.clipboard.writeText(text).then(
            () => setCopied("Copied."),
            () => setCopied(refused),
          );
        }}
      >
        {label}
      </button>
      {warn && <span className="step-note"> {JSON_WARNING}</span>}
      {copied !== null && (
        <span role="status" className="step-note"> {copied}</span>
      )}
    </>
  );
}

/** A tab's read failure, rendered recoverably: the reason and a retry, the same shape
 * every other screen's failed read takes. */
function ReadAlert({ error, retry }: { error: string | null; retry: () => void }) {
  if (error === null) {
    return null;
  }
  return (
    <p role="alert" className="screen-alert">
      The records could not be read ({error}).{" "}
      <button type="button" className="button" onClick={retry}>
        Retry
      </button>
    </p>
  );
}

/** A section's visible text, as the panel's default copy carries it (CT-CONSOLE-31:
 * ordinary copy is what the screen shows, headings included). */
function sectionText(section: AiCallSection): string {
  if (section.state !== "shown") {
    return `${section.heading} ${ABSENT_WORDS[section.state] ?? section.state}`;
  }
  const lines = [section.heading + (asRecordedMark(section) ?? "")];
  for (const block of section.blocks) {
    if (block.kind === "field") {
      lines.push(`${block.label}: ${block.value}`);
    } else {
      if (block.label !== null) {
        lines.push(block.label);
      }
      lines.push(block.kind === "body" ? block.body : block.json);
    }
  }
  return lines.join("\n");
}

/** The "(as recorded)" mark for a section whose shape was not recognized — left out
 * when the projection's own heading already carries it (the as-recorded request's
 * heading does), so the mark never shows twice. */
function asRecordedMark(section: AiCallSection): string | null {
  if (section.parsed || section.heading.endsWith("(as recorded)")) {
    return null;
  }
  return " (as recorded)";
}

/** The visible text of every section of one part of the attempt. */
function partText(sections: AiCallSection[], part: string): string {
  return sections.filter((section) => section.part === part)
    .map((section) => sectionText(section))
    .join("\n\n");
}

/** One block (FR-UI-58): a fact as a labeled line, a quoted text whose own line layout
 * stays literal, or pretty JSON exactly as the read serialized it. */
function DisplayBlock({ block }: { block: AiCallBlock }) {
  if (block.kind === "field") {
    return <p className="ai-call-field">{block.label}: {block.value}</p>;
  }
  return (
    <>
      {block.label !== null && <p className="ai-call-block-label">{block.label}</p>}
      <pre className="ai-call-verbatim">
        {block.kind === "body" ? block.body : block.json}
      </pre>
    </>
  );
}

/** One labeled section inside a panel: its heading, an "(as recorded)" mark when the
 * record's shape was not recognized, its blocks — or the honest absence word when the
 * journal does not hold it. */
function DisplaySection({ section }: { section: AiCallSection }) {
  const absent = section.state === "shown"
    ? null
    : ABSENT_WORDS[section.state] ?? section.state;
  const mark = asRecordedMark(section);
  return (
    <section className="ai-call-section">
      <h5>
        {section.heading}
        {mark !== null && <span className="step-note">{mark}</span>}
      </h5>
      {absent !== null
        ? <p className="step-note">{absent}</p>
        : section.blocks.map((block, index) => <DisplayBlock key={index} block={block} />)}
    </section>
  );
}

/** One section as its own panel: the call details, the assessment and the attempt
 * outcome each stand alone, with the section's own heading as the panel's. */
function SectionPanel({ section }: { section: AiCallSection }) {
  const mark = asRecordedMark(section);
  return (
    <section className="ai-call-panel">
      <h4>
        {section.heading}
        {mark !== null && <span className="step-note">{mark}</span>}
      </h4>
      {section.state === "shown"
        ? section.blocks.map((block, index) => <DisplayBlock key={index} block={block} />)
        : <p className="step-note">{ABSENT_WORDS[section.state] ?? section.state}</p>}
    </section>
  );
}

/** Which copy actions one panel offers: the visible human text always, and the labeled
 * JSON copy when the recorded field is one — a recorded string already is the text the
 * sections show. */
function requestJsonText(item: AiCallRow, display: AiCallDisplay): string | null {
  if (display.jev_json !== null) {
    return display.jev_json.request;
  }
  return typeof item.request === "string" ? null : verbatim(item.request);
}

function responseJsonText(item: AiCallRow, display: AiCallDisplay): string | null {
  if (display.jev_json !== null) {
    return display.jev_json.response;
  }
  return typeof item.response === "string" ? null : verbatim(item.response);
}

/** An expanded row's panels from the served display (FR-UI-58): the call's details and
 * outcome as their own panels, the request sections under the panel that names who was
 * asked, the answer's under the one that names who answered — the confidence check's own
 * words distinguishing a recorded reply from a confirmed grade decision, including the
 * sentence that the log does not record whether the answer was used for the grade. */
function DisplayBody({ item, display, asked, answered }:
                     { item: AiCallRow; display: AiCallDisplay; asked: string; answered: string }) {
  const sections = display.sections;
  const requestJson = requestJsonText(item, display);
  const responseJson = responseJsonText(item, display);
  return (
    <>
      {item.error !== null && item.error !== "" && (
        <p className="criterion-why">This call ended with a problem: {item.error}</p>
      )}
      {sections.filter((section) => section.part === "call").map((section, index) => (
        <SectionPanel key={index} section={section} />
      ))}
      <section className="ai-call-panel">
        <h4>{asked}</h4>
        {sections.filter((section) => section.part === "request").map((section, index) => (
          <DisplaySection key={index} section={section} />
        ))}
        <CopyButton text={partText(sections, "request")} />
        {requestJson !== null && <CopyButton text={requestJson} label="Copy JSON" warn />}
      </section>
      <section className="ai-call-panel">
        <h4>{answered}</h4>
        {sections.filter((section) => section.part === "response").map((section, index) => (
          <DisplaySection key={index} section={section} />
        ))}
        <CopyButton text={partText(sections, "response")} />
        {responseJson !== null && <CopyButton text={responseJson} label="Copy JSON" warn />}
      </section>
      {sections.filter((section) => section.part === "outcome").map((section, index) => (
        <SectionPanel key={index} section={section} />
      ))}
    </>
  );
}

/** The fallback when the read served no display of this format: the raw record, shown
 * as it is — an absent response is labeled, not rendered as the literal `null`, and a
 * recorded string is copied by plain Copy (it is the text the panel shows); only the
 * JSON payloads copy behind the labeled action. */
function VerbatimBody({ item, asked, answered }:
                      { item: AiCallRow; asked: string; answered: string }) {
  const requestText = verbatim(item.request);
  const responseAbsent = item.response === null || item.response === undefined;
  const responseText = responseAbsent ? null : verbatim(item.response);
  return (
    <>
      {item.error !== null && item.error !== "" && (
        <p className="criterion-why">This call ended with a problem: {item.error}</p>
      )}
      <section className="ai-call-panel">
        <h4>{asked}</h4>
        <pre className="ai-call-verbatim">{requestText}</pre>
        <CopyButton text={requestText} label="Copy JSON" warn />
      </section>
      <section className="ai-call-panel">
        <h4>{answered}</h4>
        {responseText === null
          ? <p className="step-note">{ABSENT_WORDS.not_recorded}</p>
          : <p className="ai-call-verbatim">{responseText}</p>}
        {responseText !== null && (
          <CopyButton text={responseText}
                      label={typeof item.response === "string" ? "Copy" : "Copy JSON"} warn />
        )}
      </section>
    </>
  );
}

/** One AI-call row (FR-UI-34/35): kind, student, question, model, time, duration, cost on
 * the closed row; the call's human panels on the open one — the served display's labeled
 * sections when it is this format, the raw record otherwise. */
function AiCallRowView({ item }: { item: AiCallRow }) {
  const [asked, answered] = PANEL_TITLES[item.kind] ?? ["What the AI was asked", "What it answered"];
  const display = item.display?.format === DISPLAY_FORMAT ? item.display : undefined;
  // The rubric id rides the heading whenever it says more than the question: a question
  // with two rubrics (Q1's two aspects) would otherwise show two rows both named "Q1".
  const question = item.question ?? "";
  const where = item.criterion_id !== null && item.criterion_id !== question
    ? `${question} · ${item.criterion_id}`
    : question;
  const head = item.student_name !== null
    ? `${item.student_name} — ${where}`
    : item.kind_label;
  return (
    <li className={`ai-call-row ai-call-${item.kind}`}>
      <details>
        <summary>
          <span className="ai-call-kind">{item.kind_label}</span>{" "}
          <strong>{head}</strong>{" "}
          <span className="step-note">
            {item.model ?? "—"} · <ShortTimestamp value={item.at} missing="—" /> ·{" "}
            {item.latency_ms === null ? "—" : durationLabel(item.latency_ms / 1000)} ·{" "}
            {item.cost === null ? "—" : `$${String(item.cost)}`}
          </span>
        </summary>
        {display
          ? <DisplayBody item={item} display={display} asked={asked} answered={answered} />
          : <VerbatimBody item={item} asked={asked} answered={answered} />}
      </details>
    </li>
  );
}

/** The AI-calls tab (FR-CONSOLE-78): the run's journaled calls, defaulting to the grading
 * calls, filterable by kind, paginated like the steps tab. The student and question a
 * link arrived with stay applied — this is the "How was this graded?" view. */
function AiCallsTab({ runId, params }: { runId: string | null; params: URLSearchParams | undefined }) {
  const [page, setPage] = useState(1);
  const [kind, setKind] = useState("");
  const student = params?.get("student") ?? undefined;
  const questionId = params?.get("question") ?? params?.get("question_id") ?? undefined;
  useEffect(() => {
    setPage(1);
  }, [runId, student, questionId, kind]);
  const read = useScreenRead<AiCallsDoc>(
    runId === null ? null : "/api/v1/ai-calls",
    runId === null
      ? undefined
      : {
          run_id: runId,
          page: String(page),
          ...(student !== undefined ? { student } : {}),
          ...(questionId !== undefined ? { question_id: questionId } : {}),
          ...(kind !== "" ? { kind } : {}),
        },
  );
  const filtered = (runId !== null && (student !== undefined || questionId !== undefined)) || kind !== "";
  // The note names the student the way the rows do — the listed name, not the ref —
  // taken from the first call once the read answers.
  const shownStudent = student !== undefined
    ? read.data?.items.find((item) => item.student_name !== null)?.student_name ?? student
    : null;
  return (
    <>
      <ReadAlert error={read.error} retry={read.retry} />
      {read.error === null && read.data === null && <p>Reading.</p>}
      {filtered && (
        <p className="step-note">
          {shownStudent !== null ? `Showing the calls for ${shownStudent}` : "Showing filtered calls"}
          {questionId !== undefined ? `, question ${questionId}` : ""}.
        </p>
      )}
      <form className="logs-filter" onSubmit={(event) => event.preventDefault()}>
        <label htmlFor="ai-calls-kind">
          Which calls{" "}
          <select
            id="ai-calls-kind"
            value={kind}
            onChange={(event) => setKind(event.target.value)}
          >
            <option value="">The grading calls</option>
            <option value="jev_decision">Jev decisions</option>
            <option value="ai_judge">AI judge calls</option>
            <option value="all">Every kind</option>
            <option value="page_reading">Page reading</option>
            <option value="package_drafting">Package drafting</option>
            <option value="rubric_setup">Rubric setup</option>
            <option value="answer_extraction">Answer finding</option>
            <option value="feedback_writing">Feedback writing</option>
            <option value="help_question">Help question</option>
            <option value="unlabelled">Other AI call</option>
          </select>
        </label>
      </form>
      {read.data !== null && read.data.items.length === 0 ? (
        <p>No AI call matches this view.</p>
      ) : read.data !== null ? (
        <ul className="ai-calls-list" data-field="logs.events">
          {read.data.items.map((item) => (
            <AiCallRowView key={`${item.call_id ?? ""}-${item.attempt ?? 0}`} item={item} />
          ))}
        </ul>
      ) : null}
      {read.data !== null && (
        <p className="logs-pages">
          {read.data.items.length} call{read.data.items.length === 1 ? "" : "s"} on this page
          of {read.data.total}.
          {read.data.more && (
            <button type="button" className="button" onClick={() => setPage(page + 1)}>
              Show the next page
            </button>
          )}
          {page > 1 && (
            <button type="button" className="button" onClick={() => setPage(1)}>
              Back to the first page
            </button>
          )}
        </p>
      )}
    </>
  );
}

/** The type icon and tone of one run-log event (TC-UI-84: every event has an icon and a
 * time). A milestone is a flag, a stage summary a dot, a problem a warning triangle. */
function logLook(record: LogsDoc["records"][number]) {
  if (record.kind === "problem") {
    return { Glyph: TriangleAlert, tone: "danger" as const, word: "problem" };
  }
  if (record.kind === "milestone") {
    return { Glyph: Flag, tone: "success" as const, word: "milestone" };
  }
  return { Glyph: CircleDot, tone: "info" as const, word: "summary" };
}

/** One run-log event on the timeline rail: icon, time, stage and message, with the
 * record's own detail behind a Details disclosure. The semantic classes the tests read
 * (`log-row`, `log-stage`, `log-at`, `log-text`, `log-detail`) stay on the visual rail. */
function LogRow({ record }: { record: LogsDoc["records"][number] }) {
  const { Glyph, tone, word } = logLook(record);
  return (
    <li className={`timeline-event tone-${tone} log-row log-${record.kind}`}>
      <span className="timeline-dot" aria-hidden="true">
        <Glyph size={14} />
      </span>
      <ShortTimestamp className="log-at timeline-when" value={record.at} missing="Time not recorded" />
      <span className="log-body">
        {record.stage !== null && <span className="log-stage">{record.stage}</span>}
        <span className="visually-hidden">{word}</span>
        <p className="log-text">{record.text}</p>
        {record.detail !== null && record.detail !== "" && (
          <details className="log-detail">
            <summary>Details</summary>
            <p>{record.detail}</p>
          </details>
        )}
      </span>
    </li>
  );
}

function matches(record: LogsDoc["records"][number], filter: string): boolean {
  const needle = filter.trim().toLowerCase();
  if (needle === "") {
    return true;
  }
  return (
    (record.stage ?? "").toLowerCase().includes(needle) ||
    record.text.toLowerCase().includes(needle)
  );
}

/** The same progress figure Monitor and Jobs show (VI-224): the run job's own done count
 * over its total, in the one unit, "grading steps", with the stage named. It polls like
 * Jobs, so a log left open while grading advances never shows a stale count. */
function RunProgress({ runId }: { runId: string }) {
  const jobs = useScreenRead<JobsDoc>("/api/v1/jobs", undefined, 3000);
  const job = jobs.data?.jobs.find((candidate) => candidate.job_id === runId);
  const done = job?.progress.done ?? null;
  const total = job?.progress.total ?? null;
  if (done === null || total === null) {
    return null;
  }
  return (
    <p className="logs-progress" data-field="logs.progress">
      <span className="logs-progress-stage">Grading</span>{" "}
      <span className="logs-progress-count">{done} of {total} grading steps</span>
    </p>
  );
}

function RunStepsTab({ runId }: { runId: string | null }) {
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  // A new run in focus starts its own first page — the previous run's page number says
  // nothing about this one's, and neither does its copied note.
  useEffect(() => {
    setPage(1);
    setCopied(null);
  }, [runId]);
  const read = useScreenRead<LogsDoc>(
    runId === null ? null : "/api/v1/logs",
    runId === null ? undefined : { run_id: runId, page: String(page) },
  );

  const copyForSupport = (): void => {
    const records = read.data?.records.filter((record) => matches(record, filter)) ?? [];
    // The copied text is what the screen shows — the same records, nothing more (CT-UI-07:
    // no student names or paper text travel in a support bundle).
    const text = records
      .map((record) =>
        [record.stage ?? "", record.at ?? "", record.text, record.detail ?? ""]
          .filter((line) => line !== "")
          .join(" — "),
      )
      .join("\n");
    const refused = "The browser refused the copy — select the records by hand.";
    if (navigator.clipboard === undefined) {
      setCopied(refused);
      return;
    }
    navigator.clipboard.writeText(text).then(
      () => setCopied("Copied for support."),
      () => setCopied(refused),
    );
  };

  if (read.data === null) {
    return (
      <>
        <ReadAlert error={read.error} retry={read.retry} />
        {read.error === null && <p>Reading.</p>}
      </>
    );
  }
  const data = read.data;
  const shown = data.records.filter((record) => matches(record, filter));
  return (
    <>
      {runId !== null && <RunProgress runId={runId} />}
      <form className="logs-filter" role="search" onSubmit={(event) => event.preventDefault()}>
        <label htmlFor="logs-filter-box">Filter the records</label>
        <input
          id="logs-filter-box"
          type="search"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          placeholder="e.g. reading"
        />
        {data.records.length > 0 && (
          <IconButton label="Copy for support" onClick={copyForSupport}>
            <Copy size={16} aria-hidden="true" />
          </IconButton>
        )}
      </form>
      {copied !== null && (
        <p role="status" className="action-outcome">
          {copied}
        </p>
      )}
      {data.records.length === 0 ? (
        <p>The console holds no records for this run yet.</p>
      ) : shown.length === 0 ? (
        <p>No record on this page matches that filter.</p>
      ) : (
        <ol className="logs-list timeline" aria-label="Run log" data-field="logs.events">
          {shown.map((record) => (
            <LogRow key={record.record_id} record={record} />
          ))}
        </ol>
      )}
      <p className="logs-pages">
        {data.page.shown} record{data.page.shown === 1 ? "" : "s"} on this page.
        {data.page.more_available && (
          <button type="button" className="button" onClick={() => setPage(page + 1)}>
            Show the next page
          </button>
        )}
        {page > 1 && (
          <button type="button" className="button" onClick={() => setPage(1)}>
            Back to the first page
          </button>
        )}
      </p>
    </>
  );
}

/**
 * The AI decisions tab (FR-UI-96): the answer-level view, built by its own issue. The tab
 * and its route state exist here so that view can land without reshuffling this screen;
 * the region is explicit about what is not available rather than inventing rows.
 */
function AiDecisionsTab() {
  return (
    <section className="logs-decisions" aria-label="AI decisions" data-field="logs.ai_decisions">
      <EmptyState
        title="The answer view is not available yet"
        text="The Run log and AI calls tabs show this run’s records."
      />
    </section>
  );
}

/** The tab the address names, or the default (AI decisions) when it names none. The old
 * `steps` value still opens the Run log, so existing links keep working. */
function activeTab(params: URLSearchParams | undefined): "decisions" | "steps" | "ai-calls" {
  const tab = params?.get("tab");
  if (tab === "ai-calls") {
    return "ai-calls";
  }
  if (tab === "steps" || tab === "run-log") {
    return "steps";
  }
  return "decisions";
}

export function Logs({ runId, params }: { runId: string | null; params?: URLSearchParams }) {
  const navigate = useNavigate();
  const tab = activeTab(params);
  if (runId === null) {
    return (
      <Screen title="Logs">
        <p>Choose a grading run from the switcher above — the logs page reads the run in focus.</p>
      </Screen>
    );
  }
  return (
    <Screen title="Logs">
      <Tabs
        label="The run's logs"
        active={tab}
        onChange={(id) => navigate(`/logs?tab=${id}`)}
        tabs={[
          { id: "decisions", label: "AI decisions" },
          { id: "steps", label: "Run log" },
          { id: "ai-calls", label: "AI calls" },
        ]}
      >
        {tab === "ai-calls"
          ? <AiCallsTab runId={runId} params={params} />
          : tab === "steps"
            ? <RunStepsTab runId={runId} />
            : <AiDecisionsTab />}
      </Tabs>
    </Screen>
  );
}
