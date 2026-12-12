/**
 * Choosing things (B.4): FileDropzone, ChoiceCards, Tabs, SegmentedControl.
 */

import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { FileText, Lock, Upload, X } from "lucide-react";

// --- FileDropzone -----------------------------------------------------------------------

export interface DroppedFile {
  name: string;
  size: number;
  status?: "queued" | "uploading" | "done" | "error";
}

/** "2 KB", "1.4 MB". */
export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * A large drop target with an upload icon, its title, the accepted types as chips and a
 * "Browse files" button. The native `<input type=file>` stays in the DOM, visually hidden,
 * with the `id` and accessible name the tests use (`#papers-test`, "Choose files to
 * upload"). The chosen files list below: type icon, name, size, status, remove.
 */
export function FileDropzone({
  id,
  label,
  title,
  accept,
  types,
  multiple = false,
  disabled = false,
  files = [],
  onFiles,
  onRemove,
  describedBy,
}: {
  id: string;
  /** The input's accessible name. */
  label: string;
  title: string;
  accept?: string;
  /** The accepted types as the teacher reads them ("PDF", "Word"). */
  types?: string[];
  multiple?: boolean;
  disabled?: boolean;
  files?: DroppedFile[];
  onFiles: (files: File[]) => void;
  onRemove?: (name: string) => void;
  describedBy?: string;
}) {
  const input = useRef<HTMLInputElement | null>(null);
  const [over, setOver] = useState(false);
  return (
    <div className="kit-dropzone-field">
      <div
        className={`kit-dropzone${over ? " kit-dropzone-over" : ""}${disabled ? " kit-dropzone-disabled" : ""}`}
        onDragOver={(event) => {
          if (disabled) return;
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          if (!disabled) onFiles(Array.from(event.dataTransfer.files));
        }}
      >
        <Upload size={24} aria-hidden="true" />
        <span className="kit-dropzone-title">{title}</span>
        {types !== undefined && types.length > 0 && (
          <span className="kit-dropzone-types">
            {types.map((type) => (
              <span key={type} className="chip">
                {type}
              </span>
            ))}
          </span>
        )}
        <button
          type="button"
          className="button button-secondary button-sm"
          disabled={disabled}
          onClick={() => input.current?.click()}
        >
          Browse files
        </button>
        <input
          ref={input}
          id={id}
          type="file"
          className="visually-hidden"
          aria-label={label}
          aria-describedby={describedBy}
          accept={accept}
          multiple={multiple}
          disabled={disabled}
          onChange={(event) => {
            onFiles(Array.from(event.target.files ?? []));
            event.target.value = "";
          }}
        />
      </div>
      {files.length > 0 && (
        <ul className="file-list">
          {files.map((file) => (
            <li key={file.name} className="file-row">
              <FileText size={16} aria-hidden="true" />
              <span className="file-name">{file.name}</span>
              <span className="file-size">{fileSize(file.size)}</span>
              {file.status !== undefined && <span className={`file-status file-${file.status}`}>{file.status}</span>}
              {onRemove !== undefined && (
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Remove ${file.name}`}
                  title={`Remove ${file.name}`}
                  onClick={() => onRemove(file.name)}
                >
                  <X size={14} aria-hidden="true" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// --- ChoiceCards ------------------------------------------------------------------------

export interface Choice {
  value: string;
  title: string;
  description?: string;
  icon?: ReactNode;
}

/**
 * Large radio cards for a consequential single choice (the consent class). A native radio
 * stays underneath (`input[name=…][value=…]`) for tests and keyboards. `locked` adds the
 * lock and "Can't be changed later" for an irreversible choice.
 */
export function ChoiceCards({
  name,
  legend,
  choices,
  value,
  onChange,
  locked = false,
  describedBy,
}: {
  name: string;
  legend: string;
  choices: Choice[];
  value: string | null;
  onChange: (value: string) => void;
  locked?: boolean;
  /** The id of the group's format line (FR-UI-36), linked from every radio. */
  describedBy?: string;
}) {
  return (
    <div className="choice-cards" role="radiogroup" aria-label={legend}>
      <span className="choice-legend">
        {legend}
        {locked && (
          <span className="choice-locked">
            <Lock size={14} aria-hidden="true" /> Can't be changed later
          </span>
        )}
      </span>
      {choices.map((choice) => (
        <label key={choice.value} className={`choice-card${value === choice.value ? " chosen" : ""}`}>
          <input
            type="radio"
            name={name}
            value={choice.value}
            checked={value === choice.value}
            aria-describedby={describedBy}
            onChange={() => onChange(choice.value)}
          />
          {choice.icon !== undefined && <span className="choice-icon" aria-hidden="true">{choice.icon}</span>}
          <span className="choice-text">
            <span className="choice-title">{choice.title}</span>
            {choice.description !== undefined && <span className="choice-description">{choice.description}</span>}
          </span>
        </label>
      ))}
    </div>
  );
}

// --- Tabs / SegmentedControl ------------------------------------------------------------

export interface TabSpec {
  id: string;
  label: string;
  count?: number;
}

/**
 * `role=tablist` with roving focus (arrow keys, Home/End); the panel below is labelled by its
 * tab. Used for sections of one screen (Results, Settings, Logs).
 */
export function Tabs({
  tabs,
  active,
  onChange,
  label,
  children,
}: {
  tabs: TabSpec[];
  active: string;
  onChange: (id: string) => void;
  label: string;
  children?: ReactNode;
}) {
  const base = useId();
  const onKey = (event: KeyboardEvent<HTMLDivElement>): void => {
    const at = tabs.findIndex((tab) => tab.id === active);
    const go = (index: number): void => {
      const next = tabs[(index + tabs.length) % tabs.length];
      if (next === undefined) return;
      onChange(next.id);
      document.getElementById(`${base}-tab-${next.id}`)?.focus();
    };
    if (event.key === "ArrowRight") go(at + 1);
    else if (event.key === "ArrowLeft") go(at - 1);
    else if (event.key === "Home") go(0);
    else if (event.key === "End") go(tabs.length - 1);
    else return;
    event.preventDefault();
  };
  return (
    <div className="tabs">
      <div role="tablist" aria-label={label} className="tab-list" onKeyDown={onKey}>
        {tabs.map((tab) => (
          <button
            key={tab.id}
            id={`${base}-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={tab.id === active}
            aria-label={tab.label}
            aria-controls={`${base}-panel`}
            tabIndex={tab.id === active ? 0 : -1}
            className={`tab${tab.id === active ? " tab-active" : ""}`}
            onClick={() => onChange(tab.id)}
          >
            {tab.label}
            {tab.count !== undefined && <span className="tab-count">{tab.count}</span>}
          </button>
        ))}
      </div>
      <div id={`${base}-panel`} role="tabpanel" aria-labelledby={`${base}-tab-${active}`} className="tab-panel">
        {children}
      </div>
    </div>
  );
}

/** A compact one-of-few choice (15 / 30 / 60 min): radio semantics, button looks. */
export function SegmentedControl({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: Array<{ value: string; label: string }>;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="segmented-control" role="radiogroup" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="radio"
          aria-checked={option.value === value}
          className={`segment-option${option.value === value ? " segment-chosen" : ""}`}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
