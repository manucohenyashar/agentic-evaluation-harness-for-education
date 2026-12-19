import { useEffect, useRef, useState } from "react";
import {
  fetchAuthoringDraft,
  fetchJob,
  fetchJobs,
  performAction,
  previewDocuments,
  previewSourcePage,
  type ActionResult,
  type AuthoringDraftDoc,
  type DraftPlaceholder,
  type JobRecord,
  type PreviewBlockDoc,
  type PreviewCellDoc,
  type PreviewDocument,
} from "../api";
import { ConfirmDialog, useActionState, type PendingAction } from "../components/Confirm";
import { Field, FormatLine, formatIdFor } from "../components/Field";
import { Screen } from "../components/Screen";
import { useNavigate } from "../navigate";
import { durationLabel, missingPiecesLabel, packageName, placeholderLocationLabel } from "../wizard/vocabulary";
import { plural } from "../components/ui/format";
import { Button, Disclosure, FileDropzone, SegmentedProgress, type Segment } from "../components/ui";
import "../styles/screens/author.css";

/**
 * The authoring screen (FR-UI-11): the teacher's documents go in here, the preview says
 * what the console understood before anything is written, and making the draft runs as a
 * job whose progress, tries and cancel stay on this page (ADR-47's poll cadence). The
 * document bytes themselves travel only inside the one POST read's body and the action's
 * body — never in a URL or a query string (`CT-CONSOLE-34`) — and nothing about them is
 * kept in the browser across a reload (`CT-UI-07`): a reload mid-drafting re-attaches to
 * the job the server still owns.
 */

type Phase = "loading" | "upload" | "drafting" | "report";

/** One picked file, from the picker or a drop, as this session holds it. `reading` and
 * `ready` are both "Reading" on the screen: the bytes are in flight, or they are read
 * and the preview has not answered yet — a file says Understood only once the preview
 * read it (FR-UI-11's per-file status). `selectionId` is the file's correlation token
 * (FR-CONSOLE-101): the preview and the page read echo it, so every answer binds to the
 * file it was asked for, never to a name or a position alone. */
interface PickedFile {
  key: string;
  name: string;
  size: number;
  /** The file's content, base64 — read client-side, sent only in a request body. */
  base64: string | null;
  selectionId: string;
  status: "reading" | "ready" | "understood" | "refused";
  refusal: { detail: string; next_action: string } | null;
}

/** The next number a fresh selection id draws from: one token per picked file, never
 * reused, so two files can never share one answer. */
let selectionSerial = 0;

/** A fresh selection id: short, unique per pick, and never a file name or content. */
function newSelectionId(): string {
  selectionSerial += 1;
  const random = globalThis.crypto?.randomUUID?.();
  return `sel-${selectionSerial}-${(random ?? String(Math.random()).slice(2)).slice(0, 8)}`;
}

/** The draft read's own refusal wording for an over-ceiling file (`CT-CONSOLE-36`), with
 * the limit formatted the way the server formats it — the same sentence, not a copy of
 * the number in the bundle. */
function sizeRefusal(ceilingBytes: number): { detail: string; next_action: string } {
  const mb = ceilingBytes / (1024 * 1024);
  return {
    detail: `That file is larger than the ${String(Number(mb.toFixed(2)))} MB limit for one document.`,
    next_action: "Split the document or export fewer pages, then upload it again.",
  };
}

/** One file's per-file status line: Reading while its bytes or its preview are in
 * flight, Understood once the preview read it, Refused with its reason and next step
 * (`CT-CONSOLE-33`) — a refused file never touches the others. */
function FileStatus({ file }: { file: PickedFile }) {
  if (file.status === "refused" && file.refusal !== null) {
    return (
      <span className="upload-state upload-state-refused">
        Refused — {file.refusal.detail} {file.refusal.next_action}
      </span>
    );
  }
  if (file.status === "understood") {
    return <span className="upload-state upload-state-ok">Understood</span>;
  }
  return <span className="upload-state upload-state-reading">Reading…</span>;
}

/** The teacher's words for a construct the typed preview marks but does not show. The
 * read names it with a code; this is that code in plain words. */
const CONSTRUCT_WORDS: Record<string, string> = {
  text_box: "a text box",
  equation: "an equation",
  chart: "a chart",
  diagram: "a diagram",
  shape: "a shape",
  embedded_object: "an embedded object",
  embedded_document: "an embedded file",
  tracked_deletion: "a tracked deletion",
  footnote: "a footnote",
  endnote: "an endnote",
  comment: "a comment",
  symbol: "a symbol",
  ruby: "pronunciation text",
  page_break: "a page break",
  section_break: "a section break",
  merged_cell_content: "merged-cell content",
  cell_span: "a cell that spans others",
  other: "something the read cannot show",
};

/** Where a physical page is known, the read-back names it once, on its own line above the
 * page's text; where the format has no pages (a Word or text file), no page is named — the
 * read is not the printed layout and is never dressed up as one (FR-UI-59). */
function PageLine({ page }: { page: number | null | undefined }) {
  return page === null || page === undefined ? null : <p className="preview-page">Page {page}</p>;
}

/** Whether `blocks[index]` is the first block of a new page. */
function startsPage(blocks: Array<{ page?: number | null }>, index: number): boolean {
  return index === 0 || blocks[index]?.page !== blocks[index - 1]?.page;
}

/** One table cell's content: the cell's text, or the typed content it holds (a cell with
 * paragraphs and lists of its own), each rendered with its own semantics. */
function TableCell({ cell }: { cell: PreviewCellDoc }) {
  return (
    <td
      rowSpan={cell.row_span !== undefined && cell.row_span > 1 ? cell.row_span : undefined}
      colSpan={cell.col_span !== undefined && cell.col_span > 1 ? cell.col_span : undefined}
    >
      {cell.blocks !== undefined && cell.blocks.length > 0
        ? <BlockSequence blocks={cell.blocks} />
        : cell.text}
    </td>
  );
}

/** One table block as a real table: every cell at its own grid position with its spans
 * intact. A position another cell covers has no cell here, and a row opened past an
 * empty leading run (`gridBefore`) carries no filler of its own — the cell's own
 * `column` says where it sits, so the gaps are drawn as empty cells and the grid reads
 * back as the grid it was. */
