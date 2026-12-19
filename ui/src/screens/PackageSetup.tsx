import { useState } from "react";
import { ChevronDown } from "lucide-react";
import {
  fetchAuthoringDraft,
  fileToBase64,
  performAction,
  type ActionResult,
  type ContextDoc,
  type PackageEntry,
  type PackageRecordDoc,
  type PackageSetup as PackageSetupDoc,
  type TestRubricsDoc,
} from "../api";
import { PackageRecord } from "../components/Agreement";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { FormatLine, formatIdFor } from "../components/Field";
import { BusyButton, useSingleFlight } from "../components/Outcome";
import { ReadScreen } from "../components/ReadScreen";
import {
  Button,
  DateText,
  Dialog,
  FileDropzone,
  Menu,
  ProgressRing,
  StatusPill,
  plural,
  type MenuItem,
} from "../components/ui";
import { packageName, versionName } from "../wizard/vocabulary";
import { useScreenRead } from "../useScreenRead";
import { useNavigate } from "../navigate";
import { startFreshAction } from "./PackageAuthor";
import "../styles/screens/package-hub.css";

const IMPORT_FORMAT =
  "A backup another console exported, or a test file another teacher shared";

/**
 * The test package hub (FR-UI-79, FR-UI-03a). The header's **New test ▾** is the screen's one
 * primary: from your documents, an empty test, or a file another console or teacher made.
 * Every published test is a card — its questions, its points, the day it was published and how
 * well it has been marked — with **See the questions and rubrics**, **Mark examples** and a
 * ⋯ menu holding **Export backup**. A draft in progress is its own card with its steps and the
 * publish control (FR-UI-05: present but disabled over a blocked gate, TC-UI-03). No card
 * announces the absence of something (VI-061).
 */
