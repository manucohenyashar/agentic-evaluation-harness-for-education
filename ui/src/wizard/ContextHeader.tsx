/**
 * The top bar (FR-UI-71, amends FR-CONSOLE-48 / FR-UI-10): the brand, the context breadcrumb
 * **Class ▸ Test ▸ Grading run**, the job indicator, Help and the overflow menu, on one line
 * no taller than 64 px. Each breadcrumb segment shows its current value with its status pill
 * inside it and opens a popover holding the native `<select id="switcher-*">` and its
 * FR-UI-36 format line. Switching only changes the address (`CT-UI-09`: never a POST on
 * selection change) and the hash carries only the opaque refs (`CT-UI-07`); choosing a class
 * re-resolves the test and the run to that class's newest (FR-UI-72).
 */

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ChevronDown, ChevronRight, CircleHelp, Loader, Menu as MenuIcon } from "lucide-react";
import type { ContextDoc } from "../api";
import { FormatLine, formatIdFor } from "../components/Field";
import { Menu } from "../components/ui/Menu";
import { useNavigate } from "../navigate";
import { runLabel } from "../screens/PastTests";
import { chooseClass, hasOpenDraft, ledgerEntries, newestRunFirst, type Selection } from "./derivation";
import { EntityBadge } from "./StateBadge";
import { packageLabel } from "./vocabulary";
import { BRAND_NAME } from "../brand";
import { Wordmark } from "../brand/Brand";

export interface ContextHeaderProps {
  context: ContextDoc | null;
  selection: Selection;
  /** Patches the selection; a null value drops that ref from the address. */
  onSelection: (patch: Partial<Record<"class" | "package" | "run", string | null>>) => void;
  /** Opens the help drawer (FR-UI-75) over whatever screen is showing. */
  onHelp: () => void;
  /** True while the drawer is open — the button then says the drawer can be closed. */
  helpOpen?: boolean;
  /** How many background jobs are running now, or null before the jobs read answers. */
  runningJobs?: number | null;
  /** Opens the phone navigation drawer (below 768 px only). */
  onNav?: () => void;
}

interface SwitcherOption {
  value: string;
  label: string;
}

