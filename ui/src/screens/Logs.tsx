import { useEffect, useMemo, useState } from "react";
import { CircleDot, Copy, Flag, Search, TriangleAlert, X } from "lucide-react";
import type { AiCallBlock, AiCallDisplay, AiCallRow, AiCallSection, AiCallsDoc, JobsDoc, LogsDoc }
  from "../api";
import { Screen } from "../components/Screen";
import { ShortTimestamp } from "../components/ShortTimestamp";
import { Highlighted, IconButton, PageHeader, Tabs, formatMoney, plural } from "../components/ui";
import { useScreenRead } from "../useScreenRead";
import { useNavigate } from "../navigate";
import { durationLabel } from "../wizard/vocabulary";
import { AiDecisions } from "./AiDecisions";
import "../styles/screens/logs.css";

/**
 * The logs page (FR-UI-18, FR-UI-34/35, FR-UI-88): three tabs over the run in focus.
 *
 * **AI decisions** is the default tab, the answer-level view (FR-UI-96, built in
 * `AiDecisions.tsx`). **Run log** is the run's stage-by-stage records as a timeline — an icon
 * and a time per event, a search field with counted kind filters, a small time histogram, and
 * "Copy for support" as an icon button with a tooltip. **AI calls** is the journal of the model
 * calls the run made (FR-CONSOLE-78): one row per call, searchable by student, question or
 * model and filtered by kind and model with counted facets, opening to the call's human
 * projection (FR-UI-58) — labeled sections whose multiline text keeps its own line layout,
 * and, for a made decision, the logical request and reply as separately copyable pretty JSON.
 * The UI renders the read model as returned (CT-UI-15): what the journal does not hold is
 * labeled as absent, and a recorded reply is never dressed up as a confirmed grade decision.
 * The tab (and any filters) ride the address, so a link from a student's page opens the right
 * view directly.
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

/** What a "Copy the full record" action says (§4.8.8): the complete recorded field may contain the
 * student's work — copying it is the explicitly labeled action, never the default. */
const JSON_WARNING =
  "The full record is everything in this call, which may contain the student's work.";

const RUN_LOG_KINDS = [
  { id: "problem", label: "Problem" },
  { id: "milestone", label: "Milestone" },
  { id: "summary", label: "Summary" },
] as const;

type RunLogKind = (typeof RUN_LOG_KINDS)[number]["id"];

/** A verbatim payload as the fallback panels show it: the journal's own JSON,
 * pretty-printed; a recorded string stays the string it is. */
function verbatim(payload: unknown): string {
  return typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
}

/** The copy button (FR-UI-35): the panel's text onto the clipboard, with the same
 * refusal sentence the support copy uses when the browser says no. The plain **Copy**
 * takes the panel's visible human text; the explicitly named **Copy the full record** takes the
 * complete recorded field and carries the student-work warning with it (§4.8.8). */