export function PackageSetup({ context }: { context: ContextDoc | null }) {
  // Every published test, as the shell's context feed lists them: what a run can grade
  // against, shown whether or not a run exists yet.
  const published = (context?.packages ?? []).filter((p) => p.published_version !== null);
  const navigate = useNavigate();
  const read = useScreenRead<PackageSetupDoc>("/api/v1/package-setup");
  const action = useActionState(read.retry);
  const [importing, setImporting] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [naming, setNaming] = useState(false);
  // FR-CONSOLE-111: the new test chosen while an unfinished draft still stands.
  const [startAfter, setStartAfter] = useState<(() => void) | null>(null);

  // A new test never opens the last attempt: an unfinished draft is continued or discarded
  // first. A console that cannot answer does not hold the teacher up.
  const startNew = (go: () => void): void => {
    fetchAuthoringDraft().then(
      (doc) => {
        const unfinished = doc.unfinished ?? [];
        if (unfinished.length === 0) go();
        else {
          const fresh = startFreshAction(unfinished);
          setStartAfter(() => go);
          action.open({
            ...fresh,
            title: "You have an unfinished draft",
            description: `Continue where you left off, or start fresh. ${fresh.description}`,
            detail: (
              <p>
                {unfinished.map((id) => (
                  <Button
                    key={id}
                    variant="secondary"
                    onClick={() => {
                      action.close();
                      navigate("/package/review", { package: id });
                    }}
                  >
                    {`Continue ${packageName(id)}`}
                  </Button>
                ))}
              </p>
            ),
          });
        }
      },
      go,
    );
  };

  const openPublish = (): void => {
    if (read.data === null || read.data.draft === null) {
      return;
    }
    // The confirmation names what it does out of the API's own document (FR-UI-05):
    // the draft and the version the flip locks, and the body posts the draft's package
    // id — the offer and the action work on the same package, never the fallback's.
    const draft = read.data.draft;
    action.open({
      title: "Publish this package",
      description:
        `Publishing locks the draft of ${packageName(draft.package_id)} in a single ` +
        "step, and records you as " +
        "the approver. The run then grades against this version.",
      confirm: "Publish",
      action: "publish package",
      body: { actor: "operator", package_id: draft.package_id },
    });
  };

  const newTest: MenuItem[] = [
    { label: "From documents", onSelect: () => startNew(() => navigate("/package/author")) },
    { label: "Empty", onSelect: () => startNew(() => setNaming(true)) },
    { label: "Import file", onSelect: () => setImporting(true) },
  ];

  return (
    <ReadScreen title="Set up a test package" read={read}>
      {(data) => (
        <div className="package-hub" data-width="default">
          <div className="package-toolbar">
            <p className="page-subtitle">
              {data.current_version_id
                ? `The run grades against ${versionName(data.current_version_id)}.`
                : "Your tests: the questions, the rubric and how well each has been marked."}
            </p>
            <div className="package-toolbar-actions">
              <Button variant="secondary" onClick={() => setImporting(true)}>
                Import the test
              </Button>
              <Menu
                label="New test"
                items={newTest}
                triggerClass="button button-primary menu-trigger new-test-trigger"
                trigger={
                  <>
                    New test <ChevronDown size={16} aria-hidden="true" />
                  </>
                }
              />
            </div>
          </div>
          {/* The direct-file path: a file chosen here (or dropped on the page by a script)
              before the dialog opens is carried into it, so the pinned `#import-backup`
              locator answers whether or not the dialog is open. Only one of the two inputs
              is in the DOM at a time, so the id stays unique. */}
          {!importing && (
            <>
              {/* The pinned `#import-backup` stays reachable from the menu flow; the label
               * is programmatic here and visible in the Import dialog. */}
              <label htmlFor="import-backup" className="visually-hidden">Test file</label>
              <input
                id="import-backup"
                type="file"
                className="visually-hidden"
                tabIndex={-1}
                accept=".aehpkg,.toml"
                aria-label="Test file"
                aria-describedby={formatIdFor("import-backup")}
                onChange={(event) => setImportFile(event.target.files?.[0] ?? null)}
              />
              <FormatLine id={formatIdFor("import-backup")} spec={IMPORT_FORMAT} />
            </>
          )}
          {data.draft !== null && (
            <section className="kit-card package-draft" aria-label="The draft in progress">
              <h2 className="card-title">The draft of {packageName(data.draft.package_id)}</h2>
              <ul className="steps">
                {data.draft.steps.map((step) => (
                  <li key={step.step_id} className={step.blocking ? "step step-blocking" : "step"}>
                    <span className="step-name">{step.name}</span>
                    {step.blocking && <span className="badge">Blocking</span>}
                    <span className="step-state">
                      {step.done ? "done" : step.available ? "waiting on you" : "not available"}
                    </span>
                    {step.note !== "" && <span className="step-note">{step.note}</span>}
                  </li>
                ))}
              </ul>
              {data.draft.ready_to_publish ? (
                <button type="button" className="button button-primary" onClick={openPublish}>
                  Publish the draft version
                </button>
              ) : (
                <button type="button" className="button button-primary" disabled>
                  Publish the draft version
                </button>
              )}
            </section>
          )}
          {published.length > 0 && (
            <section aria-label="Published tests" className="package-cards"
              data-field="package.tests">
              <h2 className="section-title">Published tests</h2>
              <div className="package-card-grid">
                {published.map((p) => (
                  <PublishedCard key={p.package_id} entry={p} packages={context?.packages} />
                ))}
              </div>
            </section>
          )}
          {/* FR-UI-43: each published test's record — how well it has been marked so far. */}
          {published.map((p) =>
            p.published_version_id === null ? null : (
              <PackageRecord
                key={p.published_version_id}
                versionId={p.published_version_id}
                name={packageName(p.package_id)}
              />
            ),
          )}
          {importing && (
            <ImportDialog
              initial={importFile}
              onCancel={() => {
                setImporting(false);
                setImportFile(null);
              }}
              onDone={(result) => {
                setImporting(false);
                setImportFile(null);
                action.finish(result);
              }}
            />
          )}
          {naming && (
            <EmptyTestDialog
              onCancel={() => setNaming(false)}
              onStart={(title) => {
                setNaming(false);
                action.open({
                  title: "Start an empty draft",
                  description:
                    `The console writes an empty draft named ${title} — no questions and no ` +
                    "grading points yet. The editor is where you add them.",
                  confirm: "Start the empty draft",
                  action: "draft package from scratch",
                  body: { title },
                  said: `An empty draft named ${title} is ready in the editor.`,
                });
              }}
            />
          )}
          {action.pending !== null && (
            <ConfirmDialog
              pending={action.pending}
              onClose={action.close}
              onDone={(result) => {
                const scratch = action.pending?.action === "draft package from scratch";
                const fresh = action.pending?.action === "discard draft package";
                action.finish(result);
                if (fresh && result.refused !== true && result.error === undefined) {
                  startAfter?.();
                }
                if (scratch && result.refused !== true && result.error === undefined) {
                  navigate("/package/edit");
                }
              }}
            />
          )}
        </div>
      )}
    </ReadScreen>
  );
}