/** One breadcrumb segment: a pill button naming the current value, and its popover. */
function Segment({
  id,
  label,
  options,
  value,
  current,
  badge,
  onChange,
  disabled,
  className,
}: {
  id: string;
  label: string;
  options: SwitcherOption[];
  value: string;
  current: string;
  badge: ReactNode;
  onChange: (value: string) => void;
  disabled: boolean;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const popoverId = useId();
  const root = useRef<HTMLDivElement | null>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;
    root.current?.querySelector<HTMLSelectElement>("select")?.focus();
    const onDown = (event: PointerEvent): void => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent): void => {
      if (event.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className={`crumb${className ? ` ${className}` : ""}`} ref={root} data-field={`header.${id.replace("switcher-", "")}`}>
      <button
        ref={trigger}
        type="button"
        className="crumb-button"
        aria-expanded={open}
        aria-controls={popoverId}
        aria-label={`${label}: ${current}`}
        onClick={() => setOpen(!open)}
      >
        <span className="crumb-label">{label}</span>
        <span className="crumb-value">{current}</span>
        {badge}
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      <div id={popoverId} className="crumb-popover" hidden={!open}>
        <label className="switcher-label" htmlFor={id}>
          {label}
        </label>
        <select
          id={id}
          className="switcher"
          aria-describedby={formatIdFor(id)}
          value={value}
          disabled={disabled || options.length === 0}
          onChange={(event) => {
            onChange(event.target.value);
            setOpen(false);
          }}
        >
          {options.length === 0 ? <option value="">None yet</option> : null}
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <FormatLine id={formatIdFor(id)} spec={`Choose the ${label.toLowerCase()} to work with`} />
      </div>
    </div>
  );
}

/** "9 Dec · ENG7-READ-01": the run's segment label, short so the bar never wraps. */
function shortRunLabel(run: Parameters<typeof runLabel>[0]): string {
  const [, test = "", date = ""] = runLabel(run).split(" · ");
  return [date, test].filter((part) => part !== "").join(" · ");
}

export function ContextHeader({
  context,
  selection,
  onSelection,
  onHelp,
  helpOpen = false,
  runningJobs = null,
  onNav,
}: ContextHeaderProps) {
  const navigate = useNavigate();
  const classes = context === null ? [] : ledgerEntries(context);
  const packages = context?.packages ?? [];
  // FR-UI-72: only the class in hand's runs, newest first — a run of another class is never
  // offered (Past tests lists every run of every class).
  const runs = newestRunFirst(context?.runs ?? []).filter(
    (run) => selection.classId === null || run.cohort_id === selection.classId,
  );

  const classOptions: SwitcherOption[] = classes.map((entry) => ({
    value: entry.cohort_id,
    label: entry.label,
  }));
  const packageOptions: SwitcherOption[] = packages.map((entry, index) => ({
    value: entry.package_id,
    label: packageLabel(entry.package_id, entry.version_count, index, packages.length),
  }));
  const runOptions: SwitcherOption[] = runs.map((entry) => ({
    value: entry.run_id,
    label: runLabel(entry),
  }));

  const selectedClass = classes.find((entry) => entry.cohort_id === selection.classId) ?? null;
  const packageIndex = packages.findIndex((entry) => entry.package_id === selection.packageId);
  const selectedPackage = packages[packageIndex] ?? null;
  const selectedRun = runs.find((entry) => entry.run_id === selection.runId) ?? null;

  const packageName =
    selectedPackage === null
      ? "None yet"
      : packageLabel(selectedPackage.package_id, selectedPackage.version_count, packageIndex, packages.length) +
        (hasOpenDraft(selectedPackage) ? " · Draft" : "");

  const chooseClassValue = (value: string): void => {
    if (context === null || value === "") {
      onSelection({ class: null });
      return;
    }
    const next = chooseClass(context, selection, value);
    if (next.classId !== value) return; // an unknown class leaves the selection unchanged
    onSelection({ class: next.classId, package: next.packageId, run: next.runId });
  };

  const jobs = runningJobs ?? 0;

  return (
    <header className="context-header topbar" data-field="topbar.context">
      <button type="button" className="icon-button nav-toggle" aria-label="Open navigation" onClick={onNav}>
        <MenuIcon size={18} aria-hidden="true" />
      </button>
      <a className="context-home" href="#/" aria-label={`${BRAND_NAME} home`}>
        <Wordmark />
      </a>
      <div className="switchers crumbs" role="group" aria-label="What the screen is reading">
        <Segment
          id="switcher-class"
          label="Class"
          options={classOptions}
          value={selection.classId ?? ""}
          current={selectedClass?.label ?? "None yet"}
          badge={selectedClass !== null && <EntityBadge state={selectedClass.state} />}
          disabled={context === null}
          onChange={chooseClassValue}
        />
        <ChevronRight size={14} aria-hidden="true" className="crumb-sep" />
        <Segment
          id="switcher-package"
          label="Test package"
          className="crumb-wide"
          options={packageOptions}
          value={selection.packageId ?? ""}
          current={packageName}
          badge={selectedPackage !== null && <EntityBadge state={selectedPackage.state} />}
          disabled={context === null}
          onChange={(value) => onSelection({ package: value === "" ? null : value })}
        />
        <ChevronRight size={14} aria-hidden="true" className="crumb-sep crumb-wide" />
        <Segment
          id="switcher-run"
          label="Grading run"
          className="crumb-wide"
          options={runOptions}
          value={selection.runId ?? ""}
          current={selectedRun === null ? "None yet" : shortRunLabel(selectedRun)}
          badge={selectedRun !== null && <EntityBadge state={selectedRun.state} />}
          disabled={context === null}
          onChange={(value) => onSelection({ run: value === "" ? null : value })}
        />
      </div>
      <span className="topbar-spacer" />
      {jobs > 0 && (
        <a className="job-indicator" href="#/jobs" data-field="header.jobs">
          <Loader size={14} aria-hidden="true" />
          {jobs === 1 ? "1 job running" : `${jobs} jobs running`}
        </a>
      )}
      {/* FR-UI-101: the running-jobs count is always in the read model, even when it is
       * zero; the visible indicator above is absent at zero (TC-UI-65), so the census hook
       * names the count without adding a second visual control. */}
      <span className="visually-hidden" data-field="topbar.running_jobs">
        {jobs === 1 ? "1 job running" : `${jobs} jobs running`}
      </span>
      <button
        type="button"
        className="button help-button"
        aria-expanded={helpOpen}
        onClick={onHelp}
      >
        <CircleHelp size={16} aria-hidden="true" />
        {helpOpen ? "Close help" : "Help"}
      </button>
      <span className="topbar-more">
        <Menu
          label="More"
          items={[
            { label: "Settings", onSelect: () => navigate("/settings") },
            { label: "System status", onSelect: () => navigate("/status") },
            { label: "Logs", onSelect: () => navigate("/logs") },
            { label: "About", onSelect: () => navigate("/help") },
          ]}
        />
      </span>
    </header>
  );
}
