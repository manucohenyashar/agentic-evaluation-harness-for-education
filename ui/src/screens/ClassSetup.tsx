import { useMemo, useState } from "react";
import { Lock, Plus } from "lucide-react";
import {
  postRead,
  type ClassRoster as ClassRosterDoc,
  type ClassRosterEntry,
  type ResultsScreen as ResultsDoc,
  type RosterEditorDoc,
  type RosterPreviewDoc,
  type Student,
} from "../api";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { FieldError, FormatLine, useFieldIds } from "../components/Field";
import { BusyButton, DisabledReason, isRefused, useReportedAction } from "../components/Outcome";
import {
  checkField,
  fillFieldFirst,
  fixFieldFirst,
  FORMAT_STUDENT_NAME,
  type FieldSpec,
} from "../wizard/vocabulary";
import { sharedNames, studentLabel, studentName } from "../studentNames";
import { ReadScreen } from "../components/ReadScreen";
import { useNavigate } from "../navigate";
import { useScreenRead } from "../useScreenRead";
import { useSelection } from "../selection";
import {
  Avatar,
  Button,
  ChoiceCards,
  DataTable,
  Dialog,
  Menu,
  SegmentedControl,
  StatusPill,
  plural,
  type Column,
  type MenuItem,
  type Tone,
} from "../components/ui";
import "../styles/screens/class-setup.css";

/**
 * The class setup screen (FR-UI-78, FR-UI-03b, FR-CONSOLE-42/53/63/64/65/69): a master–detail.
 * On the left, every stored class — choosing one is the row's primary click (it becomes the
 * class the console works with). On the right, the chosen class's students as a table: their
 * name the way the teacher knows them, whether their paper is in, and their lowest confidence
 * once the class's run has graded them. Each row's corrections (fix the spelling, take a
 * mistaken entry off) sit in its ⋯ menu, so six students show no row of buttons; deleting the
 * class is the danger item of the class's own ⋯ menu.
 *
 * **New class** opens a form dialog — typed or pasted names (`create class`) or a roster file
 * previewed before anything is written (`roster preview`, then `import roster file`). With no
 * class yet, the dialog is open from the start: making one is the only thing to do. The copy
 * the forms need (the consent classes, the paste rule, the optional-ID statement) is the roster
 * editor read's, so nothing here restates a rule the server owns. The consent class has no
 * default and is a locked choice: it can never be changed afterwards, so the teacher chooses it.
 */