/** "version 1" → "v1": the card's compact version, beside the test's name. */
function shortVersion(label: string | null): string | null {
  if (label === null) return null;
  return label.replace(/^version\s+/i, "v");
}

/**
 * One published test as a card (FR-UI-79): its name and version, how many questions and
 * points, the day it was published, and how well it has been marked (the record's blind
 * answers against the headline's minimum, as a ring and a pill). Its actions: the two kept
 * links, and ⋯ **Export backup** — the `.aehpkg` download.
 */
function PublishedCard({ entry, packages }: { entry: PackageEntry; packages?: PackageEntry[] }) {
  const navigate = useNavigate();
  const test = useScreenRead<TestRubricsDoc>("/api/v1/packages/test", { package: entry.package_id });
  const versionId = entry.published_version_id;
  const record = useScreenRead<PackageRecordDoc>(
    versionId === null ? null : "/api/v1/packages/record",
    versionId === null ? undefined : { package_version_id: versionId },
  );
  const name = packageName(entry.package_id);
  const doc = test.data;
  const version =
    shortVersion(doc?.package_version ?? null) ??
    versionName(entry.published_version_id, packages);
  const items: MenuItem[] =
    versionId === null
      ? []
      : [
          {
            label: "Export backup",
            onSelect: () => {
              const query = new URLSearchParams({ package_version: versionId, format: "aehpkg" });
              window.location.assign(`/api/v1/packages/readable?${query.toString()}`);
            },
          },
        ];
  return (
    <article className="kit-card package-card" aria-label={`${name} ${version}`}>
      <div className="card-head">
        <h3 className="card-title">
          <span data-field="package.name">{name}</span>{" "}
          <span className="package-version" data-field="package.version">
            {version}
          </span>
        </h3>
        {items.length > 0 && <Menu label={`More actions for ${name}`} items={items} />}
      </div>
      {doc === null ? (
        <p className="step-note">{test.error !== null ? "The test could not be read." : "Reading the test."}</p>
      ) : (
        <dl className="package-facts">
          <div>
            <dt>Questions</dt>
            <dd data-field="package.questions">{plural(doc.questions.length, "question")}</dd>
          </div>
          <div>
            <dt>Points</dt>
            <dd data-field="package.points">
              {doc.total_points === null ? "—" : plural(doc.total_points, "point")}
            </dd>
          </div>
          <div>
            <dt>Published</dt>
            <dd data-field="package.published">
              <DateText value={doc.approved_on} dateOnly />
            </dd>
          </div>
        </dl>
      )}
      <Quality record={record.data} />
      <div className="card-foot package-card-actions">
        {/* FR-UI-61: a published test — authored here or imported from a backup — is
            always readable: its questions and rubrics. */}
        <a
          className="button button-secondary"
          href="#/package/view"
          onClick={(event) => {
            event.preventDefault();
            navigate("/package/view", { package: entry.package_id });
          }}
        >
          See the questions and rubrics
        </a>
        {/* FR-UI-44: the marked examples step, per published test. */}
        <a
          className="button button-tertiary"
          href={`#/package/examples?package=${encodeURIComponent(entry.package_id)}`}
          onClick={(event) => {
            event.preventDefault();
            navigate("/package/examples", { package: entry.package_id });
          }}
        >
          Mark examples
        </a>
      </div>
    </article>
  );
}