function PreviewTable({ block }: { block: PreviewBlockDoc }) {
  return (
    <table className="preview-table">
      <tbody>
        {(block.rows ?? []).map((row, rowIndex) => {
          let nextColumn = 0;
          return (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) => {
                const filler = [];
                while (nextColumn < cell.column) {
                  filler.push(<td key={`gap-${cellIndex}-${filler.length}`} />);
                  nextColumn += 1;
                }
                nextColumn = cell.column +
                  (cell.col_span !== undefined ? cell.col_span : 1);
                return [
                  ...filler,
                  <TableCell key={cell.column} cell={cell} />,
                ];
              })}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** One list item in a reconstructed list tree: the block and the items nested under it. */
interface ListNode {
  block: PreviewBlockDoc;
  children: ListNode[];
}

/** Consecutive list-item blocks with the same numbering, as one list. */
interface ListGroup {
  ordered: boolean;
  items: Array<{ level: number | null; block: PreviewBlockDoc }>;
}

/** The run's items as a nesting tree: an item's `level` is its 1-based depth (a
 * plain-text list's items carry none, so they take the run's own depth), a deeper run
 * nests under the item above it, and a shallower one closes what it can no longer belong
 * to. */
function listTree(items: ListGroup["items"]): ListNode[] {
  const base = Math.min(...items.map((item) => item.level ?? 1));
  const roots: ListNode[] = [];
  const open: Array<{ level: number; node: ListNode }> = [];
  for (const item of items) {
    const level = item.level ?? base;
    const node: ListNode = { block: item.block, children: [] };
    for (;;) {
      const top = open[open.length - 1] as { level: number; node: ListNode } | undefined;
      if (top === undefined || level > top.level) break;
      open.pop();
    }
    const parent = open[open.length - 1] as { level: number; node: ListNode } | undefined;
    if (parent === undefined) {
      roots.push(node);
    } else {
      parent.node.children.push(node);
    }
    open.push({ level, node });
  }
  return roots;
}

/** One list — numbered or not — as nested lists: the run's own items as list items, the
 * deeper runs as lists inside them. A list item is a list item again, never a paragraph
 * with a bullet drawn beside it. */
function PreviewList({ nodes, ordered }: { nodes: ListNode[]; ordered: boolean }) {
  const Tag = ordered ? "ol" : "ul";
  return (
    <Tag className="preview-list">
      {nodes.map((node, index) => (
        <li key={node.block.ordinal ?? index}>
          <span className="preview-text">{node.block.text}{node.block.break_after ?? ""}</span>
          {node.children.length > 0 && (
            <PreviewList nodes={node.children} ordered={ordered} />
          )}
        </li>
      ))}
    </Tag>
  );
}

/** One block as its own semantics: a heading, a paragraph, a table, the marker where a
 * picture stands, or the marker where something the read cannot show stands — with the
 * content it did read shown inside it. Text renders as returned: the block's own line
 * breaks and `break_after` (the exact break a plain-text source carried) stay, so
 * whitespace is never flattened away. */
function PreviewBlockContent({ block }: { block: PreviewBlockDoc }) {
  switch (block.kind) {
    case "heading": {
      // A heading with no level is the document's title — the most prominent, not the
      // least; levels beyond the second are the smallest this view draws.
      const Tag = block.level === null || block.level === undefined || block.level <= 1
        ? "h4"
        : block.level === 2
          ? "h5"
          : "h6";
      return (
        <Tag className="preview-heading preview-text">
          {block.text}{block.break_after ?? ""}
        </Tag>
      );
    }
    case "paragraph":
      return (
        <p className="preview-text">
          {block.text}{block.break_after ?? ""}
        </p>
      );
    case "table":
      return (
        <div className="preview-table-block">
          <PreviewTable block={block} />
        </div>
      );
    case "image_ref":
      return (
        <figure className="preview-omission">
          <figcaption>
            A picture stands here{block.text ? ` — ${block.text}` : ""}. The read shows
            where it is, not the picture itself.
          </figcaption>
        </figure>
      );
    case "unsupported":
      return (
        <figure className="preview-omission">
          <figcaption>
            Your file has {CONSTRUCT_WORDS[block.construct ?? "other"] ?? block.construct}{" "}
            here; the read does not show it.
          </figcaption>
          {(block.blocks ?? []).length > 0 && (
            <div className="preview-omission-content">
              <BlockSequence blocks={block.blocks ?? []} />
            </div>
          )}
        </figure>
      );
    case "list_item":
      // A list item renders inside the list its run builds (see `BlockSequence`).
      return null;
  }
}

/** Consecutive blocks of one sequence as their semantics: a run of list items with the
 * same numbering as one nested list, every other block as its own element, all in the
 * order the read carried. Shared by the read-back's document order and the content
 * nested inside table cells and text boxes, so a list is a list wherever the read
 * carried one — a nested list item is never silently dropped (CT-UI-15). */
function BlockSequence({ blocks }: { blocks: PreviewBlockDoc[] }) {
  return (
    <>
      {groupBlocks(blocks).map((group, index) =>
        "list" in group ? (
          <PreviewList key={index} nodes={listTree(group.list.items)} ordered={group.list.ordered} />
        ) : (
          <PreviewBlockContent key={index} block={group.block} />
        ),
      )}
    </>
  );
}

/** The sequence's groups: consecutive list-item blocks with the same numbering as one
 * list, every other block standing alone. A list never crosses a page: the page line
 * stands between its two parts. */
function groupBlocks(blocks: PreviewBlockDoc[]): Array<{ list: ListGroup } | { block: PreviewBlockDoc }> {
  const groups: Array<{ list: ListGroup } | { block: PreviewBlockDoc }> = [];
  for (const block of blocks) {
    if (block.kind === "list_item") {
      const ordered = block.ordered === true;
      const last = groups[groups.length - 1];
      const samePage = last !== undefined && "list" in last
        && last.list.items[0]?.block.page === block.page;
      if (last !== undefined && "list" in last && last.list.ordered === ordered && samePage) {
        last.list.items.push({ level: block.level ?? null, block });
      } else {
        groups.push({ list: { ordered, items: [{ level: block.level ?? null, block }] } });
      }
    } else {
      groups.push({ block });
    }
  }
  return groups;
}

/** The typed read-back in document order (CT-UI-15): every block the read carried,
 * rendered as what it is — headings, paragraphs, tables, the markers where something
 * stands that the read does not show — and consecutive list items as one list with its
 * own nesting. Nothing is flattened into text, and nothing is added. */
function PreviewReadback(
  { blocks, className }: { blocks: PreviewBlockDoc[]; className?: string },
) {
  const groups = groupBlocks(blocks);
  const heads = groups.map((group) => "list" in group ? group.list.items[0]?.block ?? {} : group.block) as Array<{ page?: number | null }>;
  return (
    <ol className={className === undefined ? "preview-blocks" : `preview-blocks ${className}`}>
      {groups.map((group, index) => (
        <li key={index}>
          {startsPage(heads, index) && <PageLine page={heads[index]?.page} />}
          {"list" in group ? (
            <PreviewList nodes={listTree(group.list.items)} ordered={group.list.ordered} />
          ) : (
            <PreviewBlockContent block={group.block} />
          )}
        </li>
      ))}
    </ol>
  );
}

/** What the read-back is, said where it matters: for a file with no physical pages (a
 * Word or plain-text file) the read is the console's own reading of the text — a Word
 * file's is its semantic reading, not the way the pages are laid out. The typed layout
 * reference below is where the pages are. */
function reflowNote(source: NonNullable<PreviewDocument["source_preview"]>): string {
  return source.media_type !== null && source.media_type.includes("wordprocessing")
    ? "This read shows your document's parts — headings, lists and tables — as text, in " +
      "the order they stand. It is the console's reading, not the way the pages are laid out."
    : "This read shows the text in the order it stands in the file. Plain text has no " +
      "printed layout to compare it with.";
}

/** The separate source-layout reference (FR-UI-59): the file's own pages, drawn one at a
 * time on demand and only while the bytes still match the digest the preview reported
 * (`CT-AUTHOR-32`). A page that cannot be drawn says why and what to do — a stale digest,
 * a page out of range, a renderer this console does not have — never a blank frame. A
 * reply that no longer belongs to the page asked for is dropped, not shown. */
function SourceLayout({ doc, file }: { doc: PreviewDocument; file?: PickedFile }) {
  const source = doc.source_preview ?? null;
  const digest = source?.digest ?? null;
  const selectionId = doc.selection_id ?? null;
  const requestId = useRef(0);
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(false);
  type LayoutState =
    | { kind: "idle" }
    | { kind: "drawing" }
    | { kind: "shown"; image: string; label: string | null; limitations: string[];
        pageCount: number | null }
    | { kind: "unavailable"; reason: string; nextStep: string };
  const [shown, setShown] = useState<LayoutState>({ kind: "idle" });

  const draw = (target: number): void => {
    if (file?.base64 == null || digest === null || selectionId === null) return;
    requestId.current += 1;
    const asked = requestId.current;
    setPage(target);
    setShown({ kind: "drawing" });
    previewSourcePage(selectionId, file.base64, digest, target).then(
      (answer) => {
        if (requestId.current !== asked) return;
        const raster = answer.raster_page;
        if (raster.error || !raster.image_base64) {
          setShown({
            kind: "unavailable",
            reason: raster.reason ?? "This page could not be drawn.",
            nextStep: raster.next_step ?? "",
          });
          return;
        }
        setShown({
          kind: "shown",
          image: raster.image_base64,
          label: raster.label ?? null,
          limitations: raster.limitations ?? [],
          pageCount: raster.page_count ?? null,
        });
      },
      (failure: unknown) => {
        if (requestId.current !== asked) return;
        // The read's own refusal sentence (a malformed request is the caller's mistake),
        // or the transport's when no answer arrived at all.
        const detail = (failure instanceof Error ? failure.message : String(failure)).trim();
        setShown({
          kind: "unavailable",
          reason: detail !== "" ? detail : "The console could not answer the page request.",
          nextStep: "Check that the console service is running, then try again.",
        });
      },
    );
  };

  if (source === null || digest === null || selectionId === null) return null;
  // A plain-text file has no pages and never will: the layout reference is not offered
  // at all — the read-back's own note already says plain text has no printed layout, and
  // an invitation to a guaranteed refusal is not an explicit fallback, it is a dead end.
  if (source.media_type === "text/plain") return null;
  const pageCount = shown.kind === "shown" ? shown.pageCount : source.page_count ?? null;
  const drawing = shown.kind === "drawing";
  return (
    <details
      className="preview-layout"
      open={open}
      onToggle={(event) => {
        const nowOpen = event.currentTarget.open;
        setOpen(nowOpen);
        if (nowOpen && shown.kind === "idle") draw(page);
      }}
    >
      <summary>The file's own pages (its layout)</summary>
      {shown.kind === "idle" && <p className="preview-note">Choosing a page to draw…</p>}
      {shown.kind === "drawing" && (
        <p className="preview-note" role="status">Drawing page {page}…</p>
      )}
      {shown.kind === "shown" && (
        <figure className="preview-page-figure">
          <img
            className="preview-page-picture"
            src={`data:image/png;base64,${shown.image}`}
            alt={shown.label ?? `Page ${page}`}
          />
          <figcaption>
            {shown.label ?? `Page ${page}`}
            {pageCount !== null ? ` of ${pageCount}` : ""}
          </figcaption>
          {shown.limitations.length > 0 && (
            <ul className="preview-limitations">
              {shown.limitations.map((limitation, index) => (
                <li key={index}>{limitation}</li>
              ))}
            </ul>
          )}
        </figure>
      )}
      {shown.kind === "unavailable" && (
        <p role="alert" className="preview-warning">
          {shown.reason}
          {shown.nextStep ? ` ${shown.nextStep}` : ""}{" "}
          <button
            type="button"
            className="button button-small"
            disabled={drawing}
            onClick={() => draw(page)}
          >
            Try the page again
          </button>
        </p>
      )}
      {pageCount !== null && pageCount > 1 && (
        <p className="preview-layout-nav">
          <button
            type="button"
            className="button button-small"
            disabled={drawing || page <= 1}
            onClick={() => draw(page - 1)}
          >
            Previous page
          </button>
          <button
            type="button"
            className="button button-small"
            disabled={drawing || page >= pageCount}
            onClick={() => draw(page + 1)}
          >
            Next page
          </button>
        </p>
      )}
    </details>
  );
}

/** The accepted file's preview outline ("what we understood"): the typed read-back — its
 * headings, lists, tables and the parts the read cannot show — and, kept apart from it,
 * the file's own pages. The two views are never merged into one: the read-back is the
 * console's reading of the text, the page pictures are the file's own layout, and a file
 * with no machine-readable text (a scan) is said to be kept for drafting, not refused
 * (FR-UI-59, CT-UI-15). A read that answers without the typed preview — an older console
 * — falls back to the flat blocks it carries. */
/** How many of a file's opening blocks the summary shows before "Show all the text". */
const EXCERPT_BLOCKS = 3;

function PreviewOutline(
  { document: doc, file }: { document: PreviewDocument; file?: PickedFile },
) {
  const source = doc.source_preview ?? null;
  const blocks = source?.blocks ?? null;
  return (
    <div className="preview-file">
      <h3>{doc.name}</h3>
      <p className="preview-counts">
        <span data-field="author.file.pages">{plural(doc.stats?.page_count ?? 0, "page")}</span>,{" "}
        <span data-field="author.file.words">{plural(doc.stats?.word_count ?? 0, "word")}</span>,{" "}
        <span data-field="author.file.warnings">{plural((doc.warnings ?? []).length, "warning")}</span>
        <span className="preview-understood">Understood</span>
      </p>
      {(doc.warnings ?? []).map((warning, index) => (
        <p key={index} className="preview-warning">
          {warning.message}
        </p>
      ))}
      {blocks !== null && blocks.length > 0 && (
        <>
          {/* The opening lines, fading out; the whole read stays closed until asked for. */}
          <PreviewReadback blocks={blocks.slice(0, EXCERPT_BLOCKS)} className="preview-excerpt" />
          {blocks.length > EXCERPT_BLOCKS && (
            <Disclosure summary="Show all the text" className="preview-raw">
              <PreviewReadback blocks={blocks} />
            </Disclosure>
          )}
        </>
      )}
      {source !== null && blocks !== null && blocks.length === 0 && doc.accepted && (
        <p className="preview-note">
          {source.disposition === "needs_reading"
            ? "This file has no machine-readable text for the read to show — the page reader " +
              "reads its pages when the draft is made, so the file is kept for drafting."
            : "The read found no text to show for this file."}
        </p>
      )}
      {source !== null && (source.page_count ?? null) === null && doc.accepted && (
        <p className="preview-note">{reflowNote(source)}</p>
      )}
      {blocks === null && (doc.blocks ?? []).length > 0 && (
        <Disclosure summary="Show all the text" className="preview-raw">
          <ol className="preview-blocks">
            {(doc.blocks ?? []).map((block, index, all) => (
              <li key={block.ordinal}>
                {startsPage(all, index) && <PageLine page={block.page} />}
                {block.text}
              </li>
            ))}
          </ol>
        </Disclosure>
      )}
      <SourceLayout doc={doc} file={file} />
    </div>
  );
}

/** The four steps the teacher sees while drafting (FR-UI-82), from the job's own stage:
 * the read of the files, the inventory that finds the questions (the drafting stage while
 * its item count is still unknown), the rubric itself (drafting once the count is known),
 * and the check (the review pass and the writing of the draft). */
const DRAFT_STEPS = ["Read files", "Find questions", "Draft rubric", "Check"];

function draftStepIndex(job: JobRecord): number {
  const stage = job.stage ?? null;
  if (stage === "reading documents" || stage === null) return 0;
  if (stage === "drafting") return job.progress.total === null ? 1 : 2;
  return 3;
}

function draftSegments(job: JobRecord): Segment[] {
  const current = draftStepIndex(job);
  const finished = job.state === "succeeded";
  return DRAFT_STEPS.map((label, index) => ({
    label,
    state: finished || index < current
      ? "done"
      : index === current
        ? (job.state === "failed" ? "blocked" : "current")
        : "pending",
  }));
}

/** The drafting view (FR-UI-11's progress job): the stage, the done/total counts, the
 * tries on the current item, the elapsed time and the cancel control — all from the one
 * job's read, polled on the shell's cadence. Nothing is invented while a count is not
 * known yet (`CT-UI-08`). */
function DraftingView({
  job,
  now,
  onCancel,
  onRestart,
}: {
  job: JobRecord;
  now: number;
  onCancel: () => void;
  onRestart: () => void;
}) {
  const stage = job.stage ?? null;
  const { done, total, current } = job.progress;
  const started = job.started_at === null ? NaN : Date.parse(job.started_at);
  const finished = job.finished_at === null ? NaN : Date.parse(job.finished_at);
  const end = Number.isNaN(finished) ? now : finished;
  return (
    <section aria-label="Drafting progress" className="drafting-progress">
      <h2>Drafting the test</h2>
      <SegmentedProgress segments={draftSegments(job)} label="Drafting steps" />
      {job.state === "failed" ? (
        <>
          <p role="alert" className="screen-alert">
            The draft stopped: {job.error.detail ?? "the console gave no reason."}
            {job.error.next_action !== null ? ` ${job.error.next_action}` : ""}
          </p>
          <button type="button" className="button" onClick={onRestart}>
            Start again from your files
          </button>
        </>
      ) : (
        <>
          <p className="drafting-line" data-field="author.drafting.step">
            {stage === null ? "" : `${stage.charAt(0).toUpperCase()}${stage.slice(1)} — `}
            {done !== null && total !== null ? `${done} of ${total}` : current ?? "Working"}
            {job.attempt !== null && job.attempt !== undefined &&
              job.attempts !== null && job.attempts !== undefined && (
                <> — attempt {job.attempt} of {job.attempts}</>
              )}
            {" — "}
            {Number.isNaN(started) ? "—" : durationLabel((end - started) / 1000)} so far.
          </p>
          <Button variant="secondary" onClick={onCancel}>
            Stop the draft
          </Button>
        </>
      )}
    </section>
  );
}

/** The report view: the draft's own sections, from the draft read — what was found, the
 * missing pieces marked in it, and one primary action on to the review screen. A count
 * is never invented (`CT-UI-08`): everything here is the read's own figure. */
function ReportView({
  draft,
  onContinue,
  onStartFresh,
  warnings,
}: {
  draft: NonNullable<AuthoringDraftDoc["draft"]>;
  onContinue: () => void;
  onStartFresh: () => void;
  warnings: string[];
}) {
  return (
    <section aria-label="What we understood" className="report-view">
      <h2>What we understood</h2>
      {warnings.length > 0 && (
        <div className="report-warnings">
          <h3>Things we noticed while reading</h3>
          {warnings.map((warning, index) => (
            <p key={index} className="preview-warning">
              {warning}
            </p>
          ))}
        </div>
      )}
      <h3>What the draft carries</h3>
      <p>
        {plural(draft.items.length, "question")} and {plural(draft.criteria.length, "grading point")}
        {typeof draft.grades === "object" && draft.grades !== null
          ? ", and the grade table"
          : "" /* a placeholder stands where the table would be — not claimed as a table */}.
      </p>
      {draft.generated_rubric != null && (
        <p>
          <a
            className="button button-secondary"
            href={`/api/v1/authoring/rubric?package_id=${encodeURIComponent(draft.package_id)}`}
            download={`${draft.package_id}.rubric.pdf`}
          >
            Download the generated rubric (PDF)
          </a>
        </p>
      )}
      <h3>Missing pieces</h3>
      {draft.missing_pieces === 0 ? (
        <p>None — the draft is ready to review and approve.</p>
      ) : (
        <>
          <p>
            {missingPiecesLabel(draft.missing_pieces)}, marked in the draft. Each one is
            a spot the console could not read on its own; the review screen asks you
            about them one at a time.
          </p>
          <ul className="placeholder-list">
            {draft.placeholders.map((placeholder: DraftPlaceholder) => (
              <li key={placeholder.location}>
                {placeholderLocationLabel(placeholder.location, draft.items)}
              </li>
            ))}
          </ul>
        </>
      )}
      <button type="button" className="button button-primary" onClick={onContinue}>
        Continue to review
      </button>{" "}
      <button type="button" className="button" onClick={onStartFresh}>
        Start fresh
      </button>
    </section>
  );
}

/** FR-CONSOLE-111: starting fresh. Names every unfinished draft it removes, so nothing the
 * teacher has not been told about goes. */
export function startFreshAction(unfinished: string[]): PendingAction {
  const names = unfinished.map((id) => packageName(id)).join(", ");
  return {
    title: "Start fresh",
    description:
      `Starting fresh discards your unfinished ${unfinished.length === 1 ? "draft" : "drafts"} of ` +
      `${names}, with every answer and change you made. It cannot be undone. ` +
      "Published tests stay as they are.",
    confirm: "Start fresh",
    danger: true,
    action: "discard draft package",
    body: { package_ids: unfinished },
    said: "The unfinished draft was discarded.",
  };
}

/** `upload`: open on the file chooser even when a drafted result is waiting (the review
 * screen's "Re-draft from my documents"). The screen reads the newest draft, never the
 * selected test's: the selection names the test being graded, not the one being written. */
export function PackageAuthor({ upload = false }: { upload?: boolean }) {
  const navigate = useNavigate();
  const action = useActionState();

  const [phase, setPhase] = useState<Phase>("loading");
  const [ceiling, setCeiling] = useState<number | null>(null);
  // The unfinished draft, if one stands. A published test's own draft is not one: the next
  // test starts on a clean file chooser.
  const [existing, setExisting] = useState<AuthoringDraftDoc["draft"]>(null);
  // Whether any draft file stands, published ones included: the next draft may replace it.
  const [standing, setStanding] = useState(false);
  const [unfinished, setUnfinished] = useState<string[]>([]);
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobRecord | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [files, setFiles] = useState<PickedFile[]>([]);
  const [preview, setPreview] = useState<PreviewDocument[] | null>(null);
  // The files the shown preview was asked about — the bytes the separate page read needs
  // (its body carries the file itself). Cleared with the preview, so a page is never
  // drawn from bytes the view is no longer showing.
  const [previewFiles, setPreviewFiles] = useState<PickedFile[]>([]);
  // Bumped whenever the picked files change: a preview reply for an older selection is
  // dropped rather than shown against files the teacher no longer picked (§4.8.8).
  const previewSeq = useRef(0);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  // Whether the teacher asked to see the read ("Show what we understood"). The read
  // itself runs as soon as every picked file's bytes are in, so each file's status turns
  // Understood (or carries its refusal) without a click; the summary is shown on request.
  const [previewShown, setPreviewShown] = useState(false);
  const [scratchTitle, setScratchTitle] = useState("");
  const [mounted, setMounted] = useState(0);
  const [loadFailed, setLoadFailed] = useState(false);
  // The optional "no rubric file" route: the teacher names the blank test paper and the
  // perfect answer sheet, and the draft job generates the marking guide before drafting.
  const [generateRubric, setGenerateRubric] = useState(false);
  const [testPaperKey, setTestPaperKey] = useState<string | null>(null);
  const [answerSheetKey, setAnswerSheetKey] = useState<string | null>(null);

  const takeDraft = (doc: AuthoringDraftDoc): void => {
    setExisting((doc.draft?.published ?? null) === null ? doc.draft : null);
    setStanding(doc.draft !== null);
    setUnfinished(doc.unfinished ?? []);
  };

  // First load: the draft read answers the upload ceiling (`CT-CONSOLE-36`) and whether a
  // draft already stands; the jobs read says whether a draft job of this console is still
  // on the wire, so a reload mid-drafting re-attaches to the server's job rather than
  // restarting from the browser's memory (`CT-UI-07`: the browser owns nothing).
  useEffect(() => {
    const controller = new AbortController();
    let alive = true;
    Promise.all([
      fetchAuthoringDraft(controller.signal),
      fetchJobs(controller.signal),
    ]).then(
      ([draftDoc, jobsDoc]) => {
        if (!alive || controller.signal.aborted) return;
        setLoadFailed(false);
        setCeiling(draftDoc.doc_max_bytes);
        takeDraft(draftDoc);
        const authoring = jobsDoc.jobs.filter((entry) =>
          entry.kind === "authoring_draft" || entry.kind.startsWith("authoring"),
        );
        const running = authoring.find(
          (entry) => entry.state === "queued" || entry.state === "running",
        );
        if (running !== undefined) {
          setJobId(running.job_id);
          setJob(running);
          setPhase("drafting");
          return;
        }
        if (!upload && draftDoc.draft !== null && (draftDoc.draft.published ?? null) === null &&
            authoring.some((entry) => entry.state === "succeeded")) {
          setPhase("report");
          return;
        }
        setPhase("upload");
      },
      (failure: unknown) => {
        if (!alive || controller.signal.aborted) return;
        // A failed first read is the named refusal with the retry, like every screen.
        action.finish({
          action: "read",
          error: `the console could not read this screen (${
            failure instanceof Error ? failure.message : String(failure)
          }); check that the console service is running.`,
        });
        setLoadFailed(true);
        setPhase("upload");
      },
    );
    return () => {
      alive = false;
      controller.abort();
    };
    // The retry re-runs the whole first load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [upload, mounted]);

  // The drafting job's poll (`ADR-47`): the one job's read every three seconds, until the
  // job leaves the wire.
  useEffect(() => {
    if (phase !== "drafting" || jobId === null) {
      return;
    }
    const controller = new AbortController();
    let stopped = false;
    let timer: number | undefined;
    const poll = (): void => {
      fetchJob(jobId, controller.signal).then(
        (detail) => {
          if (controller.signal.aborted) return;
          setJob(detail);
          setNow(Date.now());
          if (detail.state === "succeeded" || detail.state === "cancelled" ||
              detail.state === "failed") {
            stopped = true;
            if (detail.state === "succeeded") {
              // The draft stands: re-read it, then show the report's sections.
              fetchAuthoringDraft(controller.signal).then(
                (draftDoc) => {
                  if (controller.signal.aborted) return;
                  takeDraft(draftDoc);
                  setPhase("report");
                },
                () => setPhase("upload"),
              );
            } else if (detail.state === "failed") {
              setPhase("drafting"); // the failed view renders from the job record
            } else {
              setPhase("upload");
            }
            return;
          }
          timer = window.setTimeout(poll, 3000);
        },
        () => {
          if (!controller.signal.aborted && !stopped) {
            timer = window.setTimeout(poll, 3000);
          }
        },
      );
    };
    poll();
    return () => {
      stopped = true;
      if (timer !== undefined) window.clearTimeout(timer);
      controller.abort();
    };
  }, [phase, jobId]);

  const accept = (list: FileList | File[] | null): void => {
    if (list === null) return;
    const next: PickedFile[] = [];
    let index = 0;
    for (const file of Array.from(list)) {
      const key = `${file.name}-${file.size}-${file.lastModified}-${index}`;
      index += 1;
      const entry: PickedFile = {
        key, name: file.name, size: file.size, base64: null,
        selectionId: newSelectionId(),
        status: "reading", refusal: null,
      };
      if (ceiling !== null && file.size > ceiling) {
        entry.status = "refused";
        entry.refusal = sizeRefusal(ceiling);
      } else if (file.size === 0) {
        entry.status = "refused";
        entry.refusal = {
          detail: "That file is empty.",
          next_action: "Upload the file again.",
        };
      } else {
        const reader = new FileReader();
        reader.onload = () => {
          const result = typeof reader.result === "string" ? reader.result : "";
          const base64 = result.slice(result.indexOf(",") + 1);
          // The bytes are in: the file stays "Reading" until the preview answers.
          setFiles((current) => current.map((item) =>
            item.key === key ? { ...item, base64, status: "ready" } : item));
        };
        reader.onerror = () => {
          setFiles((current) => current.map((item) =>
            item.key === key
              ? {
                  ...item, status: "refused",
                  refusal: {
                    detail: "That file could not be read from your computer.",
                    next_action: "Check the file opens on your computer, then upload it again.",
                  },
                }
              : item));
        };
        reader.readAsDataURL(file);
      }
      next.push(entry);
    }
    setFiles((current) => [...current, ...next]);
    // A new selection invalidates any preview in flight or shown: the answers that come
    // back — or are already shown — belong to the files as they stood, not as they stand.
    // The dropped read is no longer waited for either, or the new files would never be read.
    previewSeq.current += 1;
    setPreviewBusy(false);
    setPreview(null);
    setPreviewFiles([]);
    setPreviewError(null);
  };

  const removeFile = (key: string): void => {
    setFiles((current) => current.filter((item) => item.key !== key));
    previewSeq.current += 1;
    setPreviewBusy(false);
    setPreview(null);
    setPreviewFiles([]);
    setPreviewError(null);
  };

  const runPreview = (): void => {
    const ready = files.filter(
      (file) => file.base64 !== null && file.status !== "refused",
    );
    previewSeq.current += 1;
    const asked = previewSeq.current;
    setPreviewBusy(true);
    setPreviewError(null);
    previewDocuments(
      ready.map((file) => ({
        name: file.name,
        content_base64: file.base64 ?? "",
        selection_id: file.selectionId,
      })),
    ).then(
      (answer) => {
        // A stale reply — the teacher picked or removed a file while the read was in
        // flight — is dropped whole: it says nothing about the selection on the screen.
        if (previewSeq.current !== asked) return;
        setPreviewBusy(false);
        setPreview(answer.documents);
        setPreviewFiles(ready);
        // The per-file statuses follow the preview: a file the read took is Understood,
        // one it refused carries the read's own reason and next step. The read echoes
        // each file's selection id, so answers bind to their own file — two files that
        // happen to share a name must never share one answer; an older console that
        // echoes nothing falls back to the order the request named the files.
        setFiles((current) => current.map((file) => {
          if (file.status === "refused") {
            return file;
          }
          const sentIndex = ready.findIndex((sent) => sent.key === file.key);
          if (sentIndex === -1) {
            return file;
          }
          const answered = answer.documents.find(
            (entry) => entry.selection_id === file.selectionId,
          ) ?? answer.documents[sentIndex];
          if (answered === undefined) {
            return file;
          }
          return answered.accepted
            ? { ...file, status: "understood" }
            : { ...file, status: "refused", refusal: answered.refusal ?? null };
        }));
      },
      (failure: unknown) => {
        if (previewSeq.current !== asked) return;
        setPreviewBusy(false);
        setPreviewError(failure instanceof Error ? failure.message : String(failure));
      },
    );
  };

  useEffect(() => {
    if (phase !== "upload" || previewBusy || preview !== null || previewError !== null) return;
    if (files.some((file) => file.status === "reading")) return;
    if (!files.some((file) => file.status === "ready")) return;
    runPreview();
    // runPreview reads the files as they stand now; it is re-created every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase, files, preview, previewBusy, previewError]);

  const showPreview = (): void => {
    setPreviewShown(true);
    if (preview === null && !previewBusy) runPreview();
  };

  const startDraft = (): void => {
    const ready = files.filter(
      (file) => file.base64 !== null &&
        (file.status === "ready" || file.status === "understood"),
    );
    const generationReady = generateRubric && testPaperKey !== null &&
      answerSheetKey !== null && testPaperKey !== answerSheetKey;
    const roleFor = (file: PickedFile): string | undefined => {
      if (!generationReady) return undefined;
      if (file.key === testPaperKey) return "test_paper";
      if (file.key === answerSheetKey) return "answer_sheet";
      return undefined;
    };
    const generated = generationReady
      ? " A rubric is generated from the blank test paper and perfect answer sheet " +
        "first, and you can download it as a PDF when the draft is ready."
      : "";
    action.open({
      title: "Make Draft",
      description:
        `The console will read your ${plural(ready.length, "file")} and write a first draft of ` +
        `the test package.${generated} This can take a few minutes; you can stop it while ` +
        "it runs." +
        (existing !== null
          ? " Your files are read again and the draft is written from the start; " +
            "answers you already gave are kept where the content still matches, and " +
            "you will be asked to confirm the kept ones."
          : ""),
      confirm: "Make Draft",
      action: "draft package from documents",
      body: {
        documents: ready.map((file) => {
          const role = roleFor(file);
          return {
            name: file.name, content_base64: file.base64,
            ...(role !== undefined ? { role } : {}),
          };
        }),
        ...(standing ? { replace: true } : {}),
        ...(generationReady ? { generate_rubric: true } : {}),
      },
    });
  };

  const startFromScratch = (): void => {
    action.open({
      title: "Start an empty draft",
      description:
        "The console will write an empty draft named from the title you typed — no " +
        "questions and no grading points yet. The editor is where you add them.",
      confirm: "Start the empty draft",
      action: "draft package from scratch",
      body: { title: scratchTitle },
    });
  };

  const cancelDraft = (): void => {
    if (jobId === null) return;
    action.open({
      title: "Stop this draft",
      description:
        "The draft stops at its next step. The files it has written stay exactly as " +
        "the last completed step left them.",
      confirm: "Stop the draft",
      action: "cancel job",
      body: { job_id: jobId },
    });
  };

  const startFresh = (): void => action.open(startFreshAction(unfinished));

  // The draft is gone: so are the files and choices of the attempt it came from.
  const clearAttempt = (): void => {
    setFiles([]);
    previewSeq.current += 1;
    setPreview(null);
    setPreviewFiles([]);
    setPreviewBusy(false);
    setPreviewError(null);
    setPreviewShown(false);
    setGenerateRubric(false);
    setTestPaperKey(null);
    setAnswerSheetKey(null);
    setJob(null);
    setJobId(null);
    setPhase("loading");
    setMounted((value) => value + 1);
  };

  // A confirmed action's aftermath: a dispatched draft job moves the screen to its
  // progress view; a dispatched from-scratch start moves on to the editor.
  const afterAction = (result: ActionResult): void => {
    if (result.refused === true || result.error !== undefined) {
      return;
    }
    if (typeof result.job_id === "string" && result.job_id !== "") {
      setJobId(result.job_id);
      setJob(null);
      setPhase("drafting");
      return;
    }
    if (result.action === "discard draft package") {
      clearAttempt();
      return;
    }
    if (result.dispatched === true && result.action === "draft package from scratch") {
      navigate("/package/edit");
    }
  };

  if (phase === "loading") {
    // No h1 until the draft read has answered: the heading is the screen's loaded signal.
    return (
      <div data-field="author.files">
        <p>Reading.</p>
      </div>
    );
  }

  const acceptedFiles = files.filter(
    (file) => file.base64 !== null &&
      (file.status === "ready" || file.status === "understood"),
  );
  const refusedFiles = files.filter((file) => file.status === "refused");
  const readingFiles = files.filter((file) => file.status === "reading");
  const unreadFiles = files.filter(
    (file) => file.status === "reading" || file.status === "ready",
  );
  const understoodFiles = files.filter((file) => file.status === "understood");
  // Make the draft arms only once every file the draft would read is Understood
  // (FR-UI-82): a file still reading, or read but not yet answered, holds it with its reason.
  const draftReason: string | null =
    files.length === 0 || (understoodFiles.length === 0 && unreadFiles.length === 0)
      ? "Choose your files first."
      : unreadFiles.length > 0 || previewBusy
        ? "Wait until every file says Understood."
        : null;
  const selectedTestPaper = acceptedFiles.find((file) => file.key === testPaperKey) ?? null;
  const selectedAnswerSheet = acceptedFiles.find((file) => file.key === answerSheetKey) ?? null;
  const generationReason: string | null = !generateRubric ? null
    : acceptedFiles.length < 2
      ? "Choose the blank test paper and the perfect answer sheet first."
      : selectedTestPaper === null
        ? "Choose the blank test paper."
        : selectedAnswerSheet === null
          ? "Choose the perfect answer sheet."
          : selectedTestPaper.key === selectedAnswerSheet.key
            ? "Choose a different file for the perfect answer sheet."
            : null;
  const makeReason = draftReason ?? generationReason;
  // The report's "things we noticed while reading" is the preview's own warnings when
  // this session ran one; after a reload straight into the report the session holds no
  // reading, so the section stands down rather than claiming either way.
  const reportWarnings = (preview ?? [])
    .filter((doc) => doc.accepted)
    .flatMap((doc) => (doc.warnings ?? []).map((warning) => warning.message));

  return (
    <Screen title="Author the package" subtitle="Turn your documents into a test and rubric.">
      <div data-field="author.files">
      {phase === "drafting" && job !== null && (
        <>
          <DraftingView
            job={job}
            now={now}
            onCancel={cancelDraft}
            onRestart={() => setPhase("upload")}
          />
          {action.pending !== null && (
            <ConfirmDialog
              pending={action.pending}
              onClose={action.close}
              onDone={(result) => {
                action.finish(result);
              }}
            />
          )}
        </>
      )}
      {phase === "drafting" && job === null && <p>Reading.</p>}
      {phase === "report" && existing !== null && (
        <ReportView
          draft={existing}
          warnings={reportWarnings}
          onContinue={() => navigate("/package/review", { package: existing.package_id })}
          onStartFresh={startFresh}
        />
      )}
      {phase === "report" && action.pending !== null && (
        <ConfirmDialog
          pending={action.pending}
          onClose={action.close}
          onDone={(result) => {
            action.finish(result);
            afterAction(result);
          }}
        />
      )}
      {phase === "upload" && (
        <>
          {loadFailed && (
            <p>
              The screen could not read the draft's state, so the upload limit is not
              known yet.{" "}
              <button
                type="button"
                className="button"
                onClick={() => {
                  setLoadFailed(false);
                  setMounted((value) => value + 1);
                }}
              >
                Try again
              </button>
            </p>
          )}
          {existing !== null && (
            <section aria-label="An existing draft" className="editor-note">
              <p>
                A draft already stands. You can look at it on the review screen, or make
                it again from your documents — the answers you already gave are kept
                where the content still matches.
              </p>
              <button
                type="button"
                className="button"
                onClick={() => navigate("/package/review", { package: existing.package_id })}
              >
                Open the review
              </button>{" "}
              <button type="button" className="button" onClick={startFresh}>
                Start fresh
              </button>
            </section>
          )}
          <div className="author-routes">
          <section aria-label="Upload documents" className="upload-section route-card route-card-recommended">
            <h2>
              From your documents <span className="chip route-recommended">Recommended</span>
            </h2>
            <p className="route-blurb">
              Upload the blank test paper (every question and its marks, with no student
              answers), the perfect answer sheet (every expected answer, complete and
              correct), and your rubrics or marking guide.
            </p>
            <label htmlFor="author-files" className="author-files-label">Choose files to upload</label>
            <FileDropzone
              id="author-files"
              label="Choose files to upload"
              title="Drag your test files here"
              types={["PDF", "Word", "Text"]}
              accept=".docx,.txt,.pdf"
              multiple
              describedBy={formatIdFor("author-files")}
              onFiles={(picked) => accept(picked)}
            />
            <FormatLine
              id={formatIdFor("author-files")}
              spec="Word (.docx), PDF or plain text (.txt): the blank test paper, the perfect answer sheet, and the rubrics or marking guide"
            />
            {files.length > 0 && (
              <ul className="upload-list">
                {files.map((file) => (
                  <li key={file.key} className="upload-file">
                    <span className="upload-name">{file.name}</span>{" "}
                    <FileStatus file={file} />{" "}
                    <Button variant="tertiary" size="sm" onClick={() => removeFile(file.key)}>
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            {refusedFiles.length > 0 && (
              <p className="preview-warning">
                The refused files above are left out; the rest are unaffected. Remove a
                refused file, fix what its next step names, and upload it again.
              </p>
            )}
            <Field
              className="author-generate-rubric"
              label="Generate a rubric from the test paper and answer sheet"
              spec={{
                kind: "choice",
                format: "Use this when you do not have a rubric file. Choose the blank test paper and the perfect answer sheet; the rubric is generated before the draft and saved as a PDF you can download.",
              }}
            >
              {(control) => (
                <input
                  {...control}
                  type="checkbox"
                  checked={generateRubric}
                  onChange={(event) => setGenerateRubric(event.target.checked)}
                />
              )}
            </Field>
            {generateRubric && (
              <div className="author-rubric-sources">
                <Field
                  label="Blank test paper"
                  spec={{
                    kind: "choice",
                    format: "The file with every question, its printed options and marks, and no student answers.",
                  }}
                >
                  {(control) => (
                    <select
                      {...control}
                      value={testPaperKey ?? ""}
                      onChange={(event) => setTestPaperKey(event.target.value || null)}
                    >
                      <option value="">Choose a file</option>
                      {acceptedFiles.map((file) => (
                        <option key={file.key} value={file.key}>{file.name}</option>
                      ))}
                    </select>
                  )}
                </Field>
                <Field
                  label="Perfect answer sheet"
                  spec={{
                    kind: "choice",
                    format: "The file with every expected answer, complete and correct.",
                  }}
                >
                  {(control) => (
                    <select
                      {...control}
                      value={answerSheetKey ?? ""}
                      onChange={(event) => setAnswerSheetKey(event.target.value || null)}
                    >
                      <option value="">Choose a file</option>
                      {acceptedFiles.map((file) => (
                        <option key={file.key} value={file.key}>{file.name}</option>
                      ))}
                    </select>
                  )}
                </Field>
              </div>
            )}
            <div className="author-actions">
              <Button
                variant="secondary"
                disabled={readingFiles.length > 0 || acceptedFiles.length === 0}
                loading={previewBusy && previewShown}
                onClick={showPreview}
              >
                Show what we understood
              </Button>
              <Button
                variant="primary"
                disabled={makeReason !== null}
                reason={makeReason}
                onClick={startDraft}
              >
                Make Draft
              </Button>
            </div>
            {previewError !== null && (
              <p role="alert" className="screen-alert">
                The preview could not run ({previewError}). Check that the console
                service is running.
              </p>
            )}
          </section>
          <section aria-label="Start from an empty draft" className="scratch-section route-card">
            <h2>Start empty</h2>
            <p className="route-blurb">
              No documents needed: you write every question and grading point yourself in
              the editor.
            </p>
            <label htmlFor="scratch-title">The package's name</label>
            <input
              id="scratch-title"
              type="text"
              aria-describedby={formatIdFor("scratch-title")}
              placeholder="e.g. ENG7-READ-01"
              value={scratchTitle}
              onChange={(event) => setScratchTitle(event.target.value)}
            />
            <FormatLine
              id={formatIdFor("scratch-title")}
              spec="The test's name as it is printed on the papers, for example ENG7-READ-01"
            />
            <Button
              variant="secondary"
              disabled={scratchTitle.trim() === ""}
              reason={scratchTitle.trim() === "" ? "Type the package's name first." : null}
              onClick={startFromScratch}
            >
              Start the empty draft
            </Button>
          </section>
          </div>
          {preview !== null && previewShown && (
            <section aria-label="What we understood" className="preview-section">
              <h2>What we understood</h2>
              <p>
                {plural(preview.filter((doc) => doc.accepted).length, "file")} read,{" "}
                {preview.filter((doc) => !doc.accepted).length} refused.
              </p>
              {preview.filter((doc) => doc.accepted).map((doc) => (
                <PreviewOutline
                  key={doc.selection_id ?? doc.name}
                  document={doc}
                  file={doc.selection_id === null || doc.selection_id === undefined
                    ? undefined
                    : previewFiles.find((file) => file.selectionId === doc.selection_id)}
                />
              ))}
            </section>
          )}
          {action.pending !== null && (
            <ConfirmDialog
              pending={action.pending}
              onClose={action.close}
              onDone={(result) => {
                action.finish(result);
                afterAction(result);
              }}
            />
          )}
        </>
      )}
      </div>
    </Screen>
  );
}
