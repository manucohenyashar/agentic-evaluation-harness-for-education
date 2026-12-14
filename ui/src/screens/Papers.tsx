import { useEffect, useMemo, useRef, useState } from "react";
import {
  fetchJob,
  fetchPapersEstimate,
  performAction,
  type ContextDoc,
  type JobRecord,
  type PaperSheet,
  type Papers as PapersDoc,
  type Student,
} from "../api";
import { ConfirmDialog, useActionState, useDialogKeys } from "../components/Confirm";
import { DataTable, Dialog, FileDropzone, Menu, StatusPill } from "../components/ui";
import { ReadScreen } from "../components/ReadScreen";
import { sharedNames, studentLabel } from "../studentNames";
import { useNavigate } from "../navigate";
import { ProgressBar, useToast } from "../state/StateDisplay";
import { useScreenRead } from "../useScreenRead";
import type { Selection } from "../wizard/derivation";
import { FormatLine, formatIdFor } from "../components/Field";
import {
  BusyButton,
  DisabledReason,
  plainText,
  textOutcome,
  useOutcome,
  useSingleFlight,
} from "../components/Outcome";
import { FORMAT_PDF_PER_STUDENT, OUTCOME_FALLBACK_WHAT, versionName } from "../wizard/vocabulary";
import { plainMoney, plural } from "../components/ui/format";
import "../styles/screens/papers.css";

/**
 * The papers screen (FR-UI-03c, live-test blocker B4): the selected class's students, what
 * has been read for each, and the upload that reads more. The teacher picks the test paper
 * (once per class — every answer sheet is checked against it) and the answer sheets (one PDF
 * per student), sees the list before anything is sent, and confirms. Each file goes up on the
 * upload transport (`FR-CONSOLE-04`, the body is the file itself, never a URL) asking to be
 * read; the console reads it on its own worker with the same checks `aeh ingest` runs, and
 * this screen follows that work's job until it is done. A paper a check refuses is parked
 * for the operator — the Parked page is one link away.
 *
 * Every mistake made here has a way back (FR-CONSOLE-66..69): the class check says who has no
 * paper yet, by name; a paper filed under the wrong student is moved to the right one; a paper
 * that should not be here (the wrong file, another class's sheet, the earlier of two scans) is
 * removed so the right scan can be read; and the wrong test paper is replaced while nothing is
 * graded. Students are named the way the teacher knows them — by name, never by an id.
 */

const JOB_POLL_MS = 1500;

/**
 * A keyed upload's identity (FR-CONSOLE-103): the batch's operation key, the file's key within
 * it, the paper-reading registry epoch the batch was prepared against, and the file's SHA-256
 * when the browser can compute it. The console reads a key once per epoch.
 */
interface UploadKey {
  operationKey: string;
  fileKey: string;
  epoch: string;
  digest: string | null;
}

/** Where a file goes on the upload transport: its class, its test version and what it is. */
function uploadUrl(
  classId: string,
  version: string,
  kind: "assessment" | "sheet",
  file: File,
  key: UploadKey | null,
) {
  const query = new URLSearchParams({
    read: "1",
    cohort_id: classId,
    package_version: version,
    kind,
    filename: file.name,
  });
  if (key !== null) {
    query.set("operation_key", key.operationKey);
    query.set("file_key", key.fileKey);
    query.set("registry_epoch", key.epoch);
    if (key.digest !== null) query.set("digest", key.digest);
  }
  return `/api/v1/uploads?${query.toString()}`;
}

/** One file of a confirmed selection: the file itself and what it is. */
interface ChosenFile {
  file: File;
  kind: "assessment" | "sheet";
}

/**
 * What the confirmation was opened for (FR-UI-56, §4.8.8): the class, test and files as they
 * stood when the teacher pressed **Read the papers**. The dialog prices this snapshot and
 * **Read them** sends it, so a change made while the dialog is open never sends something
 * the teacher did not see. `seq` ties a pricing reply to the confirmation that asked for it.
 */
interface ReadSnapshot {
  classId: string;
  version: string;
  files: ChosenFile[];
  seq: number;
}

/** The confirmation's cost line: still being priced, priced, or not priced (and why). */
type Estimate =
  | { state: "pending" }
  | { state: "priced"; text: string }
  | { state: "failed"; why: string };

/** Where one file of a batch stands with the console. */
type FileReceipt = "unsent" | "accepted" | "replayed";

/**
 * One confirmed upload operation (FR-CONSOLE-103, FR-UI-55): one batch operation key and a
 * stable key per file, against the registry epoch the batch was keyed for. The batch outlives
 * a failed send, so pressing **Read the papers** again for the same selection reuses the same
 * keys — an uncertain file goes up under the key it had, and the console acknowledges it
 * rather than reading it twice — and files already taken in are not sent again.
 */
interface UploadBatch {
  classId: string;
  version: string;
  epoch: string | undefined;
  operationKey: string;
  /** Every file keyed under this operation so far. */
  files: BatchFile[];
  /** The next unused per-file key number (a key is never handed out twice). */
  nextKey: number;
}