/** The card's quality: blind answers collected toward the headline's minimum (FR-UI-43). */
function Quality({ record }: { record: PackageRecordDoc | null }) {
  if (record === null) return null;
  const enough = !record.too_few;
  return (
    <div className="package-quality" data-field="package.quality">
      <ProgressRing
        done={Math.min(record.blind_labels, record.min_n_for_headline)}
        total={record.min_n_for_headline}
        label="Blind answers collected"
      />
      <StatusPill
        tone={enough ? "success" : record.blind_labels === 0 ? "neutral" : "warning"}
        label={
          enough
            ? "Enough marking to rely on"
            : record.blind_labels === 0
              ? "Not marked yet"
              : "Too few marks yet"
        }
        size="sm"
      />
    </div>
  );
}

/**
 * The import dialog (FR-UI-79, design delta §3.2.3): a FileDropzone keeping `#import-backup`,
 * and **Import**, which posts the "export/import package" control. A backup goes through
 * M-PKG's own all-or-nothing import; a test file is built and published through M-PKG's own
 * build door. A corrupt, altered or already-present test is refused with the reason, and
 * nothing is written.
 */
function ImportDialog({
  initial,
  onCancel,
  onDone,
}: {
  initial: File | null;
  onCancel: () => void;
  onDone: (result: ActionResult) => void;
}) {
  const [file, setFile] = useState<File | null>(initial);
  const { busy, start } = useSingleFlight();
  const isTestFile = file !== null && file.name.toLowerCase().endsWith(".toml");
  const run = (): void => {
    if (file === null) return;
    void start(async () => {
      const content = await fileToBase64(file);
      try {
        const result = await performAction("export/import package", {
          content_base64: content,
          name: file.name,
        });
        onDone(result);
      } catch (failure: unknown) {
        onDone({
          action: "export/import package",
          error: failure instanceof Error ? failure.message : String(failure),
        });
      }
    });
  };
  return (
    <Dialog
      title="Import a test"
      variant="form"
      onCancel={onCancel}
      busy={busy}
      actions={
        <>
          <button type="button" className="button button-secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <BusyButton className="button button-primary" busy={busy} disabled={file === null} onClick={run}>
            Import
          </BusyButton>
        </>
      }
    >
      <p>
        {file === null
          ? "A test another console exported, or a test file another teacher shared — the questions and rubrics, with no answer papers in it."
          : isTestFile
            ? `The test in ${file.name} is added to this console as a published test with its questions and rubrics, ready to mark with. A test that is already here is never overwritten.`
            : `The test in ${file.name} is added to this console as a published test, exactly as it was exported. A test that is already here is never overwritten.`}
      </p>
      <label htmlFor="import-backup">Test file</label>
      <FileDropzone
        id="import-backup"
        label="Test file"
        title="Drop the test file here"
        accept=".aehpkg,.toml"
        types={["Backup", "Test"]}
        describedBy={formatIdFor("import-backup")}
        files={file === null ? [] : [{ name: file.name, size: file.size }]}
        onFiles={(files) => setFile(files[0] ?? null)}
        onRemove={() => setFile(null)}
      />
      <FormatLine id={formatIdFor("import-backup")} spec={IMPORT_FORMAT} />
    </Dialog>
  );
}

/** New test ▾ → Empty: the test's name, then the confirmation that writes the empty draft. */
function EmptyTestDialog({
  onCancel,
  onStart,
}: {
  onCancel: () => void;
  onStart: (title: string) => void;
}) {
  const [title, setTitle] = useState("");
  const trimmed = title.trim();
  const reason = trimmed === "" ? "Type the test's name first." : trimmed.length > 80 ? "Use at most 80 characters." : null;
  return (
    <Dialog
      title="Start an empty test"
      variant="form"
      onCancel={onCancel}
      actions={
        <>
          <button type="button" className="button button-secondary" onClick={onCancel}>
            Cancel
          </button>
          <Button variant="primary" disabled={reason !== null} reason={reason} onClick={() => onStart(trimmed)}>
            Next
          </Button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="empty-test-title">Test name</label>
        <input
          id="empty-test-title"
          type="text"
          value={title}
          maxLength={80}
          aria-describedby={formatIdFor("empty-test-title")}
          onChange={(event) => setTitle(event.target.value)}
        />
        <FormatLine id={formatIdFor("empty-test-title")} spec="1 to 80 characters, for example Reading check, term 2" />
      </div>
    </Dialog>
  );
}
