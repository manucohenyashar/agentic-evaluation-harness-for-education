import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { Search, X } from "lucide-react";
import {
  fetchRead,
  performAction,
  type AiDecisionChip,
  type AiDecisionMapCell,
  type AiCallRow,
  type AiCallsDoc,
  type AiDecisionRow,
  type AiDecisionsDoc,
  type ConfidenceBasis,
  type StudentDetail,
  type TestRubricLevel,
  type TestRubricsDoc,
} from "../api";
import { Field, type ControlProps } from "../components/Field";
import { ShortTimestamp } from "../components/ShortTimestamp";
import { textOutcome, useOutcome } from "../components/Outcome";
import {
  Button,
  Card,
  ConfidenceMeter,
  ConfidenceSwatch,
  ConfidenceText,
  Dialog,
  IconButton,
  SegmentedControl,
  StatusPill,
  plural,
  type Tone,
} from "../components/ui";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import "../styles/screens/ai-decisions.css";

/**
 * The AI decisions view (`/logs`, the default tab; FR-UI-96, WP-16).
 *
 * The unit is the answer — a student × rubric part — not the raw AI call. The view is built for a
 * very large dataset (NFR-UI-12): the server pages the rows (`HARNESS_UI_PAGE_SIZE`, cursor-
 * paged), the list renders only its visible window, and the overview map renders only the
 * columns in view. A search in the teacher's own words comes back as removable chips, so the
 * teacher can see how a query was read. The lenses carry the server's own counts, so a badge
 * always equals the rows it opens.
 *
 * Every grader level shows that grader's confidence and every final grade shows the final
 * confidence with its "Based on" line (B.7b). Raw requests and replies stay behind "For
 * support": the panel carries a redacted technical record (no student name, no paper text) and
 * links to the AI calls tab, where the exact calls sit behind its own warning.
 */

/** The AI-decisions lenses, in the order the server lists them (FR-UI-96). */
const LENSES: Array<{ id: string; label: string }> = [
  { id: "disagreed", label: "Graders disagreed" },
  { id: "low", label: "Low confidence" },
  { id: "changed", label: "Changed by you" },
  { id: "no_paper", label: "No paper" },
  { id: "agreed", label: "All agreed" },
];

/** The words a lens chip is rendered back as when the query is rebuilt without that chip. */
const LENS_QUERY: Record<string, string> = {
  disagreed: "graders disagreed",
  low: "low confidence",
  changed: "changed by you",
  no_paper: "no paper",
  agreed: "all agreed",
};

const LENS_LABEL: Record<string, string> = Object.fromEntries(
  LENSES.map((lens) => [lens.id, lens.label]),
);

/** The virtual list's fixed item heights (tokens: 64 px and 48 px). */
const ROW_HEIGHT = 64;
const GROUP_HEIGHT = 48;
const OVERSCAN = 6;
/** The map's cell geometry: a 12 px square on a 24 px row. */
const MAP_CELL = 12;
const MAP_ROW = 24;

const OUTCOME_CLASSES = new Set([
  "agreed", "final", "not_final", "disagreed", "low", "changed", "accepted", "hidden",
]);

/** One rubric part, with everything the group heading and the decision panel need. */
interface PartInfo {
  criterionId: string;
  questionId: string;
  questionText: string;
  number: number;
  of: number;
  levels: TestRubricLevel[];
  heading: string;
  short: string;
}

interface RubricInfo {
  parts: Map<string, PartInfo>;
  order: string[];
}

/** The package's rubric as the group headings and the level choices read it. A read that has
 * not answered yet (or has no test) gives an empty map: the view then falls back to the row's
 * own question label. */
function rubricInfo(doc: TestRubricsDoc | null): RubricInfo {
  const parts = new Map<string, PartInfo>();
  const order: string[] = [];
  for (const question of doc?.questions ?? []) {
    const of = question.rubrics.length;
    question.rubrics.forEach((rubric, index) => {
      const text = question.text.trim();
      const suffix = of > 1 ? ` · Part ${index + 1}` : "";
      const label = text === "" ? question.question_id : `${question.question_id} · ${shortText(text)}`;
      parts.set(rubric.criterion_id, {
        criterionId: rubric.criterion_id,
        questionId: question.question_id,
        questionText: text,
        number: index + 1,
        of,
        levels: rubric.score_levels,
        heading: `${label}${suffix}`,
        short: `${question.question_id}${of > 1 ? `·${index + 1}` : ""}`,
      });
      order.push(rubric.criterion_id);
    });
  }
  return { parts, order };
}

/** A question's prompt shortened to one line for a group heading. */
function shortText(text: string): string {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= 56) return clean;
  const cut = clean.slice(0, 56);
  const space = cut.lastIndexOf(" ");
  return `${space > 24 ? cut.slice(0, space) : cut}…`;
}

/** The level's place on the package's own scale, low (0, neutral stone) → high (3, indigo). */
function levelTone(part: PartInfo | undefined, level: string): number {
  const names = (part?.levels ?? []).map((entry) => entry.name);
  const index = names.indexOf(level);
  if (index < 0 || names.length < 2) return 1;
  return Math.max(0, Math.min(3, Math.round((index * 3) / (names.length - 1))));
}

/** A level as the indigo level chip (`lv*` only — never a confidence hue). */
function LevelChip({ level, part }: { level: string; part: PartInfo | undefined }) {
  const tone = levelTone(part, level);
  return <span className={`level-chip level-chip-${tone}`}>{level}</span>;
}

function statusOf(row: AiDecisionRow): { tone: Tone; label: string } {
  if (row.teacher_action === "changed") return { tone: "success", label: "Changed by you" };
  if (row.teacher_action === "accepted") return { tone: "success", label: "Confirmed by you" };
  if (row.state === "final" && row.routing !== "queued") return { tone: "success", label: "Final" };
  if (row.routing === "queued") return { tone: "warning", label: "Waiting for you" };
  return { tone: "neutral", label: "Not final" };
}

/** A percentage for the basis sentence: whole, never a decimal. */
function percent(value: number | null | undefined): string | null {
  return value === null || value === undefined ? null : `${Math.round(value * 100)}%`;
}

/**
 * The "Based on: …" line (FR-CONSOLE-107, FR-UI-94): the M-AGG inputs that produced the final
 * confidence, in the teacher's words. The UI never recomputes the figure; it explains it.
 */
function basedOnLine(basis: ConfidenceBasis | null): string {
  if (basis === null) return "Not recorded.";
  const pieces: string[] = [`graders agreed ${basis.graders_agreed} of ${basis.graders_total}`];
  const low = percent(basis.grader_confidence_min);
  const high = percent(basis.grader_confidence_max);
  if (low !== null && high !== null) {
    pieces.push(low === high ? `their own confidence ${low}` : `their own confidence ${low}–${high}`);
  }
  pieces.push(basis.evidence_quoted ? "evidence quoted" : "no evidence quoted");
  if (basis.reading_confidence !== null && basis.reading_confidence !== undefined) {
    pieces.push(`handwriting read ${percent(basis.reading_confidence)}`);
  }
  for (const cap of basis.caps_fired ?? []) pieces.push(cap);
  if ((basis.override_history ?? 0) > 0) {
    pieces.push(`${plural(basis.override_history ?? 0, "earlier change")} by you`);
  }
  return `${pieces.join(" · ")}.`;
}