/** One keyed file: matched again by the `File` the teacher chose or, when the browser could
 * compute it, by its content digest — re-picking the same file keeps its key and receipt. */
type BatchFile = ChosenFile & { fileKey: string; digest: string | null; receipt: FileReceipt };

/** Whether `batch`'s keys still apply to a send of `snapshot`: same class, same test and the
 * same registry epoch (a restarted console has forgotten the old keys). */
function batchFits(
  batch: UploadBatch | null,
  snapshot: ReadSnapshot,
  epoch: string | undefined,
): batch is UploadBatch {
  return (
    batch !== null &&
    batch.classId === snapshot.classId &&
    batch.version === snapshot.version &&
    batch.epoch === epoch
  );
}

/** The batch entry already keyed for `chosen` (the same `File`, or the same bytes when both
 * digests are known), if the batch has one. */
function entryFor(
  batch: UploadBatch | null,
  chosen: ChosenFile,
  digest: string | null = null,
): BatchFile | undefined {
  return batch?.files.find(
    (entry) =>
      entry.kind === chosen.kind &&
      (entry.file === chosen.file || (digest !== null && entry.digest === digest)),
  );
}

/** The files of `snapshot` a send still owes: all of them, less any the batch already sent. */
function unsentFiles(snapshot: ReadSnapshot, batch: UploadBatch | null): ChosenFile[] {
  return snapshot.files.filter((chosen) => (entryFor(batch, chosen)?.receipt ?? "unsent") === "unsent");
}

/**
 * The batch a send of `snapshot` goes under: the one in hand when its keys still apply —
 * each file keeps the key it was first sent with (matched by `File` or by digest), a file new
 * to the batch gets the next one — else a fresh operation. Returns the batch and the distinct
 * entries this send covers, in order.
 */
async function batchFor(
  batch: UploadBatch | null,
  snapshot: ReadSnapshot,
  epoch: string | undefined,
): Promise<{ batch: UploadBatch; entries: BatchFile[] }> {
  const operation: UploadBatch = batchFits(batch, snapshot, epoch)
    ? batch
    : {
        classId: snapshot.classId,
        version: snapshot.version,
        epoch,
        operationKey: newOperationKey(),
        files: [],
        nextKey: 0,
      };
  const entries: BatchFile[] = [];
  for (const chosen of snapshot.files) {
    const known = entryFor(operation, chosen);
    const digest = known?.digest ?? (await fileDigest(chosen.file));
    const entry = known ?? entryFor(operation, chosen, digest);
    if (entry !== undefined) {
      if (!entries.includes(entry)) entries.push(entry);
      continue;
    }
    const added: BatchFile = {
      ...chosen,
      fileKey: `file-${operation.nextKey}`,
      digest,
      receipt: "unsent",
    };
    operation.nextKey += 1;
    operation.files.push(added);
    entries.push(added);
  }
  return { batch: operation, entries };
}