export function ClassSetup({ classId }: { classId: string | null }) {
  const read = useScreenRead<ClassRosterDoc>("/api/v1/class-roster");
  const editor = useScreenRead<RosterEditorDoc>("/api/v1/roster-editor");
  const navigate = useNavigate();
  const [creating, setCreating] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  // One read as far as the screen is concerned: either read's failure is the screen's named
  // failure, and its retry retries both (CT-UI-04's recovery).
  const both = {
    data: read.data,
    error: read.error ?? editor.error,
    retry: () => {
      read.retry();
      editor.retry();
    },
  };
  return (
    <ReadScreen title="Set up a class" read={both}>
      {(data) => {
        // The chosen class in detail; with none chosen yet, the first class, so the
        // students are on the screen at once (choosing it is the row's click).
        const chosen = data.cohorts.find((cohort) => cohort.cohort_id === classId) ?? null;
        const shown = chosen ?? data.cohorts[0] ?? null;
        const dialogOpen = creating || (data.cohorts.length === 0 && !dismissed);
        const meaning = (cohort: ClassRosterEntry): string | null =>
          editor.data?.consent_classes.find((c) => c.value === cohort.consent_class)?.meaning ??
          null;
        return (
          <>
            <div className="class-toolbar">
              <p className="page-subtitle">Your classes and their students, by name.</p>
              <Button variant="primary" icon={<Plus size={16} aria-hidden="true" />}
                onClick={() => setCreating(true)}>
                New class
              </Button>
            </div>
            {data.cohorts.length === 0 ? (
              <p className="panel">No class exists yet. Make one with New class.</p>
            ) : (
              <div className="class-layout" data-width="wide">
                <nav className="class-list" aria-label="Classes">
                  <ul>
                    {data.cohorts.map((cohort) => {
                      const selected = cohort.cohort_id === classId;
                      return (
                        <li key={cohort.cohort_id}>
                          <button
                            type="button"
                            className={`class-row${selected ? " class-row-selected" : ""}`}
                            aria-current={selected ? "true" : undefined}
                            aria-label={`Work with class ${cohort.cohort_id}`}
                            onClick={() =>
                              navigate("/class", { class: cohort.cohort_id, run: null })}
                          >
                            <span className="class-row-name" data-field="class.name">
                              {cohort.cohort_id}
                            </span>
                            <span className="class-row-meta" data-field="class.student_count">
                              {plural(cohort.students.length, "student")}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </nav>
                {shown !== null ? (
                  <ClassDetail
                    key={shown.cohort_id}
                    cohort={shown}
                    selected={chosen !== null}
                    onChoose={() => navigate("/class", { class: shown.cohort_id, run: null })}
                    consentMeaning={meaning(shown)}
                    onChanged={read.retry}
                    onDeleted={() => {
                      read.retry();
                      navigate("/class", { class: null, run: null });
                    }}
                  />
                ) : null}
              </div>
            )}
            {dialogOpen && editor.data !== null && (
              <CreateClass
                editor={editor.data}
                onCancel={() => {
                  setCreating(false);
                  setDismissed(true);
                }}
                onCreated={(id) => {
                  setCreating(false);
                  read.retry();
                  navigate("/class", { class: id, run: null });
                }}
              />
            )}
          </>
        );
      }}
    </ReadScreen>
  );
}

/** The class name rule `create_cohort` enforces, said before the teacher types and checked
 * at the field (the server still refuses anything else, naming the rule). */
const CLASS_NAME: FieldSpec = {
  kind: "text",
  format: "Lower-case letters, digits, '-', '_' or '.', up to 64 characters — for example 7b-english",
  pattern: /^[a-z0-9._-]{1,64}$/,
};
const CONSENT_FORMAT: FieldSpec = {
  kind: "choice",
  format: "Choose one. This cannot be changed after the class is made",
};
const CLASS_FILE_ACCEPT = ".txt,.csv,.tsv,text/plain,text/csv";
const CLASS_FILE: FieldSpec = {
  kind: "file",
  format: "A class list file (.txt, .csv or .tsv), one student per line",
  accept: CLASS_FILE_ACCEPT,
};
const STUDENTS_TO_ADD: FieldSpec = {
  kind: "text",
  format: "One student's full name per line, as on the class list",
};
const STUDENT_NAME: FieldSpec = { kind: "text", format: FORMAT_STUDENT_NAME, maxLength: 200 };

/** The New class form dialog: the name, the locked consent choice, then the students — typed
 * or pasted, or a class list file previewed before anything is written. */
function CreateClass({
  editor,
  onCancel,
  onCreated,
}: {
  editor: RosterEditorDoc;
  onCancel: () => void;
  onCreated: (classId: string) => void;
}) {
  const [name, setName] = useState("");
  const [consent, setConsent] = useState<string | null>(editor.consent_default);
  const [source, setSource] = useState<"type" | "file">("type");
  const [paste, setPaste] = useState("");
  const [file, setFile] = useState<{ name: string; content: string } | null>(null);
  const [preview, setPreview] = useState<RosterPreviewDoc | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const { busy, run } = useReportedAction();
  const nameError = checkField(CLASS_NAME, name);
  const nameIds = useFieldIds(nameError);
  const consentIds = useFieldIds();
  const pasteIds = useFieldIds();
  const fileIds = useFieldIds();
  const pasteSpec: FieldSpec = { kind: "text", format: editor.paste.replace(/\.\s*$/, "") };

  const chooseFile = (picked: File | undefined): void => {
    setPreview(null);
    setPreviewError(null);
    setFile(null);
    if (picked === undefined) return;
    void picked.text().then((content) => {
      setFile({ name: picked.name, content });
      postRead<RosterPreviewDoc>("/api/v1/roster/preview", { content, name: picked.name }).then(
        setPreview,
        (failure: unknown) =>
          setPreviewError(failure instanceof Error ? failure.message : String(failure)),
      );
    });
  };

  const trimmed = name.trim();
  const reason =
    trimmed === ""
      ? fillFieldFirst("Class name")
      : nameError !== null
        ? fixFieldFirst("Class name")
        : consent === null
          ? fillFieldFirst("Whose work is this?")
          : source === "type"
            ? paste.trim() === "" ? fillFieldFirst("One student per line") : null
            : preview === null || !preview.ready
              ? fillFieldFirst("Class list file")
              : null;
  const ready = reason === null;

  const create = (): void => {
    if (!ready || consent === null) return;
    const body =
      source === "type"
        ? { class_id: trimmed, consent_class: consent, paste }
        : {
            class_id: trimmed,
            consent_class: consent,
            content: file?.content ?? "",
            name: file?.name ?? "",
          };
    void run(source === "type" ? "create class" : "import roster file", body, {
      ok: (result) => result.dispatched === true && !isRefused(result),
      said: () => `Class ${trimmed} is ready.`,
      onDone: () => onCreated(trimmed),
    });
  };

  return (
    <Dialog title="New class" variant="form" onCancel={onCancel} busy={busy}
      className="class-dialog">
      <form
        className="class-form"
        aria-label="Make a new class"
        onSubmit={(event) => {
          event.preventDefault();
          create();
        }}
      >
        <div className="class-field">
          <label htmlFor={nameIds.id}>Class name</label>
          <input
            {...nameIds.control}
            value={name}
            placeholder="e.g. 7b-english"
            onChange={(event) => setName(event.target.value.toLowerCase())}
            autoComplete="off"
          />
          <FormatLine id={nameIds.formatId} spec={CLASS_NAME} />
          <FieldError id={nameIds.errorId} error={nameError} />
        </div>
        <div className="class-field">
          <ChoiceCards
            name="consent"
            legend="Whose work is this?"
            locked
            describedBy={consentIds.formatId}
            value={consent}
            onChange={setConsent}
            choices={editor.consent_classes.map((choice) => ({
              value: choice.value,
              title: choice.meaning,
              icon: <Lock size={16} aria-hidden="true" />,
            }))}
          />
          <FormatLine id={consentIds.formatId} spec={CONSENT_FORMAT} />
        </div>
        {source === "type" ? (
          <div className="class-field">
            <label htmlFor={pasteIds.id}>One student per line</label>
            <textarea
              {...pasteIds.control}
              rows={6}
              value={paste}
              onChange={(event) => setPaste(event.target.value)}
            />
            <FormatLine id={pasteIds.formatId} spec={pasteSpec} />
            <p className="step-note">{editor.student_id_optional}</p>
            <Button variant="tertiary" onClick={() => setSource("file")}>
              Import a class list
            </Button>
          </div>
        ) : (
          <div className="class-field">
            <label htmlFor={fileIds.id}>Class list file</label>
            <input
              {...fileIds.control}
              type="file"
              accept={CLASS_FILE_ACCEPT}
              onChange={(event) => chooseFile(event.target.files?.[0])}
            />
            <FormatLine id={fileIds.formatId} spec={CLASS_FILE} />
            {previewError !== null && (
              <p role="alert" className="settings-error">
                The file could not be read: {previewError}
              </p>
            )}
            {preview !== null && <RosterPreview preview={preview} />}
            <Button variant="tertiary" onClick={() => setSource("type")}>
              Type or paste them
            </Button>
          </div>
        )}
        <div className="dialog-actions">
          <button type="button" className="button" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <BusyButton type="submit" className="button button-primary" disabled={!ready} busy={busy}>
            {busy ? "Making the class…" : "Make the class"}
          </BusyButton>
        </div>
        <DisabledReason reason={busy ? null : reason} />
      </form>
    </Dialog>
  );
}

/** What the class list file holds before anything is written: every student, and every
 * problem row with its line number, so one pass fixes the whole file. */
function RosterPreview({ preview }: { preview: RosterPreviewDoc }) {
  return (
    <div className="roster-preview" aria-label="What the file holds">
      <p className="step-note">
        {plural(preview.counts.students, "student")} found
        {preview.format_label !== null ? ` (${preview.format_label})` : ""}.
      </p>
      {preview.problems.length > 0 && (
        <ul className="rows-list">
          {preview.problems.map((problem, index) => (
            <li key={index} className="settings-error">
              {problem.line !== null ? `Line ${problem.line}: ` : ""}
              {problem.reason}
            </li>
          ))}
        </ul>
      )}
      {preview.rows.length > 0 && (
        <ul className="rows-list">
          {preview.rows.map((row) => (
            <li key={row.line}>
              <span className="step-name">{row.full_name}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

type Filter = "all" | "paper" | "nopaper" | "low";

interface Lowest {
  confidence: number;
  band: "high" | "medium" | "low" | null;
}

const BAND_TONE: Record<string, Tone> = { high: "success", medium: "info", low: "warning" };

/** Each student's lowest final confidence in the class's selected run, by student ref — only
 * when that run is this class's and only for lines the blind sample is not holding back. */
function useLowestConfidences(cohort: ClassRosterEntry): Map<string, Lowest> {
  const { runId } = useSelection();
  const graded = (cohort.graded_papers ?? 0) > 0 && runId !== null;
  const results = useScreenRead<ResultsDoc>(
    graded ? "/api/v1/results/screen" : null,
    graded ? { run_id: runId! } : undefined,
  );
  return useMemo(() => {
    const lowest = new Map<string, Lowest>();
    const doc = results.data;
    if (doc === null || doc.cohort_id !== cohort.cohort_id) return lowest;
    for (const student of doc.students) {
      if (student.student_ref === null || student.hidden_until_blind === true) continue;
      for (const line of student.criteria) {
        if (line.hidden_until_blind === true || line.confidence == null) continue;
        const known = lowest.get(student.student_ref);
        if (known === undefined || line.confidence < known.confidence) {
          lowest.set(student.student_ref, {
            confidence: line.confidence,
            band: line.confidence_band ?? null,
          });
        }
      }
    }
    return lowest;
  }, [results.data, cohort.cohort_id]);
}

/** One class in detail: the check against the teacher's own list, its students as a table
 * with a ⋯ menu per row, and the class's own ⋯ menu (Delete class, danger). */
function ClassDetail({
  cohort,
  selected,
  onChoose,
  consentMeaning,
  onChanged,
  onDeleted,
}: {
  cohort: ClassRosterEntry;
  selected: boolean;
  onChoose: () => void;
  consentMeaning: string | null;
  onChanged: () => void;
  onDeleted: () => void;
}) {
  const action = useActionState(onChanged);
  const [filter, setFilter] = useState<Filter>("all");
  const [renaming, setRenaming] = useState<Student | null>(null);
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const lowest = useLowestConfidences(cohort);
  const shared = sharedNames(cohort.students);
  const students = [...cohort.students].sort((a, b) =>
    studentName(a).localeCompare(studentName(b), undefined, { sensitivity: "base" }));
  const summary = cohort.summary;
  const deletable = cohort.deletable ?? true;
  const runs = cohort.runs ?? 0;

  const isLow = (student: Student): boolean => lowest.get(student.student_ref)?.band === "low";
  const counts = {
    all: students.length,
    paper: students.filter((s) => s.submission_id !== null).length,
    nopaper: students.filter((s) => s.submission_id === null).length,
    low: students.filter(isLow).length,
  };
  const options: Array<{ value: Filter; label: string }> = [
    { value: "all", label: `All ${counts.all}` },
    { value: "paper", label: `With paper ${counts.paper}` },
    { value: "nopaper", label: `No paper ${counts.nopaper}` },
    ...(lowest.size > 0 ? [{ value: "low" as Filter, label: `Low confidence ${counts.low}` }] : []),
  ];
  const shown = students.filter((student) =>
    filter === "paper" ? student.submission_id !== null
      : filter === "nopaper" ? student.submission_id === null
        : filter === "low" ? isLow(student) : true);

  const columns: Column<Student>[] = [
    {
      key: "student",
      header: "Student",
      field: "class.student.name",
      sortValue: (s) => studentName(s).toLowerCase(),
      cell: (s) => (
        <span className="class-student">
          <Avatar name={studentName(s)} size="sm" />
          <span>{studentLabel(s, shared)}</span>
        </span>
      ),
    },
    {
      key: "paper",
      header: "Paper",
      field: "class.student.paper",
      sortValue: (s) => (s.submission_id === null ? 0 : 1),
      cell: (s) =>
        s.submission_id === null
          ? <StatusPill tone="neutral" label="No paper yet" size="sm" />
          : <StatusPill tone="success" label="Paper read" size="sm" />,
    },
    {
      key: "lowest",
      header: "Lowest confidence",
      numeric: true,
      field: "class.student.lowest_confidence",
      sortValue: (s) => lowest.get(s.student_ref)?.confidence ?? 2,
      cell: (s) => {
        const own = lowest.get(s.student_ref);
        if (own === undefined) return "—";
        return (
          <StatusPill
            tone={own.band !== null ? BAND_TONE[own.band] ?? "neutral" : "neutral"}
            label={`${Math.round(own.confidence * 100)}%`}
            size="sm"
          />
        );
      },
    },
  ];

  const classItems: MenuItem[] = [
    {
      label: "Delete class", danger: true, disabled: !deletable,
      reason: deletable
        ? undefined
        : "A class can be deleted only after its papers and grades are removed.",
      onSelect: () => setDeleting(true),
    },
  ];

  return (
    <section className="panel class-detail" aria-label={`Class ${cohort.cohort_id}`}>
      <div className="class-detail-head">
        <h2>
          Class {cohort.cohort_id}
          {selected && <StatusPill tone="info" label="Selected" size="sm" />}
        </h2>
        <div className="class-detail-actions">
          {!selected && (
            <Button variant="primary" onClick={onChoose}>Work with this class</Button>
          )}
          <Button onClick={() => setAdding(true)}>Add students</Button>
          <Menu label={`More actions for class ${cohort.cohort_id}`} items={classItems} />
        </div>
      </div>
      {summary !== undefined && (
        <p className="hub-state" aria-label="Class check" data-field="class.summary">
          {plural(summary.listed, "student")} on the list ·{" "}
          {plural(summary.with_paper, "paper")} read
          {summary.without_paper.length > 0
            ? ` · no paper yet: ${summary.without_paper.join(", ")}`
            : summary.listed > 0
              ? " · every student has a paper"
              : ""}
        </p>
      )}
      {consentMeaning !== null && (
        <p className="step-note" data-field="class.consent">
          <Lock size={12} aria-hidden="true" /> Whose work this is: {consentMeaning}
        </p>
      )}
      {!deletable && (
        // FR-CONSOLE-69: said before the teacher asks, so a delete is never a dead end.
        <p className="step-note refusal-shape">
          <strong>This class cannot be deleted.</strong>{" "}
          {runs > 0
            ? "It has been graded, and its results stay under Past tests. " +
              "To start again, make a new class with New class."
            : "It holds papers. Remove its papers on the Load papers screen, then delete it."}
        </p>
      )}
      <SegmentedControl
        label="Show students"
        options={options}
        value={filter}
        onChange={(value) => setFilter(value as Filter)}
      />
      <div data-field="class.students">
        <DataTable
          caption="Students"
          columns={columns}
          rows={shown}
          rowKey={(s) => s.student_ref}
          empty="No student matches this filter."
          actions={(s) => {
          const label = studentLabel(s, shared);
          const items: MenuItem[] = [
            { label: "Correct name", onSelect: () => setRenaming(s) },
          ];
          if (s.submission_id === null) {
            items.push({
              label: "Take off list",
              onSelect: () =>
                action.open({
                  title: "Take this student off the list",
                  description:
                    `${label} will no longer be on the list of class ${cohort.cohort_id}. ` +
                    "A student whose paper is already in cannot be taken off: move or remove " +
                    "the paper first.",
                  confirm: "Take off the list",
                  action: "remove student",
                  body: { cohort_id: cohort.cohort_id, student_ref: s.student_ref },
                }),
            });
          }
          return <Menu label={`More actions for ${label}`} items={items} />;
        }}
        />
      </div>
      {renaming !== null && (
        <RenameStudent
          classId={cohort.cohort_id}
          student={renaming}
          label={studentLabel(renaming, shared)}
          onClose={() => setRenaming(null)}
          onDone={() => {
            setRenaming(null);
            onChanged();
          }}
        />
      )}
      {adding && (
        <AddStudents
          classId={cohort.cohort_id}
          onClose={() => setAdding(false)}
          onDone={() => {
            setAdding(false);
            onChanged();
          }}
        />
      )}
      {deleting && (
        <DeleteClass
          classId={cohort.cohort_id}
          onClose={() => setDeleting(false)}
          onDone={() => {
            setDeleting(false);
            onDeleted();
          }}
        />
      )}
      {action.pending !== null && (
        <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
      )}
    </section>
  );
}

/** Correct a misspelt name (`rename student`), in a form dialog. */
function RenameStudent({
  classId,
  student,
  label,
  onClose,
  onDone,
}: {
  classId: string;
  student: Student;
  label: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [name, setName] = useState(student.full_name ?? "");
  const { busy, run } = useReportedAction();
  const nameError = checkField(STUDENT_NAME, name);
  const ids = useFieldIds(nameError);
  const reason =
    name.trim() === "" ? fillFieldFirst("Correct the name")
      : nameError !== null ? fixFieldFirst("Correct the name") : null;
  const save = (): void => {
    void run(
      "rename student",
      { cohort_id: classId, student_ref: student.student_ref, full_name: name },
      {
        ok: (result) => result.dispatched === true && !isRefused(result),
        said: (result) => result.detail || "Name corrected.",
        onDone,
      },
    );
  };
  return (
    <Dialog title={`Correct the name of ${label}`} variant="form" onCancel={onClose} busy={busy}>
      <form
        className="class-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (reason === null) save();
        }}
      >
        <div className="class-field">
          <label htmlFor={ids.id}>Correct the name</label>
          <input {...ids.control} value={name} onChange={(event) => setName(event.target.value)} />
          <FormatLine id={ids.formatId} spec={STUDENT_NAME} />
          <FieldError id={ids.errorId} error={nameError} />
        </div>
        <div className="dialog-actions">
          <button type="button" className="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
          <BusyButton type="submit" className="button button-primary" disabled={reason !== null}
            busy={busy}>
            Save
          </BusyButton>
        </div>
        <DisabledReason reason={busy ? null : reason} />
      </form>
    </Dialog>
  );
}

/** Late students for an existing class (`add students`, FR-CONSOLE-42): the same paste rule
 * as a new class, appended to its list. */
function AddStudents({
  classId,
  onClose,
  onDone,
}: {
  classId: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [paste, setPaste] = useState("");
  const { busy, run } = useReportedAction();
  const ids = useFieldIds();
  const label = "Students to add, one per line";
  const add = (): void => {
    void run("add students", { cohort_id: classId, paste }, {
      ok: (result) => result.dispatched === true && !isRefused(result),
      said: () => `Students added to ${classId}.`,
      onDone,
    });
  };
  return (
    <Dialog title={`Add students to ${classId}`} variant="form" onCancel={onClose} busy={busy}>
      <div className="class-field">
        <label htmlFor={ids.id}>{label}</label>
        <textarea
          {...ids.control}
          rows={4}
          value={paste}
          onChange={(event) => setPaste(event.target.value)}
        />
        <FormatLine id={ids.formatId} spec={STUDENTS_TO_ADD} />
      </div>
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onClose} disabled={busy}>
          Cancel
        </button>
        <BusyButton
          className="button button-primary"
          disabled={paste.trim() === ""}
          busy={busy}
          onClick={add}
        >
          Add them
        </BusyButton>
      </div>
      <DisabledReason reason={!busy && paste.trim() === "" ? fillFieldFirst(label) : null} />
    </Dialog>
  );
}

/** Deleting a class (`purge cohort`): its students, papers and marks are removed for good.
 * The store refuses while the class's evidence has not been saved for validation, and the
 * refusal is shown as refused. The teacher types the class name to confirm — a purge cannot
 * be undone, so one click is not enough. */
function DeleteClass({
  classId,
  onClose,
  onDone,
}: {
  classId: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [typed, setTyped] = useState("");
  const { busy, run } = useReportedAction();
  const ids = useFieldIds();
  const purge = (): void => {
    void run("purge cohort", { cohort_id: classId }, {
      ok: (result) => result.dispatched === true && !isRefused(result),
      said: () => `Class ${classId} was deleted.`,
      onDone,
    });
  };
  const confirmSpec: FieldSpec = {
    kind: "text",
    format: `The class name exactly as it is written: ${classId}`,
  };
  return (
    <Dialog title={`Delete class ${classId}`} variant="danger" onCancel={onClose} busy={busy}>
      <p className="settings-error">
        Deleting removes this class and its list of students for good. It cannot be undone.
        Type the class name to confirm.
      </p>
      <div className="class-field">
        <label htmlFor={ids.id}>Type the class name to confirm</label>
        <input
          {...ids.control}
          value={typed}
          autoComplete="off"
          onChange={(event) => setTyped(event.target.value)}
        />
        <FormatLine id={ids.formatId} spec={confirmSpec} />
      </div>
      <div className="dialog-actions">
        <button type="button" className="button" onClick={onClose} disabled={busy}>
          Cancel
        </button>
        <BusyButton
          className="button button-danger button-md"
          disabled={typed !== classId}
          busy={busy}
          onClick={purge}
        >
          Delete the class
        </BusyButton>
      </div>
      <DisabledReason
        reason={!busy && typed !== classId ? `Type “${classId}” above to confirm.` : null}
      />
    </Dialog>
  );
}