function CopyButton({ text, label = "Copy", warn = false }:
                    { text: string; label?: string; warn?: boolean }) {
  const [copied, setCopied] = useState<string | null>(null);
  const refused = "The browser refused the copy — select the text by hand.";
  return (
    <>
      <button
        type="button"
        className="button button-sm button-tertiary"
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

/** One counted filter: the label, the page's own count, and its pressed state. */
function Facet({ label, count, active, onToggle }: {
  label: string;
  count: number;
  active: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      className={`logs-facet${active ? " is-active" : ""}`}
      aria-pressed={active}
      onClick={onToggle}
    >
      {label} <span className="logs-facet-count">{count}</span>
    </button>
  );
}

/** A search term's words, for marking matches. */
function termsOf(query: string): string[] {
  return query.trim().split(/\s+/).filter((term) => term.length >= 2);
}

/** The time alone for a call's left rail (the mockup's time column); the full recorded
 * timestamp stays in the expanded Call details. */
function clockOf(at: string | null): string {
  if (at === null || at === "") return "time not recorded";
  const time = Date.parse(at);
  if (Number.isNaN(time)) return at;
  return new Date(time).toLocaleTimeString(undefined, {
    hour: "2-digit", minute: "2-digit", second: "2-digit",
  });
}

/**
 * The page's calls over time: twelve equal time buckets with a bar per bucket, drawn from the
 * records' own timestamps. A page with no readable time renders nothing rather than a
 * fabricated shape.
 */
function TimeHistogram({ stamps, caption }: { stamps: Array<string | null>; caption: string }) {
  const times = stamps
    .map((stamp) => (stamp === null ? Number.NaN : Date.parse(stamp)))
    .filter((time) => !Number.isNaN(time));
  if (times.length === 0) {
    return null;
  }
  const buckets = 12;
  const first = Math.min(...times);
  const last = Math.max(...times);
  const span = Math.max(1, last - first);
  const counts = Array.from({ length: buckets }, () => 0);
  for (const time of times) {
    const at = Math.min(buckets - 1, Math.floor(((time - first) / span) * buckets));
    counts[at] = (counts[at] ?? 0) + 1;
  }
  const peak = Math.max(...counts, 1);
  const clock = (value: number): string =>
    new Date(value).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return (
    <figure className="logs-histogram" data-field="logs.histogram">
      <div className="logs-histogram-bars" aria-hidden="true">
        {counts.map((count, index) => (
          <span
            key={index}
            className="logs-histogram-bar"
            data-count={count}
            style={{ height: `${Math.max(4, Math.round((count / peak) * 100))}%` }}
          />
        ))}
      </div>
      <figcaption className="logs-histogram-caption">
        {caption} · {clock(first)}–{clock(last)}
      </figcaption>
    </figure>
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

/** The field blocks of a section as one two-column key–value table (the mockup's record
 * shape), and the remaining blocks below it. */
function SectionBlocks({ blocks }: { blocks: AiCallBlock[] }) {
  const fields = blocks.filter((block) => block.kind === "field");
  const rest = blocks.filter((block) => block.kind !== "field");
  return (
    <>
      {fields.length > 0 && (
        <dl className="ai-call-facts">
          {fields.map((block, index) => (
            <div key={index} className="ai-call-fact">
              <dt>{(block as Extract<AiCallBlock, { kind: "field" }>).label}</dt>
              <dd>{(block as Extract<AiCallBlock, { kind: "field" }>).value}</dd>
            </div>
          ))}
        </dl>
      )}
      {rest.map((block, index) => (
        <div key={index} className="ai-call-block">
          {block.label !== null && <p className="ai-call-block-label">{block.label}</p>}
          <pre className="ai-call-verbatim">
            {block.kind === "body" ? block.body : block.json}
          </pre>
        </div>
      ))}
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
        : <SectionBlocks blocks={section.blocks} />}
    </section>
  );
}

/** One section as its own panel: the call details, the assessment and the attempt
 * outcome each stand alone, with the section's own heading as the panel's. */
function SectionPanel({ section }: { section: AiCallSection }) {
  const mark = asRecordedMark(section);
  return (
    <section className="ai-call-panel ai-call-panel-meta">
      <h4>
        {section.heading}
        {mark !== null && <span className="step-note">{mark}</span>}
      </h4>
      {section.state === "shown"
        ? <SectionBlocks blocks={section.blocks} />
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
    <div className="ai-call-body">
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
        <div className="ai-call-actions">
          <CopyButton text={partText(sections, "request")} />
          {requestJson !== null && <CopyButton text={requestJson} label="Copy the full record" warn />}
        </div>
      </section>
      <section className="ai-call-panel">
        <h4>{answered}</h4>
        {sections.filter((section) => section.part === "response").map((section, index) => (
          <DisplaySection key={index} section={section} />
        ))}
        <div className="ai-call-actions">
          <CopyButton text={partText(sections, "response")} />
          {responseJson !== null && <CopyButton text={responseJson} label="Copy the full record" warn />}
        </div>
      </section>
      {sections.filter((section) => section.part === "outcome").map((section, index) => (
        <SectionPanel key={index} section={section} />
      ))}
    </div>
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
    <div className="ai-call-body">
      {item.error !== null && item.error !== "" && (
        <p className="criterion-why">This call ended with a problem: {item.error}</p>
      )}
      <section className="ai-call-panel">
        <h4>{asked}</h4>
        <pre className="ai-call-verbatim">{requestText}</pre>
        <div className="ai-call-actions">
          <CopyButton text={requestText} label="Copy the full record" warn />
        </div>
      </section>
      <section className="ai-call-panel">
        <h4>{answered}</h4>
        {responseText === null
          ? <p className="step-note">{ABSENT_WORDS.not_recorded}</p>
          : <p className="ai-call-verbatim">{responseText}</p>}
        {responseText !== null && (
          <div className="ai-call-actions">
            <CopyButton text={responseText}
                        label={typeof item.response === "string" ? "Copy" : "Copy the full record"} warn />
          </div>
        )}
      </section>
    </div>
  );
}

/** One AI-call row (FR-UI-34/35): kind, student, question, model, time, duration, cost on
 * the closed row; the call's human panels on the open one — the served display's labeled
 * sections when it is this format, the raw record otherwise. */
function AiCallRowView({ item, terms }: { item: AiCallRow; terms: string[] }) {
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
  const cost = item.cost === null ? "—" : formatMoney(item.cost);
  return (
    <li className={`ai-call-row ai-call-${item.kind}`}>
      <details>
        <summary>
          <span className="ai-call-when">{clockOf(item.at)}</span>
          <span className="ai-call-summary-main">
            <span className="ai-call-kind">{item.kind_label}</span>{" "}
            <strong className="ai-call-head">
              <Highlighted text={head} terms={terms} />
            </strong>
          </span>
          <span className="ai-call-meta">
            <span>{item.model ?? "no model recorded"}</span>
            <span aria-hidden="true">·</span>
            <span>{item.latency_ms === null ? "—" : durationLabel(item.latency_ms / 1000)}</span>
            <span aria-hidden="true">·</span>
            <span>{cost}</span>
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
 * calls, filterable by kind, model and a search in the teacher's own words, paginated like
 * the steps tab. The student and question a link arrived with stay applied — this is the
 * "How was this graded?" view. */
function AiCallsTab({ runId, params }: { runId: string | null; params: URLSearchParams | undefined }) {
  const [page, setPage] = useState(1);
  const [kind, setKind] = useState("");
  const [query, setQuery] = useState("");
  const [model, setModel] = useState("");
  const [kindFacet, setKindFacet] = useState("");
  const student = params?.get("student") ?? undefined;
  const questionId = params?.get("question") ?? params?.get("question_id") ?? undefined;
  useEffect(() => {
    setPage(1);
    setModel("");
    setKindFacet("");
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
  const terms = termsOf(query);
  const needle = query.trim().toLowerCase();
  const items = read.data?.items ?? [];
  const searched = needle === ""
    ? items
    : items.filter((item) => {
        const hay = `${item.student_name ?? ""} ${item.question ?? ""} ${item.kind_label} `
          + `${item.model ?? ""} ${item.criterion_id ?? ""}`.toLowerCase();
        return terms.length === 0
          ? hay.includes(needle)
          : terms.every((term) => hay.includes(term.toLowerCase()));
      });
  const kinds = new Map<string, number>();
  for (const item of searched) {
    kinds.set(item.kind_label, (kinds.get(item.kind_label) ?? 0) + 1);
  }
  const kindFiltered = kindFacet === ""
    ? searched
    : searched.filter((item) => item.kind_label === kindFacet);
  const models = new Map<string, number>();
  for (const item of kindFiltered) {
    const name = item.model ?? "no model recorded";
    models.set(name, (models.get(name) ?? 0) + 1);
  }
  const shown = model === "" ? kindFiltered : kindFiltered.filter((item) => (item.model ?? "") === model);
  const groups = new Map<string, AiCallRow[]>();
  for (const item of shown) {
    const list = groups.get(item.kind_label);
    if (list === undefined) groups.set(item.kind_label, [item]);
    else list.push(item);
  }
  const removeTerm = (term: string): void => {
    setQuery(terms.filter((entry) => entry !== term).join(" "));
    setModel("");
    setKindFacet("");
  };
  return (
    <div className="logs-tab-body">
      <ReadAlert error={read.error} retry={read.retry} />
      {read.error === null && read.data === null && <p>Reading.</p>}
      {filtered && (
        <p className="logs-context-note">
          {shownStudent !== null ? `Showing the calls for ${shownStudent}` : "Showing filtered calls"}
          {questionId !== undefined ? `, question ${questionId}` : ""}.
        </p>
      )}
      <form className="logs-toolbar" role="search" onSubmit={(event) => event.preventDefault()}>
        <label htmlFor="ai-calls-search">Search the AI calls</label>
        <span className="logs-search-field">
          <Search size={16} aria-hidden="true" />
          <input
            id="ai-calls-search"
            type="search"
            value={query}
            placeholder="e.g. a student's name, a question, or a model"
            onChange={(event) => {
              setQuery(event.target.value);
              // A new search can leave the chosen model with no rows; clear it so the
              // filter never hides every call with no visible way back.
              setModel("");
              setKindFacet("");
            }}
          />
        </span>
        <label htmlFor="ai-calls-kind" className="logs-select-label">
          Which calls{" "}
          <select
            id="ai-calls-kind"
            value={kind}
            onChange={(event) => setKind(event.target.value)}
          >
            <option value="">The grading calls</option>
            <option value="jev_decision">Decision model calls</option>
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
        <p className="logs-count">
          {plural(shown.length, "call")} shown on this page
          {read.data === null ? "" : ` of ${plural(read.data.total, "call")}`}.
        </p>
      </form>

      {terms.length > 0 && (
        <div className="logs-chips" role="group" aria-label="We searched for">
          <span className="logs-chips-lead">We searched for:</span>
          {terms.map((term) => (
            <span key={term} className="logs-chip">
              <span>{term}</span>
              <IconButton label={`Remove ${term}`} onClick={() => removeTerm(term)}>
                <X size={12} aria-hidden="true" />
              </IconButton>
            </span>
          ))}
        </div>
      )}

      <div className="logs-split">
        <aside className="logs-rail" aria-label="Refine the calls">
          <h2 className="logs-rail-title">Refine by</h2>
          <fieldset className="logs-facet-group">
            <legend>Kind</legend>
            {[...kinds.entries()]
              .sort((left, right) => right[1] - left[1])
              .map(([name, count]) => (
                <Facet
                  key={name}
                  label={name}
                  count={count}
                  active={kindFacet === name}
                  onToggle={() => {
                    setKindFacet((current) => (current === name ? "" : name));
                    // The chosen model may have no call of the new kind; clear it so the
                    // filter never hides every call with no visible way back.
                    setModel("");
                  }}
                />
              ))}
            {kinds.size === 0 && <p className="logs-rail-note">No call of any kind on this page.</p>}
          </fieldset>
          <fieldset className="logs-facet-group">
            <legend>Model</legend>
            {[...models.entries()]
              .sort((left, right) => right[1] - left[1])
              .map(([name, count]) => (
                <Facet
                  key={name}
                  label={name}
                  count={count}
                  active={model === name}
                  onToggle={() => setModel((current) => (current === name ? "" : name))}
                />
              ))}
            {models.size === 0 && <p className="logs-rail-note">No model on this page.</p>}
          </fieldset>
          <p className="logs-rail-note">Counts are for the calls on this page.</p>
        </aside>

        <div className="logs-results">
          {read.data !== null && (
            <TimeHistogram
              stamps={shown.map((item) => item.at)}
              caption="These calls over time"
            />
          )}

          {read.data !== null && shown.length === 0 ? (
            <p>No AI call matches this view.</p>
          ) : (
            [...groups.entries()].map(([label, rows]) => (
              <section key={label} className="ai-call-group">
                <h3 className="ai-call-group-head">
                  {label} <span>{plural(rows.length, "call")}</span>
                </h3>
                <ul className="ai-calls-list">
                  {rows.map((item) => (
                    <AiCallRowView key={`${item.call_id ?? ""}-${item.attempt ?? 0}`} item={item}
                      terms={terms} />
                  ))}
                </ul>
              </section>
            ))
          )}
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
        </div>
      </div>
    </div>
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

function logKind(record: LogsDoc["records"][number]): RunLogKind {
  if (record.kind === "problem") return "problem";
  if (record.kind === "milestone") return "milestone";
  return "summary";
}

/** One run-log event on the timeline rail: icon, time, stage and message, with the
 * record's own detail behind a Details disclosure. The semantic classes the tests read
 * (`log-row`, `log-stage`, `log-at`, `log-text`, `log-detail`) stay on the visual rail. */
function LogRow({ record, terms }: { record: LogsDoc["records"][number]; terms: string[] }) {
  const { Glyph, tone, word } = logLook(record);
  return (
    <li className={`timeline-event tone-${tone} log-row log-${record.kind}`}>
      <span className="timeline-dot" aria-hidden="true">
        <Glyph size={14} />
      </span>
      <ShortTimestamp className="log-at timeline-when" value={record.at} missing="Time not recorded" />
      <span className="log-body">
        {record.stage !== null && (
          <span className="log-stage"><Highlighted text={record.stage} terms={terms} /></span>
        )}
        <span className="visually-hidden">{word}</span>
        <p className="log-text"><Highlighted text={record.text} terms={terms} /></p>
        {record.detail !== null && record.detail !== "" && (
          <details className="log-detail">
            <summary>Details</summary>
            <p><Highlighted text={record.detail} terms={terms} /></p>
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
  const hay = `${record.stage ?? ""} ${record.text} ${record.detail ?? ""}`.toLowerCase();
  const terms = termsOf(filter);
  return terms.length === 0
    ? hay.includes(needle)
    : terms.every((term) => hay.includes(term.toLowerCase()));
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
  const [kind, setKind] = useState<RunLogKind | "">("");
  const [copied, setCopied] = useState<string | null>(null);
  // A new run in focus starts its own first page — the previous run's page number says
  // nothing about this one's, and neither does its copied note.
  useEffect(() => {
    setPage(1);
    setCopied(null);
    setKind("");
  }, [runId]);
  const read = useScreenRead<LogsDoc>(
    runId === null ? null : "/api/v1/logs",
    runId === null ? undefined : { run_id: runId, page: String(page) },
  );

  const copyForSupport = (): void => {
    const records = read.data?.records.filter(
      (record) => matches(record, filter)
        && (kind === "" || logKind(record) === kind)) ?? [];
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
  const searched = data.records.filter((record) => matches(record, filter));
  const counts = new Map<RunLogKind, number>(RUN_LOG_KINDS.map((entry) => [entry.id, 0]));
  for (const record of searched) {
    const id = logKind(record);
    counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  const shown = kind === "" ? searched : searched.filter((record) => logKind(record) === kind);
  const terms = termsOf(filter);
  return (
    <div className="logs-tab-body">
      {runId !== null && <RunProgress runId={runId} />}
      <form className="logs-toolbar logs-filter" role="search"
        onSubmit={(event) => event.preventDefault()}>
        <label htmlFor="logs-filter-box">Filter the records</label>
        <span className="logs-search-field">
          <Search size={16} aria-hidden="true" />
          <input
            id="logs-filter-box"
            type="search"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            placeholder="e.g. reading"
          />
        </span>
        {data.records.length > 0 && (
          <IconButton label="Copy for support" onClick={copyForSupport}>
            <Copy size={16} aria-hidden="true" />
          </IconButton>
        )}
        <p className="logs-count">
          {plural(shown.length, "record")} shown on this page.
        </p>
      </form>

      <div className="logs-facets" role="group" aria-label="Kinds of record">
        {RUN_LOG_KINDS.filter((entry) => (counts.get(entry.id) ?? 0) > 0).map((entry) => (
          <Facet
            key={entry.id}
            label={entry.label}
            count={counts.get(entry.id) ?? 0}
            active={kind === entry.id}
            onToggle={() => setKind((current) => (current === entry.id ? "" : entry.id))}
          />
        ))}
      </div>

      {copied !== null && (
        <p role="status" className="action-outcome">
          {copied}
        </p>
      )}

      <TimeHistogram stamps={shown.map((record) => record.at)} caption="These records over time" />

      {data.records.length === 0 ? (
        <p>The console holds no records for this run yet.</p>
      ) : shown.length === 0 ? (
        <p>No record on this page matches that filter.</p>
      ) : (
        <ol className="logs-list timeline" aria-label="Run log">
          {shown.map((record) => (
            <LogRow key={record.record_id} record={record} terms={terms} />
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
    </div>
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
      <Screen title="Logs" subtitle="Every decision and every ask, from one grading run.">
        <p>Choose a grading run from the switcher above — the logs page reads the run in focus.</p>
      </Screen>
    );
  }
  return (
    <>
      <PageHeader
        title="Logs"
        subtitle="Every decision and every ask, from one grading run. Times are in your time zone."
      />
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
        <div data-field="logs.events">
          {tab === "ai-calls"
            ? <AiCallsTab runId={runId} params={params} />
            : tab === "steps"
              ? <RunStepsTab runId={runId} />
              : <AiDecisions runId={runId} params={params} />}
        </div>
      </Tabs>
    </>
  );
}