/** A fresh batch operation key. */
function newOperationKey(): string {
  const random = globalThis.crypto?.randomUUID?.();
  return random ?? `op-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

/** The file's SHA-256 as `sha256:<hex>`, or `null` where the browser cannot compute it (the
 * console digests the bytes it receives either way). */
async function fileDigest(file: File): Promise<string | null> {
  try {
    const subtle = globalThis.crypto?.subtle;
    if (subtle === undefined) return null;
    const hash = new Uint8Array(await subtle.digest("SHA-256", await file.arrayBuffer()));
    return `sha256:${Array.from(hash, (b) => b.toString(16).padStart(2, "0")).join("")}`;
  } catch {
    return null;
  }
}

/**
 * About how many pages a PDF holds, for the confirmation's cost estimate (FR-CONSOLE-97): its
 * page objects counted in the file's own bytes. A file whose pages cannot be counted this way
 * (compressed object streams) counts as one page, and the confirmation says it is an estimate.
 */
async function countPages(file: File): Promise<number> {
  try {
    const text = new TextDecoder("latin1").decode(await file.arrayBuffer());
    const found = text.match(/\/Type\s*\/Page(?![a-zA-Z])/g);
    return Math.max(1, found?.length ?? 0);
  } catch {
    return 1;
  }
}

/** The teacher's word for one sheet's paper-check status. */
function sheetStatusLabel(status: string, parked: boolean): string {
  if (parked) return `parked (${status.replace(/_/g, " ")})`;
  if (status === "ok") return "read";
  if (status === "low_confidence_ocr") return "read (hard to read)";
  if (status === "reading") return "being read";
  return status.replace(/_/g, " ");
}

export function Papers({
  context,
  selection,
}: {
  context: ContextDoc | null;
  selection: Selection;
}) {
  const navigate = useNavigate();
  const toast = useToast();
  const read = useScreenRead<PapersDoc>(
    "/api/v1/papers",
    selection.classId === null ? undefined : { cohort_id: selection.classId },
  );
  const fix = useActionState(read.retry);
  const { report, clear } = useOutcome();

  // The published test versions, the selected package's (or this class's last run's) first.
  const versions = useMemo(() => {
    const preferred = new Set<string>();
    const run = (context?.runs ?? []).find((r) => r.run_id === selection.runId);
    if (run !== undefined) preferred.add(run.package_version_id);
    const pkg = (context?.packages ?? []).find((p) => p.package_id === selection.packageId);
    if (pkg?.published_version_id) preferred.add(pkg.published_version_id);
    const all = (context?.packages ?? [])
      .map((p) => p.published_version_id)
      .filter((v): v is string => v !== null);
    return [...preferred, ...all.filter((v) => !preferred.has(v))];
  }, [context, selection.runId, selection.packageId]);
  const [version, setVersion] = useState("");
  useEffect(() => {
    if (version === "" || !versions.includes(version)) setVersion(versions[0] ?? "");
  }, [versions, version]);

  const [testPaper, setTestPaper] = useState<File | null>(null);
  const [sheets, setSheets] = useState<File[]>([]);
  // FR-UI-56: the selection the open confirmation was made for (null: no confirmation).
  const [confirming, setConfirming] = useState<ReadSnapshot | null>(null);
  // FR-CONSOLE-97: the confirmation's cost sentence, priced once the dialog opens.
  const [estimate, setEstimate] = useState<Estimate>({ state: "pending" });
  // Bumped whenever a confirmation opens or is dropped: a pricing reply for an older one is
  // ignored rather than shown against the current selection.
  const confirmSeq = useRef(0);
  // FR-CONSOLE-103 / FR-UI-55: the upload operation in hand, kept across a failed send.
  const batch = useRef<UploadBatch | null>(null);
  // One send and one resume at a time, whichever control or key started it.
  const sendFlight = useSingleFlight();
  const resumeFlight = useSingleFlight();
  const resuming = resumeFlight.busy;
  // Bumped by Resume, so the follow below restarts on the same job id.
  const [follow, setFollow] = useState(0);
  const [sending, setSending] = useState<string | null>(null);
  // Re-rendered when the batch's receipts change, so the file list shows what was sent.
  const [, setReceipts] = useState(0);
  // The registry epoch the console last called out of date (it restarted): until the papers
  // read reports the new one, a new confirmation would be keyed against the old one.
  const [staleEpoch, setStaleEpoch] = useState<string | undefined>(undefined);
  const [problem, setProblem] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobRecord | null>(null);

  // A switch from one class to ANOTHER drops what was chosen and followed for the first, so
  // nothing is sent to the wrong class. The selection resolving for the first time (none ->
  // the class the screen already shows) is not a switch and keeps the work in hand.
  const shownClass = useRef<string | null>(selection.classId);
  useEffect(() => {
    const previous = shownClass.current;
    shownClass.current = selection.classId;
    if (previous === null || previous === selection.classId) return;
    setTestPaper(null);
    setSheets([]);
    setJobId(null);
    setJob(null);
    setProblem(null);
    // The confirmation and the upload keys belonged to the other class.
    confirmSeq.current += 1;
    setConfirming(null);
    batch.current = null;
  }, [selection.classId]);

  // A change to the chosen test or files while the confirmation is open closes it: what it
  // priced is no longer what would be sent, and a late price for it is ignored.
  useEffect(() => {
    confirmSeq.current += 1;
    setConfirming(null);
  }, [testPaper, sheets, version]);

  // Follow the reading job until it settles, re-reading the class as each file lands.
  useEffect(() => {
    if (jobId === null) return;
    let stopped = false;
    let timer: number | undefined;
    const poll = (): void => {
      fetchJob(jobId).then(
        (next) => {
          if (stopped) return;
          setJob(next);
          read.retry();
          if (next.state === "queued" || next.state === "running") {
            timer = window.setTimeout(poll, JOB_POLL_MS);
          } else if (next.state === "paused") {
            // FR-CONSOLE-97: stopped at the reading cost limit; the reason and Resume show
            // on the screen until the teacher continues. The stable id keeps a settled
            // event this tab has dismissed from returning when the same job re-polls.
            toast({
              kind: "failure",
              text: next.progress.current ?? "Reading paused.",
              id: `read-job:${jobId}:paused`,
            });
          } else {
            toast({
              kind: next.state === "succeeded" ? "success" : "failure",
              text: next.progress.current ?? "The papers were read.",
              id: `read-job:${jobId}:${next.state}`,
            });
          }
        },
        () => {
          if (!stopped) timer = window.setTimeout(poll, JOB_POLL_MS);
        },
      );
    };
    poll();
    return () => {
      stopped = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
    // `read.retry` and `toast` are stable; the job id (or a Resume) restarts the follow.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, follow]);

  // FR-CONSOLE-97: price what the confirmation would read — pages x the page reader's
  // per-page estimate, or "no cost: local models" on a local page reader. A reply that comes
  // back after the confirmation closed, reopened or changed is dropped (§4.8.8).
  const price = async (snapshot: ReadSnapshot, files: ChosenFile[]): Promise<void> => {
    setEstimate({ state: "pending" });
    const current = (): boolean => confirmSeq.current === snapshot.seq;
    try {
      const counts = await Promise.all(files.map((chosen) => countPages(chosen.file)));
      const pages = counts.reduce((sum, n) => sum + n, 0);
      const priced = await fetchPapersEstimate(snapshot.classId, pages);
      if (!current()) return;
      setEstimate({
        state: "priced",
        text: priced.estimate === null ? plainMoney(priced.text) : `About ${plural(pages, "page")}. ${plainMoney(priced.text)}`,
      });
    } catch (failure: unknown) {
      if (!current()) return;
      setEstimate({
        state: "failed",
        why: plainText(failure instanceof Error ? failure.message : String(failure)),
      });
    }
  };

  // FR-UI-56: **Read the papers** only opens the confirmation, for the selection as it stands
  // now; nothing is sent until **Read them** is pressed. The form's submit (the button, or
  // Enter in the form) is the one path here, and a confirmation already open stays the one
  // shown.
  const openConfirm = (classId: string, needsTestPaper: boolean, epoch: string | undefined): void => {
    if (confirming !== null || sendFlight.pending()) return;
    const files: ChosenFile[] = [
      ...(needsTestPaper && testPaper !== null ? [{ file: testPaper, kind: "assessment" as const }] : []),
      ...sheets.map((file) => ({ file, kind: "sheet" as const })),
    ];
    confirmSeq.current += 1;
    const snapshot: ReadSnapshot = { classId, version, files, seq: confirmSeq.current };
    setConfirming(snapshot);
    const kept = batchFits(batch.current, snapshot, epoch) ? batch.current : null;
    void price(snapshot, unsentFiles(snapshot, kept));
  };

  const closeConfirm = (): void => {
    confirmSeq.current += 1;
    setConfirming(null);
  };

  // Resume (FR-CONSOLE-97): continue a reading paused at its cost limit from the next unread
  // file; papers already read are kept and not read again. One resume at a time.
  const resume = (classId: string, pausedJob: string): void => {
    void resumeFlight.start(async () => {
      const answer = await performAction("resume reading", {
        cohort_id: classId,
        job_id: pausedJob,
      }).catch((failure: unknown) => ({
        action: "resume reading",
        error: failure instanceof Error ? failure.message : String(failure),
      }) as Awaited<ReturnType<typeof performAction>>);
      if (answer.dispatched === true) {
        setJobId(answer.job_id ?? pausedJob);
        setFollow((n) => n + 1);
        report(textOutcome("Reading resumed with the next unread file."));
      } else {
        report({
          ...textOutcome(
            plainText(answer.detail || answer.error || "The reading did not resume."),
            true,
          ),
          next: answer.next_action ?? "Reload the screen, then press Resume again.",
        });
      }
      read.retry();
    });
  };

  // With no class chosen the server's own default class answers (the run's, else the first);
  // the uploads always go to the class the screen actually shows.
  // FR-CONSOLE-103 / FR-UI-55: **Read them** sends the confirmed snapshot once. One operation
  // key for the batch and a key per file, against the registry epoch the papers read reported
  // (none from an older console: sent unkeyed). A send that stops part-way keeps its batch, so
  // pressing **Read the papers** again for the same files reuses the same keys and skips the
  // files already taken in.
  const send = (snapshot: ReadSnapshot, epoch: string | undefined): void => {
    if (confirmSeq.current !== snapshot.seq) return;
    closeConfirm();
    void sendFlight.start(async () => {
      setProblem(null);
      clear();
      const { batch: operation, entries } = await batchFor(batch.current, snapshot, epoch);
      batch.current = operation;
      const owed = entries.filter((entry) => entry.receipt === "unsent");
      let failed: string | null = null;
      let next: string | null = null;
      let keepKeys = true;
      try {
        for (const entry of owed) {
          setSending(entry.file.name);
          try {
            const key: UploadKey | null = epoch
              ? {
                  operationKey: operation.operationKey,
                  fileKey: entry.fileKey,
                  epoch,
                  digest: entry.digest,
                }
              : null;
            const response = await fetch(
              uploadUrl(operation.classId, operation.version, entry.kind, entry.file, key),
              { method: "POST", headers: { "Content-Type": "application/pdf" }, body: entry.file },
            );
            const answer = (await response.json().catch(() => ({}))) as {
              dispatched?: boolean;
              detail?: string;
              job_id?: string;
              receipt?: string;
              next_action?: string;
            };
            if (!response.ok || answer.dispatched !== true) {
              failed = `${entry.file.name} was not accepted: ${plainText(answer.detail ?? "the upload failed.")}`;
              next = answer.next_action ?? null;
              if (answer.receipt === "unavailable") {
                // The console restarted: its receipts for this batch are gone. Refresh what
                // was read rather than resending blind; a new confirmation gets new keys.
                keepKeys = false;
                setStaleEpoch(epoch);
                read.retry();
              } else if (answer.receipt === "conflict") {
                // This file's key is bound to other bytes: the next send gives the file a new
                // key. Files already taken in keep their receipts and are not sent again.
                entry.fileKey = `file-${operation.nextKey}`;
                operation.nextKey += 1;
              }
              break;
            }
            entry.receipt = answer.receipt === "replayed" ? "replayed" : "accepted";
            setReceipts((n) => n + 1);
            if (answer.job_id) setJobId(answer.job_id);
          } catch (failure: unknown) {
            // The answer never arrived, so whether the console took the file is not known:
            // the same key goes up again on the retry and the console says which it was.
            failed =
              `${entry.file.name} could not be sent (${plainText(failure instanceof Error ? failure.message : String(failure))}). ` +
              "Check that the console is still running.";
            break;
          }
        }
      } finally {
        setSending(null);
      }
      const total = entries.length;
      const taken = entries.filter((entry) => entry.receipt !== "unsent").length;
      const again = entries.filter((entry) => entry.receipt === "replayed").length;
      if (failed !== null) {
        setProblem(failed);
        if (!keepKeys) batch.current = null;
        report({
          ...textOutcome(failed, true),
          what: taken === 0 ? OUTCOME_FALLBACK_WHAT : `Only ${taken} of ${total} files were sent.`,
          next:
            next ??
            (keepKeys
              ? "Press Read the papers again to send the files that did not go through. Files already sent are not sent twice."
              : "Check the files named here, then press Read the papers again."),
        });
        return;
      }
      batch.current = null;
      report(
        textOutcome(
          `${total === 1 ? "1 file was" : `${total} files were`} sent and queued for reading.` +
            (again > 0
              ? ` ${again === 1 ? "1 of them had" : `${again} of them had`} already reached the console, so nothing is read twice.`
              : ""),
        ),
      );
      setTestPaper(null);
      setSheets([]);
    });
  };

  // A file a stopped send already got to the console says so in the list: a retry skips it.
  const sentNote = (chosen: ChosenFile): string => {
    const receipt = entryFor(batch.current, chosen)?.receipt;
    return receipt === "accepted" || receipt === "replayed" ? " — already sent, not sent again" : "";
  };

  return (
    <ReadScreen title="Load papers" subtitle="The class's test paper and answer sheets." read={read}>
      {(data) => {
        const needsTestPaper = data.test_paper_read !== true;
        const readySheets = data.sheets ?? [];
        const parkedCount = readySheets.filter((s) => s.parked).length;
        const canSend =
          version !== "" &&
          sending === null &&
          (sheets.length > 0 || (needsTestPaper && testPaper !== null)) &&
          (!needsTestPaper || testPaper !== null);
        const busy = job !== null && (job.state === "queued" || job.state === "running");
        const refreshing = staleEpoch !== undefined && data.registry_epoch === staleEpoch;
        return (
          <>
            <section className="panel" aria-label="Read papers">
              <h2>Class {data.cohort_id}</h2>
              {versions.length === 0 && (
                <p>
                  No test is published yet —{" "}
                  <a href="#/package" onClick={() => navigate("/package")}>
                    set up the test
                  </a>{" "}
                  before reading papers.
                </p>
              )}
              {(
                <form
                  className="settings-form"
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (canSend && !busy && !refreshing) {
                      openConfirm(data.cohort_id, needsTestPaper, data.registry_epoch);
                    }
                  }}
                >
                  <div className="settings-row">
                    <label htmlFor="papers-version">Test version</label>
                    <select
                      id="papers-version"
                      aria-describedby={formatIdFor("papers-version")}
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
                      id={formatIdFor("papers-version")}
                      spec="Choose the published test the students sat"
                    />
                  </div>
                  <div className="settings-row">
                    {needsTestPaper ? (
                      <>
                        <label htmlFor="papers-test">Test paper</label>
                        <FileDropzone
                          id="papers-test"
                          label="Test paper"
                          title="Drop the blank test paper here"
                          accept="application/pdf,.pdf"
                          types={["PDF"]}
                          describedBy={formatIdFor("papers-test")}
                          files={testPaper === null ? [] : [{ name: testPaper.name, size: testPaper.size }]}
                          onFiles={(picked) => setTestPaper(picked[0] ?? null)}
                          onRemove={() => setTestPaper(null)}
                        />
                        <FormatLine
                          id={formatIdFor("papers-test")}
                          spec="One PDF file of the blank test paper"
                        />
                        <p className="step-note">
                          Needed once for this class, even if the same blank sheet was used to
                          create the package. The console learns where each question's answer
                          areas and the student's name sit, then checks every scanned sheet
                          against it.
                        </p>
                      </>
                    ) : (
                      <span className="papers-already-in">
                        <StatusPill tone="success" label="Test paper already in" />{" "}
                        {(data.graded_papers ?? 0) === 0 ? (
                          <button
                            type="button"
                            className="button button-small"
                            onClick={() =>
                              fix.open({
                                title: "Replace the test paper",
                                description:
                                  "The test paper read for this class is removed, so the right " +
                                  "one is read with your next upload. The answer sheets already " +
                                  "read were checked against the wrong test paper, so they are " +
                                  "removed too and read again when you upload them. Nothing " +
                                  "has been graded yet, so no mark is lost.",
                                confirm: "Replace the test paper",
                                action: "replace test paper",
                                body: { cohort_id: data.cohort_id, with_sheets: true },
                              })
                            }
                          >
                            Wrong test paper? Replace it
                          </button>
                        ) : (
                          <span className="step-note">
                            Papers here are already graded against it, so it stays.
                          </span>
                        )}
                      </span>
                    )}
                  </div>
                  <div className="settings-row">
                    <label htmlFor="papers-sheets">Answer sheets</label>
                    <FileDropzone
                      id="papers-sheets"
                      label="Answer sheets"
                      title="Drop the answer sheets here"
                      accept="application/pdf,.pdf"
                      types={["PDF"]}
                      multiple
                      describedBy={formatIdFor("papers-sheets")}
                      files={sheets.map((file) => ({
                        name: file.name,
                        size: file.size,
                        status: sentNote({ file, kind: "sheet" }).includes("already sent")
                          ? ("done" as const)
                          : undefined,
                      }))}
                      onFiles={(picked) => setSheets((current) => [...current, ...picked])}
                      onRemove={(name) => setSheets((current) => current.filter((file) => file.name !== name))}
                    />
                    <FormatLine id={formatIdFor("papers-sheets")} spec={FORMAT_PDF_PER_STUDENT} />
                  </div>
                  {testPaper !== null && needsTestPaper && sentNote({ file: testPaper, kind: "assessment" }) !== "" && (
                    <p className="step-note" role="status">
                      The test paper was already sent, so it is not sent again.
                    </p>
                  )}
                  <div className="settings-actions">
                    <BusyButton
                      type="submit"
                      className="button button-primary"
                      aria-haspopup={!canSend || busy || refreshing ? undefined : "dialog"}
                      aria-describedby="papers-read-note"
                      disabled={!canSend || busy || refreshing}
                      busy={sending !== null}
                    >
                      {sending !== null ? `Sending ${sending}…` : "Read the papers"}
                    </BusyButton>
                    <DisabledReason
                      reason={
                        sending !== null ? null
                          : busy ? "Wait until the papers already sent have been read."
                            : refreshing
                              ? "The console restarted. Wait while this screen catches up, or reload it."
                            : canSend ? null
                              : version === "" ? "Publish a test first."
                                : needsTestPaper && testPaper === null
                                  ? "Choose the test paper first."
                                  : "Choose the answer sheets first."
                      }
                    />
                  </div>
                  <p id="papers-read-note" className="step-note">
                    You see the files and what reading them costs before anything is sent.
                  </p>
                  {problem !== null && (
                    <p role="alert" className="settings-error">
                      {problem}
                    </p>
                  )}
                </form>
              )}
              {data.reading?.paused === true && (
                <div role="status" className="screen-alert" aria-label="Reading paused">
                  <p>{data.reading.reason ?? "Reading paused at the reading cost limit."}</p>
                  <BusyButton
                    type="button"
                    className="button button-primary"
                    busy={resuming}
                    disabled={resuming}
                    onClick={() => {
                      if (data.reading) resume(data.cohort_id, data.reading.job_id);
                    }}
                  >
                    Resume
                  </BusyButton>
                </div>
              )}
              {job !== null && (
                <div className="drafting-progress" aria-label="Reading progress">
                  <ProgressBar
                    done={job.progress.done ?? 0}
                    total={job.progress.total ?? 0}
                    label="Papers read"
                  />
                  <p className="drafting-line">{job.progress.current ?? ""}</p>
                  {job.state === "failed" && (
                    <p role="alert" className="screen-alert">
                      {job.error.detail ?? "The papers could not be read."}{" "}
                      {job.error.next_action ?? ""}
                    </p>
                  )}
                </div>
              )}
            </section>

            <section className="panel" aria-label="Students" data-field="papers.students">
              <h2>Students</h2>
              <ClassCheck data={data} />
              <SheetList
                data={data}
                onMove={(sheet, student, shared) =>
                  fix.open({
                    title: "Give this paper to another student",
                    description:
                      `This paper is now filed under ${studentLabel(sheet, shared)}. It will ` +
                      `belong to ${studentLabel(student, shared)} instead; any marks it already ` +
                      "has move with it, and the change is recorded.",
                    confirm: "Move the paper",
                    action: "move paper to student",
                    body: {
                      cohort_id: data.cohort_id,
                      submission_id: sheet.submission_id,
                      student_ref: student.student_ref,
                      actor: "teacher",
                    },
                  })
                }
                onRemove={(sheet, shared) =>
                  fix.open({
                    title: "Remove this paper",
                    description:
                      `The paper filed under ${studentLabel(sheet, shared, "no student")} is ` +
                      "removed from this class, with everything read from it. Upload the right " +
                      "scan afterwards and it is read again.",
                    confirm: "Remove the paper",
                    action: "remove paper",
                    body: { cohort_id: data.cohort_id, submission_id: sheet.submission_id },
                  })
                }
              />
              {parkedCount > 0 && (
                <p>
                  {parkedCount === 1 ? "1 paper is" : `${parkedCount} papers are`} parked for a
                  check —{" "}
                  <a href="#/parked" onClick={() => navigate("/parked")}>
                    open the parked papers
                  </a>
                  .
                </p>
              )}
              <p className="step-note">
                {data.parts.length === 0
                  ? "No scans uploaded yet."
                  : `Uploaded files: ${data.parts.join(", ")}.`}
              </p>
            </section>
            {fix.pending !== null && (
              <ConfirmDialog pending={fix.pending} onClose={fix.close} onDone={fix.finish} />
            )}

            {confirming !== null && (
              <ReadConfirmation
                snapshot={confirming}
                owed={unsentFiles(
                  confirming,
                  batchFits(batch.current, confirming, data.registry_epoch) ? batch.current : null,
                )}
                testName={versionName(confirming.version, context?.packages)}
                estimate={estimate}
                onRetryEstimate={(owed) => void price(confirming, owed)}
                onCancel={closeConfirm}
                onConfirm={() => send(confirming, data.registry_epoch)}
              />
            )}
          </>
        );
      }}
    </ReadScreen>
  );
}

/**
 * The read confirmation (FR-UI-56, FR-CONSOLE-97): the files it will send and what reading
 * them costs, for the snapshot taken when it opened. Esc or **Cancel** closes it and sends
 * nothing; **Read them** sends the snapshot once. The cost line never leaves the teacher at
 * a dead end: while it is being worked out, and when it cannot be, the dialog says so and
 * says what can be done — wait, try the estimate again, or read without one.
 */
function ReadConfirmation({
  snapshot,
  owed,
  testName,
  estimate,
  onRetryEstimate,
  onCancel,
  onConfirm,
}: {
  snapshot: ReadSnapshot;
  owed: ChosenFile[];
  testName: string;
  estimate: Estimate;
  onRetryEstimate: (owed: ChosenFile[]) => void;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const dialog = useDialogKeys(onCancel, false);
  const withTestPaper = owed.some((chosen) => chosen.kind === "assessment");
  const sheetCount = owed.filter((chosen) => chosen.kind === "sheet").length;
  const alreadySent = snapshot.files.length - owed.length;
  return (
    <dialog ref={dialog} role="dialog" aria-modal="true" aria-label="Read these papers" className="dialog">
      <h2>Read these papers</h2>
      <p>
        {withTestPaper ? "The test paper and " : ""}
        {plural(sheetCount, "answer sheet")} will be sent to the page reader set in this console's
        settings and checked against the test {testName} for class {snapshot.classId}. A paper
        that fails a check is parked
        for you to look at; a paper already read is skipped.
        {alreadySent > 0 &&
          (alreadySent === 1
            ? " 1 file was already sent and is not sent again."
            : ` ${alreadySent} files were already sent and are not sent again.`)}
      </p>
      {estimate.state === "pending" && (
        <p aria-label="Estimated cost">
          Estimating what reading these papers will cost… You can wait for the estimate, or
          read them now.
        </p>
      )}
      {estimate.state === "priced" && <p aria-label="Estimated cost">{estimate.text}</p>}
      {estimate.state === "failed" && (
        <p aria-label="Estimated cost" role="alert">
          The cost could not be estimated ({estimate.why}). Try the estimate again, or read
          them without an estimate.{" "}
          <button type="button" className="button button-small" onClick={() => onRetryEstimate(owed)}>
            Try the estimate again
          </button>
        </p>
      )}
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onCancel}>
          Cancel
        </button>
        <button type="button" className="button button-primary" onClick={onConfirm}>
          Read them
        </button>
      </div>
    </dialog>
  );
}

/** The check a teacher makes against their own class list (FR-CONSOLE-69): who is listed,
 * whose paper is in, and — by name — who has none yet. */
function ClassCheck({ data }: { data: PapersDoc }) {
  const summary = data.summary;
  if (summary === undefined) return null;
  return (
    <p className="hub-state" aria-label="Class check">
      {summary.with_paper} of {summary.listed} student{summary.listed === 1 ? "" : "s"} have a
      paper read.
      {summary.without_paper.length > 0
        ? ` No paper yet: ${summary.without_paper.join(", ")}.`
        : " Every student on the list has a paper."}
    </p>
  );
}

/** Every student with their paper, by name, and every paper with the two corrections it can
 * take: give it to the right student, or remove it so the right scan can be read. */
function SheetList({
  data,
  onMove,
  onRemove,
}: {
  data: PapersDoc;
  onMove: (sheet: PaperSheet, student: Student, shared: Set<string>) => void;
  onRemove: (sheet: PaperSheet, shared: Set<string>) => void;
}) {
  const shared = sharedNames(data.students);
  const sheets = data.sheets ?? [];
  const bySubmission = new Map(sheets.map((sheet) => [sheet.submission_id, sheet]));
  const students = [...data.students].sort((a, b) =>
    studentLabel(a, shared).localeCompare(studentLabel(b, shared), undefined, {
      sensitivity: "base",
    }));
  const withoutPaper = data.students.filter((student) => student.submission_id === null);
  const loose = sheets.filter(
    (sheet) => !data.students.some((student) => student.submission_id === sheet.submission_id),
  );
  const status = (sheet: PaperSheet | undefined) =>
    sheet === undefined
      ? { tone: "neutral" as const, label: "No paper yet" }
      : sheet.parked
        ? { tone: "warning" as const, label: sheetStatusLabel(sheet.status, true) }
        : { tone: "success" as const, label: sheetStatusLabel(sheet.status, false) };
  return (
    <>
      <DataTable
        caption="Students and their papers"
        rows={students}
        rowKey={(student) => student.student_ref}
        columns={[
          {
            key: "name",
            header: "Student",
            cell: (student) => <span className="step-name">{studentLabel(student, shared)}</span>,
            sortValue: (student) => studentLabel(student, shared),
          },
          {
            key: "paper",
            header: "Paper",
            cell: (student) => {
              const sheet =
                student.submission_id === null ? undefined : bySubmission.get(student.submission_id);
              const tone = status(sheet);
              return <StatusPill tone={tone.tone} label={tone.label} size="sm" />;
            },
          },
        ]}
        actions={(student) => {
          const sheet =
            student.submission_id === null ? undefined : bySubmission.get(student.submission_id);
          return sheet === undefined ? null : (
            <RowActions
              sheet={sheet}
              shared={shared}
              choices={withoutPaper}
              onMove={onMove}
              onRemove={onRemove}
            />
          );
        }}
        empty={<p className="step-note">No students on this class list yet.</p>}
      />
      {loose.length > 0 && (
        <details className="detail-expander" open>
          <summary>Papers not filed under a student ({loose.length})</summary>
          <ul className="rows-list">
            {loose.map((sheet) => (
              <li key={sheet.submission_id}>
                <span className="step-name">
                  {studentLabel(sheet, shared, "No student matched")}
                </span>
                <StatusPill tone={sheet.parked ? "warning" : "neutral"} label={sheetStatusLabel(sheet.status, sheet.parked)} size="sm" />
                {!sheet.graded && (
                  <Menu
                    label={`More actions for this paper`}
                    items={[{ label: "Remove paper", onSelect: () => onRemove(sheet, shared), danger: true }]}
                  />
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

/** A row's actions (VI-205): a ⋯ menu instead of repeated inline buttons. Assigning the
 * paper opens a small dialog that asks which student it belongs to. */
function RowActions({
  sheet,
  shared,
  choices,
  onMove,
  onRemove,
}: {
  sheet: PaperSheet;
  shared: Set<string>;
  choices: Student[];
  onMove: (sheet: PaperSheet, student: Student, shared: Set<string>) => void;
  onRemove: (sheet: PaperSheet, shared: Set<string>) => void;
}) {
  const [asking, setAsking] = useState(false);
  const [target, setTarget] = useState("");
  const chosen = choices.find((student) => student.student_ref === target);
  const items = [];
  if (sheet.matched === true && choices.length > 0) {
    items.push({ label: "Give to another student", onSelect: () => setAsking(true) });
  }
  if (sheet.graded !== true) {
    items.push({ label: "Remove paper", onSelect: () => onRemove(sheet, shared), danger: true });
  }
  return (
    <>
      {items.length > 0 && <Menu label="More actions for this paper" items={items} />}
      {asking && (
        <Dialog
          title="Give this paper to another student"
          onCancel={() => setAsking(false)}
          actions={
            <>
              <button type="button" className="button" onClick={() => setAsking(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="button button-primary"
                disabled={chosen === undefined}
                onClick={() => {
                  if (chosen !== undefined) {
                    setAsking(false);
                    onMove(sheet, chosen, shared);
                  }
                }}
              >
                Move the paper
              </button>
            </>
          }
        >
          <p>Choose the student this paper belongs to. Any marks it already has move with it.</p>
          <label htmlFor={`move-${sheet.submission_id}`}>This paper belongs to</label>
          <select
            id={`move-${sheet.submission_id}`}
            aria-describedby={formatIdFor(`move-${sheet.submission_id}`)}
            value={target}
            onChange={(event) => setTarget(event.target.value)}
          >
            <option value="">Choose the student…</option>
            {choices.map((student) => (
              <option key={student.student_ref} value={student.student_ref}>
                {studentLabel(student, shared)}
              </option>
            ))}
          </select>
          <FormatLine
            id={formatIdFor(`move-${sheet.submission_id}`)}
            spec="Choose the student this paper belongs to"
          />
        </Dialog>
      )}
    </>
  );
}
