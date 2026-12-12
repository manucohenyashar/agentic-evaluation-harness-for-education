import { useEffect, useRef, useState } from "react";
import { BookOpen, CircleHelp } from "lucide-react";
import { fetchManual, fetchManuals, type ManualsIndexDoc } from "../api";
import { QaPanel } from "../screens/Help";
import type { HelpContext } from "../api";
import "../styles/screens/help.css";

/**
 * The help-everywhere side panel (FR-UI-21, design delta §3.3.11): it opens over any
 * screen and carries the manuals index, the current screen's own manual section where the
 * console's operating manual names one, and the grounded Q&A box — the ask tagged with the
 * asking screen's identity and the object refs it is reading (`FR-HELP-06`, and nothing
 * more than that travels: `CT-UI-07`). Nothing here posts and nothing is stored; the panel
 * is presentational state of the shell.
 */

/** The console's own operating manual — where a screen's "how do I use this" section lives. */
const OPERATING_MANUAL = "console-operating-tutorial";

/** Which section of the operating manual names each screen. A screen the manual does not
 * name shows no section link — nothing is fabricated to fill the slot. */
const SCREEN_SECTIONS: Array<[route: string, keyword: string]> = [
  ["/", "the screen map"],
  ["/class", "make the class"],
  ["/package", "make the test package"],
  ["/package/review", "make the test package"],
  ["/package/examples", "make the test package"],
  ["/papers", "load the papers and start the run"],
  ["/parked", "parked papers"],
  ["/run", "load the papers and start the run"],
  ["/monitor", "load the papers and start the run"],
  ["/jobs", "the rest of the sidebar"],
  ["/issues", "when something goes wrong"],
  ["/logs", "when something goes wrong"],
  ["/review", "review, finalize, amend"],
  ["/results", "review, finalize, amend"],
  ["/settings", "the rest of the sidebar"],
  ["/past", "review, finalize, amend"],
];

/** The screen id the ask's context carries: the route as a slug, with the parameterized
 * routes collapsed to their page. Whitespace-free, as `aeh/help/context.py` requires. */
function screenIdOf(route: string): string {
  if (route.startsWith("/results/students/") || route === "/results/whole-grade") {
    return "results";
  }
  if (route === "/review/blind") {
    return "review";
  }
  const id = route.replace(/^\//, "").replace(/\//g, "-");
  return id === "" ? "wizard-home" : id;
}

function sectionFor(route: string): string | null {
  for (const [prefix, keyword] of SCREEN_SECTIONS) {
    if (route === prefix || route.startsWith(`${prefix}/`)) {
      return keyword;
    }
  }
  return null;
}

interface ScreenSection {
  manualId: string;
  manualTitle: string;
  anchor: string;
  heading: string;
}

export function HelpPanel({
  route,
  refs,
  onClose,
}: {
  route: string;
  refs: string[];
  onClose: () => void;
}) {
  const [manuals, setManuals] = useState<ManualsIndexDoc | null>(null);
  const [manualsError, setManualsError] = useState<string | null>(null);
  const [section, setSection] = useState<ScreenSection | null>(null);
  const [sectionError, setSectionError] = useState<string | null>(null);

  const screenId = screenIdOf(route);
  const context: HelpContext = {
    screen: screenId,
    refs: refs.filter((ref) => ref.trim() !== "" && !/\s/.test(ref)),
  };

  useEffect(() => {
    const controller = new AbortController();
    fetchManuals(controller.signal).then(
      (answer) => {
        if (controller.signal.aborted) return;
        setManuals(answer);
        setManualsError(null);
      },
      (failure: unknown) => {
        if (controller.signal.aborted) return;
        setManuals(null);
        setManualsError(failure instanceof Error ? failure.message : String(failure));
      },
    );
    const keyword = sectionFor(route);
    if (keyword !== null) {
      fetchManual(OPERATING_MANUAL, controller.signal).then(
        (manual) => {
          if (controller.signal.aborted) return;
          const heading = manual.toc.find((entry) =>
            entry.heading.toLowerCase().includes(keyword),
          );
          setSection(
            heading === undefined
              ? null
              : {
                  manualId: manual.manual_id,
                  manualTitle: manual.title,
                  anchor: heading.anchor,
                  heading: heading.heading,
                },
          );
          setSectionError(null);
        },
        (failure: unknown) => {
          // A failed read is named, not silent — "no section" and "could not read" must
          // not look the same (CT-UI-04).
          if (!controller.signal.aborted) {
            setSection(null);
            setSectionError(failure instanceof Error ? failure.message : String(failure));
          }
        },
      );
    } else {
      setSection(null);
      setSectionError(null);
    }
    return () => controller.abort();
    // `route` is the dependency: the section follows the screen the panel sits over.
  }, [route]);

  // FR-UI-75: focus moves into the drawer on open, Tab stays inside it, and on close focus
  // returns to whatever opened it (the Help button).
  const panelRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();
    return () => {
      const back = opener ?? document.querySelector<HTMLElement>("button.help-button");
      back?.focus();
    };
  }, []);
  useEffect(() => {
    const onTab = (event: KeyboardEvent): void => {
      const panel = panelRef.current;
      if (event.key !== "Tab" || panel === null) return;
      if (document.querySelector("dialog[open]") !== null) return;
      const items = [...panel.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
      )];
      if (items.length === 0) return;
      const first = items[0]!;
      const last = items[items.length - 1]!;
      const inside = panel.contains(document.activeElement);
      if (event.shiftKey && (!inside || document.activeElement === first)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (!inside || document.activeElement === last)) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onTab);
    return () => document.removeEventListener("keydown", onTab);
  }, []);

  // FR-UI-75: Esc closes the drawer, unless a dialog above it takes the key first.
  useEffect(() => {
    const onKey = (event: KeyboardEvent): void => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (document.querySelector("dialog[open]") !== null) return;
      onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <>
    {/* The scrim: a click outside the drawer closes it (FR-UI-75). */}
    <div className="help-scrim" aria-hidden="true" onClick={onClose} />
    <aside className="help-panel" aria-label="Help" ref={panelRef}>
      <div className="help-panel-head">
        <h2>
          <CircleHelp size={18} aria-hidden="true" /> Help
        </h2>
        <button type="button" className="icon-button" aria-label="Close" title="Close" onClick={onClose} ref={closeRef}>
          <span aria-hidden="true">✕</span>
        </button>
      </div>
      {section !== null && (
        <p className="help-panel-section">
          <BookOpen size={14} aria-hidden="true" /> This screen's manual section:{" "}
          <a href={`/manuals/${encodeURIComponent(section.manualId)}#${section.anchor}`}>
            {section.heading}
          </a>
          <span className="help-panel-manual-title"> — in {section.manualTitle}</span>
        </p>
      )}
      {section === null && sectionError !== null && (
        <p role="alert" className="help-panel-section">
          The console could not read this screen's manual section ({sectionError}).
        </p>
      )}
      <nav className="help-panel-manuals" aria-label="The manuals">
        <h3>The manuals</h3>
        {manualsError !== null && (
          <p role="alert">The console could not read the manuals list ({manualsError}).</p>
        )}
        {manuals !== null && (
          <ul>
            {manuals.manuals.map((manual) => (
              <li key={manual.manual_id}>
                <a href={`/manuals/${encodeURIComponent(manual.manual_id)}`}>{manual.title}</a>
              </li>
            ))}
          </ul>
        )}
      </nav>
      <QaPanel context={context} compact />
    </aside>
    </>
  );
}
