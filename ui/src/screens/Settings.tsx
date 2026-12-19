import { useEffect, useState, type FormEvent } from "react";
import { Copy } from "lucide-react";
import { type ConfigDoc, type SettingRow } from "../api";
import { ConfirmDialog, useActionState } from "../components/Confirm";
import { describedBy, FormatLine, formatIdFor } from "../components/Field";
import { DisabledReason } from "../components/Outcome";
import { IconButton } from "../components/ui";
import {
  checkField,
  FORMAT_CHOOSE_ONE,
  pleaseEnter,
  type FieldSpec,
} from "../wizard/vocabulary";
import { ReadScreen } from "../components/ReadScreen";
import { useScreenRead } from "../useScreenRead";
import "../styles/screens/settings.css";

/**
 * The settings page (FR-UI-20, FR-CONF-34/35): the configuration projection rendered —
 * every setting with its teacher label and the value in force, the editable subset as
 * guided forms, everything else read-only, which is the truth. The form posts the
 * enumerated `update configuration` control — never the file — keyed by the row's own
 * setting id, behind its confirmation (CT-UI-09). A secret's row says whether one is
 * configured and never a value (CT-CONF-19), and no key name from the configuration file
 * appears anywhere on the page (CT-CONF-19, CT-CONSOLE-31).
 *
 * WP-19: the page is split into four sections — Models, Grading thresholds, Budget and
 * Advanced — with a section rail beside the stacked content, so every setting stays in one
 * visible page while the rail names the four groups. Each model field carries a friendly
 * role name and a monospace id line with a Copy button. The Save/Discard bar is sticky and
 * appears only while the form differs from the projection.
 */

type Edits = Record<string, string>;

type SectionId = "models" | "thresholds" | "budget" | "advanced";

const SECTIONS: ReadonlyArray<{ id: SectionId; label: string }> = [
  { id: "models", label: "Models" },
  { id: "thresholds", label: "Grading thresholds" },
  { id: "budget", label: "Budget" },
  { id: "advanced", label: "Advanced" },
];

/** The backup page readers: the only models that may be left empty. */
const BACKUP_READER = "page_reader_backup_";

/** A model setting whose value is the `provider|build` identity the run freezes. The judge
 * seats are model rows too, though only the grader chain is editable. */
function isModelRow(row: SettingRow): boolean {
  return row.field.endsWith("_model")
    || row.field.startsWith(BACKUP_READER)
    || row.field.startsWith("judge_seat_")
    || row.field.startsWith("escalation_judge_seat_");
}

/** The delta's four sections (FR-UI-92). Anything the projection adds later lands in
 * Advanced, so no setting can fall off the page unclassified. */
function sectionOf(row: SettingRow): SectionId {
  if (isModelRow(row)) {
    return "models";
  }
  if (row.field === "decision_engine"
    || row.field === "decision_confidence_gate"
    || row.field === "decision_citation_gate"
    || row.field === "decision_citation_question_limit"
    || row.field === "decision_token_bytes_ratio"
    || row.field === "ui_confidence_low_below") {
    return "thresholds";
  }
  if (row.field === "cost_ceiling"
    || row.field === "cost_currency"
    || row.field === "second_opinion_budget"
    || row.field === "random_extra_grader_sample") {
    return "budget";
  }
  return "advanced";
}

/** A setting's one definition (FR-UI-36): the format line shown under its field and the
 * client-side check read the same spec. The write path re-validates every edit against the
 * loader's own rules, and its refusal is the outcome the page shows. */
function settingSpec(row: SettingRow): FieldSpec {
  if (row.type === "choice") {
    return { kind: "choice", format: FORMAT_CHOOSE_ONE };
  }
  if (row.type === "number") {
    if (row.field === "cost_ceiling") {
      return { kind: "decimal", format: "An amount in US dollars, for example 5 or 12.50", min: 0 };
    }
    if (row.field.endsWith("_gate")) {
      return { kind: "decimal", format: "A number from 0 to 1, for example 0.8", min: 0, max: 1 };
    }
    if (row.field === "decision_citation_question_limit") {
      return { kind: "whole_number", min: 1, max: 26 };
    }
    if (row.field === "decision_token_bytes_ratio") {
      return { kind: "whole_number", min: 1, max: 8 };
    }
    return { kind: "decimal", format: "A number, for example 3 or 0.5" };
  }
  if (row.field.endsWith("_model") || row.field.startsWith(BACKUP_READER)) {
    return {
      kind: "text",
      format: row.field.startsWith(BACKUP_READER)
        ? "One model, written as provider|build. It reads a paper the page reader before it could not. Leave empty for none"
        : "One model, written as provider|build",
      pattern: /^[^;|]*\S[^;|]*(\|[^;|]*\S[^;|]*)+$/,
    };
  }
  return { kind: "text", format: "Plain text" };
}