/** Why this answer did or did not wait for the teacher, in one sentence. */
function decisionNote(row: AiDecisionRow): string {
  if (row.teacher_action === "changed") {
    return "You changed this grade. The AI's original level and confidence stay on record.";
  }
  if (row.teacher_action === "accepted") {
    return "You confirmed this grade. The AI's confidence from before your review stays on record.";
  }
  if (row.routing === "queued") {
    return row.confidence_band === "low"
      ? "Its confidence was low, so it waited in your review queue instead of going straight into the grades."
      : "It went to your review queue instead of going straight into the grades.";
  }
  if (row.state === "final") {
    return "The graders agreed, so it went straight into the grades.";
  }
  return "This grade is not final yet.";
}

function rowKey(row: AiDecisionRow): string {
  return `${row.run_id}\u0000${row.submission_id}\u0000${row.criterion_id}`;
}

function mapKey(cell: AiDecisionMapCell): string {
  return `${cell.run_id}\u0000${cell.package_version_id ?? ""}\u0000`
    + `${cell.submission_id}\u0000${cell.criterion_id}`;
}

/** The chips a query is rebuilt from, so removing one re-queries exactly the rest. */
function chipsToQuery(chips: AiDecisionChip[]): string {
  return chips
    .map((chip) => (chip.kind === "lens" ? LENS_QUERY[chip.value] ?? chip.value : chip.value))
    .join(" ")
    .trim();
}