/** An edit's refusal at the field: an unchanged value is never refused, an emptied one is. */
function validateEdit(row: SettingRow, value: string): string | null {
  if (value === row.value) {
    return null;
  }
  const spec = settingSpec(row);
  if (value.trim() === "" && row.field.startsWith(BACKUP_READER)) {
    return null;
  }
  return value.trim() === "" ? pleaseEnter(spec) : checkField(spec, value);
}

/** The model's pinned identity, shown as a monospace line with its own Copy button. */
function CopyIdLine({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  const copy = (): void => {
    if (navigator.clipboard === undefined) {
      setCopied(false);
      return;
    }
    void navigator.clipboard.writeText(value).then(
      () => {
        setCopied(true);
        window.setTimeout(() => setCopied(false), 2000);
      },
      () => setCopied(false),
    );
  };
  return (
    <span className="settings-id-line">
      <code className="settings-id">{value === "" ? "Not set" : value}</code>
      <IconButton label="Copy id" onClick={copy}>
        <Copy size={14} aria-hidden="true" />
      </IconButton>
      {copied && (
        <span className="settings-copied" role="status">
          Copied
        </span>
      )}
    </span>
  );
}

function EditRow({
  row,
  draft,
  error,
  onChange,
}: {
  row: SettingRow;
  draft: string;
  error: string | null;
  onChange: (value: string) => void;
}) {
  const id = `setting-${row.field}`;
  const invalid = error !== null;
  const linked = describedBy(id, error);
  const model = isModelRow(row);
  return (
    <div className={`settings-row${invalid ? " settings-row-error" : ""}`}>
      <label htmlFor={id}>{row.label}</label>
      {row.type === "choice" && row.choices.length > 0 ? (
        <select id={id} aria-describedby={linked} value={draft} onChange={(event) => onChange(event.target.value)}>
          {row.choices.map((choice) => (
            <option key={choice} value={choice}>
              {choice}
            </option>
          ))}
        </select>
      ) : row.type === "number" ? (
        <input
          id={id}
          type="text"
          inputMode="decimal"
          aria-describedby={linked}
          value={draft}
          aria-invalid={invalid || undefined}
          onChange={(event) => onChange(event.target.value)}
        />
      ) : (
        <input
          id={id}
          type="text"
          aria-describedby={linked}
          value={draft}
          aria-invalid={invalid || undefined}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
      {model && <CopyIdLine value={row.value} />}
      <FormatLine id={formatIdFor(id)} spec={settingSpec(row)} />
      {error !== null && (
        <p id={`${id}-error`} className="settings-error field-invalid" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

function valueLabel(row: SettingRow): string {
  if (row.type === "secret") {
    return row.configured ? "Configured ✓" : "Not configured";
  }
  return row.value === "" ? "—" : row.value;
}

/** A setting the console only reports: its label and the value in force. A model row keeps
 * its Copy id button beside the value, so the id line is copyable without editing. */
function ReadRow({ row }: { row: SettingRow }) {
  return (
    <div className="settings-row">
      <dt>{row.label}</dt>
      <dd>
        <span className="settings-read-value">{valueLabel(row)}</span>
        {isModelRow(row) && row.value !== "" && (
          <IconButton label="Copy id" onClick={() => copyText(row.value)}>
            <Copy size={14} aria-hidden="true" />
          </IconButton>
        )}
      </dd>
    </div>
  );
}

function copyText(value: string): void {
  if (navigator.clipboard === undefined) {
    return;
  }
  void navigator.clipboard.writeText(value).catch(() => undefined);
}

export function Settings() {
  const read = useScreenRead<ConfigDoc>("/api/v1/config");
  const action = useActionState(read.retry);
  const [draft, setDraft] = useState<Edits>({});
  const [active, setActive] = useState<SectionId>("models");

  // A fresh read (the retry after a save) resets the draft to what the projection says,
  // so the form never keeps an edit the page no longer shows.
  useEffect(() => {
    setDraft({});
  }, [read.data]);

  return (
    <ReadScreen title="Settings" read={read}>
      {(data) => {
        const editable = data.settings.filter((row) => row.editable);
        const errors = new Map<string, string>(
          editable
            .map((row) => [row.field, validateEdit(row, draft[row.field] ?? row.value)] as const)
            .filter(([, error]) => error !== null) as [string, string][],
        );
        const changed = editable.filter((row) => (draft[row.field] ?? row.value) !== row.value);
        const anyError = errors.size > 0;

        const grouped: Record<SectionId, SettingRow[]> = {
          models: [], thresholds: [], budget: [], advanced: [],
        };
        for (const row of data.settings) {
          grouped[sectionOf(row)].push(row);
        }

        const submit = (event: FormEvent): void => {
          event.preventDefault();
          if (changed.length === 0 || anyError) {
            return;
          }
          const edits: Edits = {};
          for (const row of changed) {
            edits[row.field] = draft[row.field] ?? row.value;
          }
          action.open({
            title: "Change these settings",
            description:
              `You are about to change ${changed.length === 1 ? "1 setting" : `${changed.length} settings`}: ` +
              changed.map((row) => row.label).join(", ") +
              ". The console rechecks every value before it writes anything; a refused value changes nothing.",
            confirm: "Change",
            action: "update configuration",
            body: { edits },
          });
        };

        return (
          <>
            <p className="page-subtitle">
              How this console grades. Changes apply to the next grading run; finished runs keep the
              settings they used.
            </p>
            {editable.length === 0 ? (
              <p>No setting can be changed here.</p>
            ) : (
              <form className="settings-form" onSubmit={submit}>
                <section className="settings-fixed" data-field="settings.fields" aria-label="Every setting">
                  <div className="settings-layout">
                    <nav className="settings-tabs" aria-label="Settings sections">
                      {SECTIONS.map((section) => (
                        <button
                          key={section.id}
                          type="button"
                          className={`settings-tab${active === section.id ? " settings-tab-active" : ""}`}
                          aria-current={active === section.id ? "true" : undefined}
                          aria-selected={active === section.id}
                          onClick={() => {
                            setActive(section.id);
                            document.getElementById(`settings-${section.id}`)?.scrollIntoView({
                              behavior: "smooth",
                              block: "start",
                            });
                          }}
                        >
                          {section.label}
                        </button>
                      ))}
                    </nav>
                    <div className="settings-sections">
                      {SECTIONS.map((section) => {
                        const rows = grouped[section.id];
                        const editableRows = rows.filter((row) => row.editable);
                        const readRows = rows.filter((row) => !row.editable);
                        return (
                          <section
                            key={section.id}
                            id={`settings-${section.id}`}
                            className="settings-section"
                            aria-label={section.label}
                          >
                            <h2>{section.label}</h2>
                            {editableRows.map((row) => (
                              <EditRow
                                key={row.field}
                                row={row}
                                draft={draft[row.field] ?? row.value}
                                error={errors.get(row.field) ?? null}
                                onChange={(value) => setDraft({ ...draft, [row.field]: value })}
                              />
                            ))}
                            {readRows.length > 0 && (
                              <dl className="settings-list">
                                {readRows.map((row) => (
                                  <ReadRow key={row.field} row={row} />
                                ))}
                              </dl>
                            )}
                          </section>
                        );
                      })}
                    </div>
                  </div>
                </section>
                {changed.length > 0 && (
                  <div className="settings-save-bar" role="region" aria-label="Unsaved changes">
                    <span className="settings-unsaved">
                      {changed.length} unsaved {changed.length === 1 ? "change" : "changes"}
                    </span>
                    <button type="button" className="button" onClick={() => setDraft({})}>
                      Discard the changes
                    </button>
                    <button
                      type="submit"
                      className="button button-primary"
                      disabled={anyError}
                    >
                      Save the changes
                    </button>
                    <DisabledReason reason={anyError ? "Fix the settings marked in red first." : null} />
                  </div>
                )}
              </form>
            )}
            {editable.length === 0 && (
              <section className="settings-fixed" data-field="settings.fields" aria-label="Every setting">
                <dl className="settings-list">
                  {data.settings.map((row) => (
                    <ReadRow key={row.field} row={row} />
                  ))}
                </dl>
              </section>
            )}
            {action.pending !== null && (
              <ConfirmDialog pending={action.pending} onClose={action.close} onDone={action.finish} />
            )}
          </>
        );
      }}
    </ReadScreen>
  );
}