function chipLabel(chip: AiDecisionChip): string {
  switch (chip.kind) {
    case "question":
      return `Question ${chip.value}`;
    case "student":
      return `Student ${chip.value}`;
    case "level":
      return `Level ${chip.value}`;
    case "lens":
      return LENS_LABEL[chip.value] ?? chip.value;
    default:
      return chip.value;
  }
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** The quote with the search's own words marked (`mark`), the rest as plain text. */
function Highlighted({ text, terms }: { text: string; terms: string[] }) {
  const clean = terms.map((term) => term.trim()).filter((term) => term.length >= 2);
  if (clean.length === 0 || text === "") return <>{text}</>;
  const pattern = new RegExp(`(${clean.map(escapeRegExp).join("|")})`, "gi");
  const wanted = new Set(clean.map((term) => term.toLowerCase()));
  return (
    <>
      {text.split(pattern).map((part, index) =>
        wanted.has(part.toLowerCase())
          ? <mark key={index}>{part}</mark>
          : <span key={index}>{part}</span>,
      )}
    </>
  );
}

/** The search terms worth marking inside a quote: the free text and the named student or
 * level, never a lens word or a question id. */
function highlightTerms(chips: AiDecisionChip[]): string[] {
  return chips
    .filter((chip) => chip.kind === "text" || chip.kind === "student" || chip.kind === "level")
    .map((chip) => chip.value);
}

interface DecisionsState {
  doc: AiDecisionsDoc | null;
  rows: AiDecisionRow[];
  cursor: string | null;
  error: string | null;
  loading: boolean;
  loadingMore: boolean;
  loadMore: () => void;
  retry: () => void;
}

/**
 * The paged AI-decisions read. A filter change starts its first page again; "Load more" (and
 * reaching the end of the rendered list) appends the next cursor's page. The document's totals,
 * chips, lens counts and map are the first page's — they describe the whole query, not the page.
 */
function useDecisions(
  runId: string | null,
  scope: string,
  q: string,
  lens: string,
  criterion: string,
): DecisionsState {
  const [doc, setDoc] = useState<AiDecisionsDoc | null>(null);
  const [rows, setRows] = useState<AiDecisionRow[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [attempt, setAttempt] = useState(0);
  // A synchronous guard: two scroll events in one frame must not fetch the same cursor twice.
  const paging = useRef(false);
  // Every filter change starts a new generation: a page request still in flight from the old
  // one is aborted, and a response that races through anyway is ignored rather than appended.
  const generation = useRef(0);
  const pageRequest = useRef<AbortController | null>(null);

  const params = useMemo(() => {
    const out: Record<string, string> = { scope };
    if (q !== "") out.q = q;
    if (lens !== "") out.lens = lens;
    if (criterion !== "") out.criterion = criterion;
    return out;
  }, [scope, q, lens, criterion]);

  useEffect(() => {
    generation.current += 1;
    pageRequest.current?.abort();
    paging.current = false;
    setLoadingMore(false);
    if (runId === null) {
      setDoc(null);
      setRows([]);
      setCursor(null);
      setError(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    // The old query's document is not this query's: clear it rather than show a stale map,
    // totals or rubric beside rows that have already been cleared.
    setDoc(null);
    setRows([]);
    setCursor(null);
    fetchRead<AiDecisionsDoc>("/api/v1/ai-decisions", controller.signal, {
      ...params,
      run_id: runId,
    }).then(
      (answer) => {
        if (controller.signal.aborted) return;
        setDoc(answer);
        setRows(answer.rows);
        setCursor(answer.next_cursor);
        setLoading(false);
      },
      (failure: unknown) => {
        if (controller.signal.aborted) return;
        setError(failure instanceof Error ? failure.message : String(failure));
        setLoading(false);
      },
    );
    return () => controller.abort();
    // `attempt` is the retry; `params` is a function of the four filters above.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, params, attempt]);

  const loadMore = useCallback(() => {
    if (runId === null || cursor === null || paging.current) return;
    paging.current = true;
    setLoadingMore(true);
    const forGeneration = generation.current;
    const controller = new AbortController();
    pageRequest.current = controller;
    fetchRead<AiDecisionsDoc>("/api/v1/ai-decisions", controller.signal, {
      ...params,
      run_id: runId,
      cursor,
    }).then(
      (answer) => {
        if (forGeneration !== generation.current) return;
        setRows((current) => [...current, ...answer.rows]);
        setCursor(answer.next_cursor);
        setLoadingMore(false);
        paging.current = false;
      },
      (failure: unknown) => {
        if (forGeneration !== generation.current) return;
        setError(failure instanceof Error ? failure.message : String(failure));
        setLoadingMore(false);
        paging.current = false;
      },
    );
  }, [runId, cursor, params]);

  return {
    doc, rows, cursor, error, loading, loadingMore, loadMore,
    retry: () => setAttempt((value) => value + 1),
  };
}

interface Item {
  kind: "group" | "row";
  key: string;
  height: number;
  part?: PartInfo;
  question?: string;
  count?: number;
  rowIndex?: number;
  row?: AiDecisionRow;
}

/** A rubric part is version-scoped: two tests may reuse a criterion id. */
function groupKey(versionId: string | null | undefined, criterionId: string): string {
  return `${versionId ?? ""}\u0000${criterionId}`;
}

/** The rows grouped by rubric part, flattened into the virtual list's items. A row from
 * another test version (the whole-term scope) keeps its own group and falls back to the
 * read's question label, so two tests' `C1`s never share a heading or a level scale. */
function groupedItems(
  rows: AiDecisionRow[],
  rubric: RubricInfo,
  versionId: string | null | undefined,
  narrow: boolean,
): Item[] {
  const groups = new Map<string, number[]>();
  rows.forEach((row, index) => {
    const key = groupKey(row.package_version_id, row.criterion_id);
    const list = groups.get(key);
    if (list === undefined) groups.set(key, [index]);
    else list.push(index);
  });
  const known = rubric.order
    .map((criterion) => groupKey(versionId, criterion))
    .filter((key) => groups.has(key));
  const unknown = [...groups.keys()].filter((key) => !known.includes(key)).sort();
  const partOf = (row: AiDecisionRow): PartInfo | undefined =>
    row.package_version_id === versionId ? rubric.parts.get(row.criterion_id) : undefined;
  const items: Item[] = [];
  for (const key of [...known, ...unknown]) {
    const indexes = groups.get(key) ?? [];
    const first = indexes.length === 0 ? undefined : rows[indexes[0] ?? 0];
    const part = first === undefined ? undefined : partOf(first);
    items.push({
      kind: "group",
      key: `group:${key}`,
      height: GROUP_HEIGHT,
      count: indexes.length,
      part,
      question: first?.question_label,
    });
    for (const index of indexes) {
      const row = rows[index];
      if (row === undefined) continue;
      // Every grader keeps its own line: the row grows with the panel rather than clipping
      // the confidence a teacher needs (B.7b). Narrow layouts stack, so they start taller.
      const graders = row.graders.length;
      // A grader's `ConfidenceText` chip is about 21 px tall plus the 2 px stack gap; the
      // row must contain every one of them rather than clip a confidence (B.7b).
      const height = narrow
        ? Math.max(120, 60 + graders * 23)
        : Math.max(ROW_HEIGHT, 16 + graders * 23);
      items.push({
        kind: "row",
        key: `row:${rowKey(row)}`,
        height,
        row,
        rowIndex: index,
        part: partOf(row),
      });
    }
  }
  return items;
}

/** The first item starting at or after `y` (binary search over the item offsets). */
function itemAt(offsets: Array<{ top: number; height: number }>, y: number): number {
  let low = 0;
  let high = offsets.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    const item = offsets[middle];
    if (item === undefined || item.top + item.height <= y) low = middle + 1;
    else high = middle;
  }
  return Math.min(low, Math.max(0, offsets.length - 1));
}

/** The support record: the technical facts, with the student's name and the paper's words
 * left out (`CT-UI-07`: a support bundle carries neither). */
function supportRecord(row: AiDecisionRow): Record<string, unknown> {
  return {
    run_id: row.run_id,
    submission_id: row.submission_id,
    criterion_id: row.criterion_id,
    question_id: row.question_id,
    criterion_band: row.criterion_band,
    confidence: row.confidence,
    confidence_band: row.confidence_band,
    state: row.state,
    routing: row.routing,
    graders: row.graders.map((grader) => ({
      grader: grader.grader, source: grader.source, band: grader.band,
      confidence: grader.confidence,
    })),
    teacher_action: row.teacher_action,
    teacher_name: row.teacher_name,
    teacher_action_at: row.teacher_action_at,
    confidence_before_review: row.confidence_before_review,
  };
}

/** What the AI was asked and what it replied, for one answer, behind "For support". The
 * decisions read carries no request or reply, so this is the journal's own record, fetched
 * only when the teacher opens the disclosure. */
function SupportCalls({ row }: { row: AiDecisionRow }) {
  const [calls, setCalls] = useState<{ items: AiCallRow[]; more: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const narrowable = row.student_ref !== null;
  useEffect(() => {
    if (!narrowable) return;
    const controller = new AbortController();
    setCalls(null);
    setError(null);
    // The read filters by student and question, not by rubric part, and pages at 50: walk a
    // few pages so a part's calls are not missed, then keep only this answer's own calls.
    const load = async (): Promise<void> => {
      const found: AiCallRow[] = [];
      let page = 1;
      let more = false;
      for (let turn = 0; turn < 5; turn += 1) {
        const answer = await fetchRead<AiCallsDoc>("/api/v1/ai-calls", controller.signal, {
          run_id: row.run_id,
          student: String(row.student_ref),
          ...(row.question_id === null ? {} : { question_id: row.question_id }),
          page: String(page),
        });
        if (controller.signal.aborted) return;
        found.push(...answer.items);
        more = answer.more;
        if (!more) break;
        page += 1;
      }
      setCalls({
        items: found.filter((call) => call.criterion_id === row.criterion_id),
        more,
      });
    };
    load().catch((failure: unknown) => {
      if (!controller.signal.aborted) {
        setError(failure instanceof Error ? failure.message : String(failure));
      }
    });
    return () => controller.abort();
  }, [row, narrowable]);

  if (!narrowable) {
    return (
      <p className="decision-step-note">
        The log cannot be narrowed to this answer, so the calls are not shown here.
      </p>
    );
  }
  if (error !== null) {
    return <p className="decision-step-note">The calls could not be read ({error}).</p>;
  }
  if (calls === null) {
    return <p className="decision-step-note">Reading the calls.</p>;
  }
  if (calls.items.length === 0) {
    return (
      <p className="decision-step-note">
        {calls.more
          ? "The calls for this answer are on a later page than this view reads."
          : "The log holds no call for this answer."}
      </p>
    );
  }
  return (
    <>
      {calls.items.map((call: AiCallRow) => (
        <div key={`${call.call_id ?? ""}-${call.attempt ?? 0}`} className="support-call">
          <p className="decision-step-note">
            {call.kind_label} · {call.model ?? "no model recorded"} ·{" "}
            <ShortTimestamp value={call.at} />
          </p>
          <p className="decision-step-name">Request</p>
          <pre className="decision-raw">{verbatim(call.request)}</pre>
          <p className="decision-step-name">Reply</p>
          <pre className="decision-raw">{verbatim(call.response)}</pre>
        </div>
      ))}
      {calls.more && (
        <p className="decision-step-note">
          More calls are in the journal than this disclosure reads.
        </p>
      )}
    </>
  );
}

/** A recorded request or reply as its own text: a string stays the string it is, anything
 * else is the journal's JSON, pretty-printed. */
function verbatim(payload: unknown): string {
  if (payload === null || payload === undefined) return "(not recorded)";
  return typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
}

/** The evidence on a paper-styled surface. No paper-image read exists for a graded answer, so
 * this is what the view can honestly show: the words the grade rests on, with a way into the
 * student's page for the whole paper. */
function PaperDialog({ row, part, onClose }: {
  row: AiDecisionRow;
  part: PartInfo | undefined;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const name = row.full_name ?? "This student";
  return (
    <Dialog title="The paper" onCancel={onClose}
      actions={(
        <>
          <Button variant="tertiary" onClick={onClose}>Close</Button>
          <Button
            variant="secondary"
            onClick={() => {
              onClose();
              navigate(`/results/students/${encodeURIComponent(row.submission_id)}`,
                { run: row.run_id });
            }}
          >
            Open {name}'s page
          </Button>
        </>
      )}>
      <p className="decision-step-note">
        {name} · {part?.heading ?? row.question_label} · {row.criterion_band}
      </p>
      <div className="paper-surface">
        {row.quotes.length === 0 ? (
          <p>No quotation was recorded for this answer.</p>
        ) : (
          row.quotes.map((quote) => (
            <blockquote key={quote} className="paper-quote">{quote}</blockquote>
          ))
        )}
      </div>
      <p className="decision-step-note">
        This view does not hold the scanned page. These are the words the grade rests on; the
        student's page lists the same evidence for the whole paper.
      </p>
    </Dialog>
  );
}

/** The band choice for one rubric part — the declared levels only, never a number (R65). */
function levelChoices(row: AiDecisionRow, part: PartInfo | undefined): string[] {
  const declared = (part?.levels ?? []).map((entry) => entry.name);
  const choices = declared.length > 0
    ? declared
    : [...row.graders.map((grader) => grader.band), row.criterion_band]
        .filter((band): band is string => band !== null && band !== "");
  return [...new Set(choices)];
}

/** One action's outcome as the dialog needs it: the API's refusal, the frozen one, or neither. */
interface ActionOutcome {
  error: string | null;
  refused: string | null;
  detail: string | null;
}

async function act(action: string, body: Record<string, unknown>): Promise<ActionOutcome> {
  try {
    const result = await performAction(action, body);
    if (result.error !== undefined && result.error !== "") {
      return { error: result.error, refused: null, detail: null };
    }
    if (result.refused === true) {
      return { error: null, refused: result.detail ?? "the console refused it", detail: null };
    }
    return { error: null, refused: null, detail: result.detail ?? null };
  } catch (failure: unknown) {
    return {
      error: failure instanceof Error ? failure.message : "the action did not go through",
      refused: null,
      detail: null,
    };
  }
}

/** Changing one answer's grade: a band selection and the reason a finalized change requires.
 * It posts the console's existing actions — `amend a finalized grade` for a settled cell and
 * `review action` for one still waiting — so there is no second write path. */
function GradeDialog({ row, part, onClose, onChanged }: {
  row: AiDecisionRow;
  part: PartInfo | undefined;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { report } = useOutcome();
  const choices = levelChoices(row, part);
  const [band, setBand] = useState(row.criterion_band);
  const [reason, setReason] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Whether the *submission's* grade is finalized decides amend vs review: a criterion can be
  // automatically final while the paper's batch has not been finalized yet.
  const [finalized, setFinalized] = useState<boolean | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setFinalized(null);
    setDetailError(null);
    fetchRead<StudentDetail>("/api/v1/results/student-detail", controller.signal, {
      run_id: row.run_id,
      submission_id: row.submission_id,
    }).then(
      (answer) => { if (!controller.signal.aborted) setFinalized(answer.state === "final"); },
      (failure: unknown) => {
        if (!controller.signal.aborted) {
          setDetailError(failure instanceof Error ? failure.message : String(failure));
        }
      },
    );
    return () => controller.abort();
  }, [row]);

  const final = finalized === true;
  // A cell no longer waiting for review cannot be changed through the review queue, and a
  // paper whose batch is not finalized cannot be amended: say so rather than post a refusal.
  const reviewable = finalized === false && row.routing === "queued";
  const ready = finalized !== null && detailError === null && (final || reviewable);
  const whyDisabled = detailError !== null
    ? "The paper's grade could not be read, so this change cannot be made safely."
    : finalized === null
      ? "Reading the paper's grade."
      : !final && !reviewable
        ? "This answer's grade is final while the paper's batch is not, so finalize the batch before changing it."
        : choices.length === 0
          ? "The rubric's levels are not available."
          : null;

  const save = async (): Promise<void> => {
    if (!ready) return;
    if (band === row.criterion_band) {
      setNote("No grade is changed — nothing to save.");
      return;
    }
    if (final && reason.trim() === "") {
      setNote("A reason is required to change a final grade — say why the grade is changing.");
      return;
    }
    setBusy(true);
    setNote(null);
    const result = final
      ? await act("amend a finalized grade", {
          run_id: row.run_id,
          submission_id: row.submission_id,
          changes: [{ criterion_id: row.criterion_id, band }],
          actor: "operator",
          reason: reason.trim(),
        })
      : reviewable
        ? await act("review action", {
            run_id: row.run_id,
            submission_id: row.submission_id,
            criterion_id: row.criterion_id,
            new_band: band,
          })
        : { error: "This answer cannot be changed until the paper's batch is finalized.",
            refused: null, detail: null };
    setBusy(false);
    const failure = result.error ?? result.refused;
    if (failure !== null) {
      setNote(`Refused: ${failure}`);
      report(textOutcome(failure, true));
      return;
    }
    // The console's own sentence, never the action's detail: that detail names the internal
    // criterion id, which teacher-facing text never shows (FR-UI-23).
    report(textOutcome(final
      ? `Final grade changed to ${band}: the reason is recorded and the original grade stays in the history.`
      : `The answer is now ${band}; the AI's confidence from before your review stays on record.`));
    onChanged();
    onClose();
  };

  return (
    <Dialog
      title="Change the grade"
      variant="form"
      busy={busy}
      onCancel={onClose}
      actions={(
        <>
          <Button variant="tertiary" disabled={busy} onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={busy || whyDisabled !== null}
            reason={whyDisabled}
            onClick={() => void save()}>
            Change the grade
          </Button>
        </>
      )}
    >
      <p className="decision-step-note">
        {row.full_name ?? "This student"} · {part?.heading ?? row.question_label}
      </p>
      <p className="decision-step-note">
        Current level: <strong>{row.criterion_band}</strong>. The AI's confidence from before
        your review stays on record.
      </p>
      {detailError !== null && (
        <p role="alert" className="decision-note-alert">
          The paper's grade could not be read ({detailError}).
        </p>
      )}
      <Field
        label="Your level"
        spec={{ kind: "choice", format: "Choose the level this answer earns from your rubric" }}
      >
        {(control: ControlProps) => (
          <select {...control} value={band} onChange={(event) => setBand(event.target.value)}>
            {choices.map((choice) => (
              <option key={choice} value={choice}>{choice}</option>
            ))}
          </select>
        )}
      </Field>
      {final && (
        <Field
          label="Reason (required)"
          spec={{
            kind: "text",
            format: "Say in a sentence why the grade is changing; it is kept with the change",
          }}
        >
          {(control: ControlProps) => (
            <textarea {...control} rows={2} value={reason}
              onChange={(event) => setReason(event.target.value)} />
          )}
        </Field>
      )}
      {!final && finalized !== null && (
        <p className="decision-step-note">
          {reviewable
            ? "This paper's grade is not final yet, so the change is recorded as a review decision."
            : "This answer is already final, but the paper's batch has not been finalized; finalize the batch before changing it."}
        </p>
      )}
      {note !== null && <p role="alert" className="decision-note-alert">{note}</p>}
    </Dialog>
  );
}

/** One decision panel: the teacher's rubric on top, then read → each grader → decision → the
 * teacher's action, each with its confidence; raw material behind "For support". */
function DecisionPanel({ row, part, onChanged }: {
  row: AiDecisionRow;
  part: PartInfo | undefined;
  onChanged: () => void;
}) {
  const [paperOpen, setPaperOpen] = useState(false);
  const [gradeOpen, setGradeOpen] = useState(false);
  const [showSupport, setShowSupport] = useState(false);
  const level = row.criterion_band;
  const descriptor = part?.levels.find((entry) => entry.name === level)?.descriptor ?? "";
  const status = statusOf(row);
  const name = row.full_name ?? "This student";

  if (row.hidden_until_blind === true) {
    return (
      <div className="decision-panel" aria-label="The decision">
        <header className="decision-panel-head">
          <span className="decision-panel-student">{name}</span>
          <span className="decision-panel-question">{part?.heading ?? row.question_label}</span>
        </header>
        <p className="decision-rubric">Held back until you mark your sample or skip it.</p>
        <p className="decision-step-note">
          This answer is part of the blind sample, so its level, votes and confidence stay
          hidden until the sample is settled.
        </p>
      </div>
    );
  }

  return (
    <div className="decision-panel" aria-label="The decision">
      <header className="decision-panel-head">
        <span className="decision-panel-student">{name}</span>
        <span className="decision-panel-question">{part?.heading ?? row.question_label}</span>
        <StatusPill tone={status.tone} label={status.label} size="sm" />
      </header>

      <p className="decision-rubric" data-field="logs.panel.rubric">
        Your rubric, <strong>{level}</strong>
        {descriptor !== "" && <span>: {descriptor}</span>}
      </p>

      <div className="decision-final">
        <ConfidenceMeter value={row.confidence} band={row.confidence_band}
          label="Final confidence" />
        {row.teacher_action === "accepted" && (
          <span className="decision-confirmed">Confirmed by you</span>
        )}
      </div>
      <p className="decision-basis">Based on: {basedOnLine(row.confidence_basis)}</p>

      <ol className="decision-steps">
        <li className="decision-step">
          <span className="decision-step-name">Read the answer</span>
          <ConfidenceText value={row.confidence_basis?.reading_confidence ?? null}
            className="decision-step-value" />
          <span className="decision-step-note">
            {plural(row.quotes.length, "quote")} from the paper.
          </span>
        </li>
        {row.graders.map((grader) => (
          <li key={grader.grader} className="decision-step">
            <span className="decision-step-name">
              {grader.source === "jev" ? "Decision model" : grader.grader} — {grader.band ?? "no level"}
            </span>
            <ConfidenceText value={grader.confidence} className="decision-step-value" />
            <span className="decision-step-note">
              {grader.source === "jev"
                ? "Decided it alone at its gate."
                : "One of the AI graders' votes."}
            </span>
          </li>
        ))}
        <li className="decision-step">
          <span className="decision-final-head">
            <span className="decision-step-name">Decision — {level}</span>
            <ConfidenceMeter value={row.confidence} band={row.confidence_band}
              label="Final confidence" className="decision-step-meter" />
          </span>
          <span className="decision-step-note">{decisionNote(row)}</span>
        </li>
        <li className="decision-step">
          <span className="decision-step-name">Your action</span>
          {row.teacher_action === null ? (
            row.state === "final" && row.routing !== "queued"
              ? (
                <span className="decision-step-value">
                  No action was needed — the grade met the auto-accept threshold.
                </span>
              )
              : <StatusPill tone="warning" label="Waiting for you" size="sm" />
          ) : (
            <>
              <span className="decision-step-value">
                {row.teacher_action === "changed" ? "Changed" : "Accepted"}
                {row.teacher_name !== null && row.teacher_name !== "" ? ` by ${row.teacher_name}` : ""}
              </span>
              <ShortTimestamp value={row.teacher_action_at} className="decision-step-note" />
              <span className="decision-step-note">
                The AI's figure before your review:{" "}
                <ConfidenceText value={row.confidence_before_review} />
              </span>
            </>
          )}
        </li>
      </ol>

      <details className="decision-support" open={showSupport}
        onToggle={(event) => setShowSupport(event.currentTarget.open)}>
        <summary>For support</summary>
        <p className="decision-step-note">
          A technical record of this answer, then the exact AI requests and replies. They may
          contain the student&apos;s work.
        </p>
        <pre className="decision-raw">{JSON.stringify(supportRecord(row), null, 2)}</pre>
        {showSupport && <SupportCalls row={row} />}
      </details>

      <div className="decision-panel-actions">
        <button type="button" className="button" onClick={() => setPaperOpen(true)}>
          Open the paper
        </button>
        <button type="button" className="button button-primary" onClick={() => setGradeOpen(true)}>
          Change the grade
        </button>
      </div>

      {paperOpen && <PaperDialog row={row} part={part} onClose={() => setPaperOpen(false)} />}
      {gradeOpen && (
        <GradeDialog row={row} part={part} onClose={() => setGradeOpen(false)}
          onChanged={onChanged} />
      )}
    </div>
  );
}

/** One answer row of the grouped list. Its accessible name carries the student and question
 * (`FR-UI-101`'s ANSWER_NAME shape), and its final and grader levels carry the census hooks. */
function AnswerRow({ row, part, index, selected, onSelect, terms }: {
  row: AiDecisionRow;
  part: PartInfo | undefined;
  index: number;
  selected: boolean;
  onSelect: () => void;
  terms: string[];
}) {
  const status = statusOf(row);
  const quote = row.quotes[0] ?? "";
  if (row.hidden_until_blind === true) {
    // FR-CONSOLE-89: a drawn answer keeps its place but says nothing about the grade.
    return (
      <button
        id={`decision-row-${index}`}
        type="button"
        role="option"
        aria-selected={selected}
        aria-label={`${row.full_name ?? "This student"} · ${row.question_label}`}
        className={`decision-row${selected ? " decision-row-selected" : ""}`}
        onClick={onSelect}
        tabIndex={-1}
      >
        <span className="decision-row-who" data-field="logs.row.student">
          <span className="decision-student">{row.full_name ?? "This student"}</span>
          <span className="decision-quote decision-muted">
            Held back until you mark the sample.
          </span>
        </span>
      </button>
    );
  }
  return (
    <button
      id={`decision-row-${index}`}
      type="button"
      role="option"
      aria-selected={selected}
      aria-label={`${row.full_name ?? "This student"} · ${row.question_label}`}
      className={`decision-row${selected ? " decision-row-selected" : ""}`}
      onClick={onSelect}
      tabIndex={-1}
    >
      <span className="decision-row-who" data-field="logs.row.student">
        <span className="decision-student">{row.full_name ?? "This student"}</span>
        <span className="decision-quote" data-field="logs.row.quote">
          {quote === ""
            ? <span className="decision-muted">No quotation recorded.</span>
            : <Highlighted text={quote} terms={terms} />}
        </span>
      </span>
      <span className="decision-graders">
        {row.graders.map((grader) => (
          <span key={grader.grader} className="decision-grader"
            data-grader={grader.grader} data-grader-level={grader.band ?? ""}>
            <span className="decision-grader-name">
              {grader.source === "jev" ? "Decision" : grader.grader}
            </span>
            <span className="decision-grader-band">{grader.band ?? "no level"}</span>
            <ConfidenceText value={grader.confidence} />
          </span>
        ))}
      </span>
      <span className="decision-final-cell" data-final-level={row.criterion_band}
        title={`Based on: ${basedOnLine(row.confidence_basis)}`}>
        <LevelChip level={row.criterion_band} part={part} />
        <ConfidenceMeter value={row.confidence} band={row.confidence_band}
          label="Final confidence" className="decision-meter" />
      </span>
      <span className="decision-status">
        <StatusPill tone={status.tone} label={status.label} size="sm" />
      </span>
    </button>
  );
}

/** The legend: one entry per outcome the map draws, each with a word (never colour alone). */
function Legend() {
  return (
    <div className="overview-legend" aria-label="What the colours mean">
      <span className="overview-legend-item">
        <span className="overview-square overview-square-agreed" aria-hidden="true" /> Agreed
      </span>
      <span className="overview-legend-item">
        <span className="overview-square overview-square-disagreed" aria-hidden="true" /> Disagreed
      </span>
      <span className="overview-legend-item">
        <ConfidenceSwatch band="low" label="Low confidence" /> Low confidence
      </span>
      <span className="overview-legend-item">
        <span className="overview-square overview-square-changed" aria-hidden="true" /> Changed by you
      </span>
      <span className="overview-legend-item">
        <span className="overview-square overview-square-not_final" aria-hidden="true" /> Not final
      </span>
      <span className="overview-legend-item">
        <span className="overview-square overview-square-match" aria-hidden="true" /> Matches your search
      </span>
    </div>
  );
}

interface MapCriterion {
  /** `version\u0000criterion` — a rubric part is version-scoped. */
  key: string;
  versionId: string;
  criterionId: string;
  short: string;
}

/** The whole-scope map (rubric part × student), windowed by column so a 10,000-answer scope
 * renders only the columns in view (NFR-UI-12). Clicking a square goes to that answer. */
function OverviewMap({ doc, rubric, versionId, width, onPick }: {
  doc: AiDecisionsDoc;
  rubric: RubricInfo;
  versionId: string | null | undefined;
  /** The window width: a resize re-measures the column window (MAJOR: phone → desktop). */
  width: number;
  onPick: (cell: AiDecisionMapCell) => void;
}) {
  const scroll = useRef<HTMLDivElement | null>(null);
  const [start, setStart] = useState(0);
  const [columns, setColumns] = useState(64);

  const students = useMemo(() => {
    const seen = new Map<string, { runId: string; submissionId: string; name: string }>();
    for (const cell of doc.map) {
      const key = `${cell.run_id}\u0000${cell.submission_id}`;
      if (!seen.has(key)) {
        seen.set(key, {
          runId: cell.run_id,
          submissionId: cell.submission_id,
          name: cell.full_name ?? "This student",
        });
      }
    }
    return [...seen.values()].sort((left, right) => left.name.localeCompare(right.name));
  }, [doc.map]);

  const cells = useMemo(() => {
    const lookup = new Map<string, AiDecisionMapCell>();
    for (const cell of doc.map) lookup.set(mapKey(cell), cell);
    return lookup;
  }, [doc.map]);

  const criteria = useMemo(() => {
    const seen = new Map<string, MapCriterion>();
    for (const cell of doc.map) {
      const key = groupKey(cell.package_version_id, cell.criterion_id);
      if (seen.has(key)) continue;
      const part = cell.package_version_id === versionId
        ? rubric.parts.get(cell.criterion_id)
        : undefined;
      seen.set(key, {
        key,
        versionId: cell.package_version_id ?? "",
        criterionId: cell.criterion_id,
        short: part?.short ?? cell.question_label ?? "Rubric part",
      });
    }
    const known = rubric.order
      .map((criterion) => groupKey(versionId, criterion))
      .filter((key) => seen.has(key));
    const unknown = [...seen.keys()].filter((key) => !known.includes(key)).sort();
    return [...known, ...unknown]
      .map((key) => seen.get(key))
      .filter((entry): entry is MapCriterion => entry !== undefined);
  }, [doc.map, rubric, versionId]);

  useLayoutEffect(() => {
    const node = scroll.current;
    if (node !== null) setColumns(Math.max(16, Math.ceil(node.clientWidth / MAP_CELL)));
  }, [students.length, width]);

  if (doc.map.length === 0) {
    return <p className="decision-muted">No answers in this scope yet.</p>;
  }
  const end = Math.min(students.length, start + columns + 16);
  const first = students[0]?.name ?? "";
  const last = students[students.length - 1]?.name ?? "";
  const anyMatch = doc.map.some((cell) => cell.match);

  return (
    <div className="overview-map">
      <div className="overview-legend-row">
        <p className="overview-caption">
          Students A → Z · {first}{students.length > 1 ? ` to ${last}` : ""}
          {" · "}{plural(students.length, "student")} × {plural(criteria.length, "rubric part")}
        </p>
        <Legend />
      </div>
      <div className="overview-map-body">
        <div className="overview-labels" aria-hidden="true">
          {criteria.map((criterion) => (
            <span key={criterion.key} className="overview-label" title={criterion.short}>
              {criterion.short}
            </span>
          ))}
        </div>
        <div
          className="overview-scroll"
          ref={scroll}
          onScroll={(event) => {
            const node = event.currentTarget;
            const next = Math.max(0, Math.floor(node.scrollLeft / MAP_CELL) - 8);
            if (next !== start) setStart(next);
          }}
        >
          <div
            className="overview-canvas"
            style={{
              height: `${criteria.length * MAP_ROW}px`,
              width: `${students.length * MAP_CELL}px`,
            }}
          >
            {criteria.map((criterion, row) => (
              <div key={criterion.key} className="overview-map-row"
                style={{ top: `${row * MAP_ROW}px` }}>
                {students.slice(start, end).map((student, offset) => {
                  const cell = cells.get(
                    `${student.runId}\u0000${criterion.versionId}\u0000`
                    + `${student.submissionId}\u0000${criterion.criterionId}`,
                  );
                  const outcome = cell !== undefined && OUTCOME_CLASSES.has(cell.outcome_code)
                    ? cell.outcome_code
                    : "hidden";
                  const column = start + offset;
                  const name = `${student.name} · ${criterion.short}`;
                  const className = `overview-square overview-square-${outcome}`
                    + (cell?.match === true ? " overview-square-match" : "");
                  if (cell === undefined || !OUTCOME_CLASSES.has(cell.outcome_code)) {
                    // No answer at this student × part (across a term's versions), or a
                    // held-back one: an empty mark, never a control that could reveal it.
                    return (
                      <span
                        key={`${student.runId}:${student.submissionId}:${criterion.key}`}
                        className={`overview-square overview-square-${
                          cell === undefined ? "missing" : "hidden"}`}
                        style={{ left: `${column * MAP_CELL}px` }}
                        aria-hidden="true"
                      />
                    );
                  }
                  return (
                    <button
                      key={`${student.runId}:${student.submissionId}:${criterion.key}`}
                      type="button"
                      className="overview-square-button"
                      style={{ left: `${column * MAP_CELL}px` }}
                      aria-label={name}
                      title={name}
                      onClick={() => onPick(cell)}
                    >
                      {outcome === "low"
                        ? <ConfidenceSwatch band="low" label={`${name}, low confidence`}
                            className={className} />
                        : <span className={className} aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      </div>
      {anyMatch && (
        <p className="overview-caption">Squares with a dark outline match your search.</p>
      )}
    </div>
  );
}

/** The default scope, from the address when a deep link names one. */
function initial(params: URLSearchParams | undefined, key: string, fallback: string): string {
  const value = params?.get(key);
  return value === null || value === undefined ? fallback : value;
}

/** The window width, so the list's row heights and the map's column window follow a resize
 * (a phone-width first paint must not leave a desktop-width map unrendered, and vice versa). */
function useWindowWidth(): number {
  const [width, setWidth] = useState(() => (
    typeof window === "undefined" ? 1280 : window.innerWidth
  ));
  useEffect(() => {
    const onResize = (): void => setWidth(window.innerWidth);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  return width;
}

export function AiDecisions({ runId, params }: {
  runId: string | null;
  params?: URLSearchParams;
}) {
  const [scope, setScope] = useState(() => initial(params, "scope", "run"));
  const [query, setQuery] = useState(() => initial(params, "q", ""));
  const [debounced, setDebounced] = useState(() => initial(params, "q", "").trim());
  const [lens, setLens] = useState(() => initial(params, "lens", ""));
  const [criterion, setCriterion] = useState("");
  const list = useRef<HTMLDivElement | null>(null);
  const panel = useRef<HTMLDivElement | null>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [viewport, setViewport] = useState(ROW_HEIGHT * 8);
  const state = useDecisions(runId, scope, debounced, lens, criterion);
  const width = useWindowWidth();
  const narrow = width < 768;
  // The exact test version the run graded — not the package's newest published version.
  const versionId = state.doc?.package_version_id ?? null;
  const rubricRead = useScreenRead<TestRubricsDoc>(
    versionId === null ? null : "/api/v1/packages/test",
    versionId === null ? undefined : { package_version: versionId },
  );
  const rubric = useMemo(() => rubricInfo(rubricRead.data), [rubricRead.data]);

  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [pendingKey, setPendingKey] = useState<string | null>(null);
  const [pendingStep, setPendingStep] = useState(0);
  // A map click pages toward its target, but a key that can never appear must not walk the
  // whole term; five pages is enough to find a name-and-part target on this read.
  const pendingLoads = useRef(0);
  useEffect(() => { pendingLoads.current = 0; }, [pendingKey]);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  // A fresh query starts at the top of its own list. A map click's pending selection is
  // consumed by the selection effect below, so it is not cleared here.
  useEffect(() => {
    setSelectedKey(null);
    setScrollTop(0);
    if (list.current !== null) list.current.scrollTop = 0;
  }, [debounced, scope, lens, criterion, runId]);

  // A selection survives a page append; an empty or changed list selects its first row.
  useEffect(() => {
    if (state.rows.length === 0) {
      setSelectedKey(null);
      return;
    }
    if (pendingKey !== null) {
      if (state.rows.some((row) => rowKey(row) === pendingKey)) {
        setSelectedKey(pendingKey);
        setPendingKey(null);
        return;
      }
      // The map's target can sit beyond the first page (repeated runs, shared names): walk
      // the next pages until it lands, or the read has no more.
      if (state.cursor !== null && !state.loadingMore && pendingLoads.current < 5) {
        pendingLoads.current += 1;
        state.loadMore();
      }
    }
    if (selectedKey === null || !state.rows.some((row) => rowKey(row) === selectedKey)) {
      const firstRow = state.rows[0];
      setSelectedKey(firstRow === undefined ? null : rowKey(firstRow));
    }
  }, [state.rows, state.cursor, state.loadingMore, state.loadMore, pendingKey, selectedKey]);

  useLayoutEffect(() => {
    const node = list.current;
    if (node !== null) setViewport(node.clientHeight > 0 ? node.clientHeight : ROW_HEIGHT * 8);
  }, []);

  const items = useMemo(
    () => groupedItems(state.rows, rubric, versionId, narrow),
    [state.rows, rubric, versionId, narrow],
  );
  /** The rows in the order the screen draws them (rubric order, then other versions). J/K
   * follow what the teacher sees, not the server's criterion-id order. */
  const orderedRows = useMemo(
    () => items
      .filter((item) => item.kind === "row" && item.row !== undefined)
      .map((item) => item.row as AiDecisionRow),
    [items],
  );
  const offsets = useMemo(() => {
    let top = 0;
    return items.map((item) => {
      const entry = { top, height: item.height };
      top += item.height;
      return entry;
    });
  }, [items]);
  const totalHeight = offsets.length === 0
    ? 0
    : (offsets[offsets.length - 1]?.top ?? 0) + (offsets[offsets.length - 1]?.height ?? 0);
  // Virtualise only when the list is actually long. A page-sized scope (the default page is
  // 100 answers) renders whole, so a census or a screen reader sees every answer without
  // scrolling; at a term's 10,000 answers the windowed path below still applies.
  const windowed = items.length > 200;
  const firstIndex = windowed ? itemAt(offsets, scrollTop) : 0;
  const lastIndex = windowed
    ? Math.min(items.length, itemAt(offsets, scrollTop + viewport) + OVERSCAN + 1)
    : items.length;
  const visible = items.slice(firstIndex, lastIndex);

  const selectedRow = orderedRows.find((row) => rowKey(row) === selectedKey)
    ?? orderedRows[0] ?? null;
  const selectedPart = selectedRow === null
    || selectedRow.package_version_id !== versionId
    ? undefined
    : rubric.parts.get(selectedRow.criterion_id);
  const terms = highlightTerms(state.doc?.interpretation ?? []);

  const scrollToKey = useCallback((key: string) => {
    const index = items.findIndex((item) => item.kind === "row" && item.row !== undefined
      && rowKey(item.row) === key);
    if (index < 0) return;
    const offset = offsets[index];
    const node = list.current;
    if (offset === undefined || node === null) return;
    if (offset.top < node.scrollTop) node.scrollTop = offset.top;
    else if (offset.top + offset.height > node.scrollTop + node.clientHeight) {
      node.scrollTop = offset.top + offset.height - node.clientHeight;
    }
  }, [items, offsets]);

  const move = useCallback((step: number) => {
    if (orderedRows.length === 0) return;
    const current = orderedRows.findIndex((row) => rowKey(row) === selectedKey);
    const next = (current < 0 ? 0 : current) + step;
    if (next >= orderedRows.length) {
      // At the last loaded row: fetch the next page and continue from there, so keyboard
      // traversal reaches every answer even when the list is too short to scroll.
      if (state.cursor !== null) {
        state.loadMore();
        setPendingStep(step > 0 ? 1 : step);
      }
      return;
    }
    const row = orderedRows[Math.max(0, next)];
    if (row === undefined) return;
    const key = rowKey(row);
    setSelectedKey(key);
    scrollToKey(key);
  }, [orderedRows, selectedKey, scrollToKey, state.cursor, state.loadMore]);

  // A J/K press that reached the loaded end continues once the next page has appended.
  useEffect(() => {
    if (pendingStep !== 0 && state.rows.length > 0) {
      const step = pendingStep;
      setPendingStep(0);
      move(step);
    }
    // Only the page landing (or a new request) should consume the pending step.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.rows.length, pendingStep]);

  const onListKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
    if (event.key === "j" || event.key === "J") {
      event.preventDefault();
      move(1);
    } else if (event.key === "k" || event.key === "K") {
      event.preventDefault();
      move(-1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      panel.current?.focus();
    }
  };

  const removeChip = (index: number): void => {
    const remaining = (state.doc?.interpretation ?? []).filter((_chip, at) => at !== index);
    const next = chipsToQuery(remaining);
    setPendingKey(null);
    setCriterion("");
    setQuery(next);
    setDebounced(next);
  };

  const criterionPart = criterion === ""
    ? undefined
    : [...rubric.parts.values()].find((part) => part.criterionId === criterion);

  if (runId === null) {
    return <p>Choose a grading run from the switcher above — the answers read the run in focus.</p>;
  }

  return (
    <section className="logs-decisions" aria-label="AI decisions" data-field="logs.ai_decisions">
      <p className="decisions-subtitle">
        Every decision the AI graders made on your papers: the level from your rubric, the
        evidence, and who agreed.
      </p>

      <div className="decisions-scope">
        <SegmentedControl
          label="Which answers"
          options={[
            { value: "run", label: "This run" },
            { value: "test", label: "This test" },
            { value: "term", label: "This term" },
          ]}
          value={scope}
          onChange={(value) => {
            setPendingKey(null);
            setCriterion("");
            setScope(value);
          }}
        />
        <p className="decisions-size" data-field="logs.dataset_size">
          {(state.doc?.total ?? 0) === (state.doc?.scope_total ?? 0)
            ? `${plural(state.doc?.scope_total ?? 0, "answer")} in this scope.`
            : `${plural(state.doc?.total ?? 0, "answer")} of ${plural(state.doc?.scope_total ?? 0, "answer")} match.`}
        </p>
      </div>

      <form className="decisions-search" role="search"
        onSubmit={(event) => { event.preventDefault(); setDebounced(query.trim()); }}>
        <label htmlFor="decisions-search-box">Search the answers</label>
        <span className="decisions-search-field">
          <Search size={16} aria-hidden="true" />
          <input
            id="decisions-search-box"
            type="search"
            value={query}
            placeholder="e.g. Q3 answers where the graders disagreed"
            aria-describedby="decisions-search-format"
            onChange={(event) => {
              setPendingKey(null);
              setCriterion("");
              setQuery(event.target.value);
            }}
          />
        </span>
        <p id="decisions-search-format" className="decisions-search-format">
          Ask in your own words: a question, a student, a level, or “graders disagreed”. Your
          words come back as chips below.
        </p>
      </form>

      {((state.doc?.interpretation.length ?? 0) > 0 || criterion !== "") && (
        <div className="decisions-chips" role="group" aria-label="We searched for">
          {(state.doc?.interpretation.length ?? 0) > 0 && (
            <span className="decisions-chips-lead">We searched for:</span>
          )}
          {state.doc?.interpretation.map((chip, index) => (
            <span key={`${chip.kind}:${chip.value}:${index}`}
              className={`decision-chip${chip.kind === "text" ? " decision-chip-text" : ""}`}>
              <span>{chipLabel(chip)}</span>
              <IconButton label={`Remove ${chipLabel(chip)}`} onClick={() => removeChip(index)}>
                <X size={12} aria-hidden="true" />
              </IconButton>
            </span>
          ))}
          {criterion !== "" && (
            <span className="decision-chip">
              <span>Rubric part: {criterionPart?.short ?? "this part"}</span>
              <IconButton label="Remove the rubric part filter" onClick={() => setCriterion("")}>
                <X size={12} aria-hidden="true" />
              </IconButton>
            </span>
          )}
        </div>
      )}

      <div className="decisions-lenses" role="group" aria-label="One-click views">
        {LENSES.map((entry) => (
          <Button
            key={entry.id}
            variant={lens === entry.id ? "primary" : "secondary"}
            size="sm"
            aria-pressed={lens === entry.id}
            onClick={() => {
              // The badge was counted under the current rubric-part filter, so the lens must
              // open under that same filter: badges and rows stay the same set.
              setPendingKey(null);
              setLens((current) => (current === entry.id ? "" : entry.id));
            }}
          >
            {entry.label} <span className="tab-count">{state.doc?.lens_counts[entry.id] ?? 0}</span>
          </Button>
        ))}
      </div>

      {state.error !== null && (
        <p role="alert" className="screen-alert">
          The answers could not be read ({state.error}).{" "}
          <button type="button" className="button" onClick={state.retry}>Retry</button>
        </p>
      )}

      <Card title="The whole run at a glance">
        <p className="decisions-note">
          One square per student and rubric part. Click a square to open that answer.
        </p>
        {state.doc === null
          ? <p className="decision-muted">{state.loading ? "Reading." : "No answers to map yet."}</p>
          : (
            <OverviewMap doc={state.doc} rubric={rubric} versionId={versionId} width={width}
              onPick={(cell) => {
                // Narrow the read to exactly this answer (the student's name plus the rubric
                // part), so the target is on page 1 whatever its position in the full list.
                setLens("");
                setCriterion(cell.criterion_id);
                const name = cell.full_name ?? "";
                if (name !== "") {
                  setQuery(name);
                  setDebounced(name);
                }
                setPendingKey(
                  `${cell.run_id}\u0000${cell.submission_id}\u0000${cell.criterion_id}`,
                );
              }} />
          )}
        {(state.doc?.unreadable_runs ?? 0) > 0 && (
          <p className="decisions-note">
            {plural(state.doc?.unreadable_runs ?? 0, "run")} in this scope could not be read and
            is left out of these totals.
          </p>
        )}
      </Card>

      <div className="decisions-layout">
        <Card
          title={state.doc === null ? "Answers" : `Showing ${plural(state.doc.total, "answer")}`}
          className="decisions-list-card"
        >
          {state.loading && state.rows.length === 0 ? (
            <p className="decision-muted">Reading.</p>
          ) : state.rows.length === 0 ? (
            <p className="decision-muted">
              {state.doc === null ? "No answers yet." : "No answer matches this view."}
            </p>
          ) : (
            <>
              <div
                className="decision-list"
                role="listbox"
                aria-label="The answers"
                aria-activedescendant={selectedRow === null ? undefined
                  : `decision-row-${state.rows.findIndex((row) => rowKey(row) === rowKey(selectedRow))}`}
                tabIndex={0}
                ref={list}
                onKeyDown={onListKeyDown}
                onScroll={(event) => {
                  const node = event.currentTarget;
                  setScrollTop(node.scrollTop);
                  // Read the live scroll position, not the previous render's window: one jump
                  // to the bottom must still ask for the next page.
                  const reach = itemAt(offsets, node.scrollTop + node.clientHeight);
                  if (state.cursor !== null && !state.loadingMore
                      && reach >= items.length - 2 && items.length > 0) {
                    state.loadMore();
                  }
                }}
              >
                <div className="decision-list-spacer" style={{ height: `${totalHeight}px` }}>
                  {visible.map((item, localIndex) => {
                    const offset = offsets[firstIndex + localIndex];
                    if (item.kind === "group") {
                      return (
                        <div key={item.key} className="decision-group"
                          style={{ top: `${offset?.top ?? 0}px`, height: `${GROUP_HEIGHT}px` }}>
                          <span className="decision-group-name">
                            {item.part?.heading ?? item.question ?? "Rubric part"}
                          </span>
                          <span className="decision-group-count">
                            {plural(item.count ?? 0, "answer")}
                          </span>
                        </div>
                      );
                    }
                    const row = item.row;
                    if (row === undefined) return null;
                    return (
                      <div key={item.key} className="decision-row-wrap"
                        style={{ top: `${offset?.top ?? 0}px`, height: `${item.height}px` }}>
                        <AnswerRow
                          row={row}
                          part={item.part}
                          index={item.rowIndex ?? 0}
                          selected={selectedRow !== null && rowKey(row) === rowKey(selectedRow)}
                          onSelect={() => setSelectedKey(rowKey(row))}
                          terms={terms}
                        />
                      </div>
                    );
                  })}
                </div>
              </div>
              <div className="decision-list-foot">
                <span className="decision-muted">
                  Showing {plural(state.rows.length, "answer")} of {state.doc?.total ?? 0}.
                </span>
                <span className="decision-keys">
                  <kbd>J</kbd>/<kbd>K</kbd> next / previous · <kbd>Enter</kbd> opens the panel
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={state.cursor === null || state.loadingMore}
                  reason={state.cursor === null
                    ? "Every answer in this view is already shown."
                    : null}
                  onClick={state.loadMore}
                >
                  Load more
                </Button>
              </div>
            </>
          )}
        </Card>

        <div className="decisions-panel-slot" ref={panel} tabIndex={-1}>
          {selectedRow === null ? (
            <p className="decision-muted">Choose an answer to see its decision.</p>
          ) : (
            <DecisionPanel row={selectedRow} part={selectedPart} onChanged={state.retry} />
          )}
        </div>
      </div>
    </section>
  );
}
