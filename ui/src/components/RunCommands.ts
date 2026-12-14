import type { PendingAction } from "./Confirm";

/** Shared command words and consequences for Jobs and Monitor (FR-UI-60). */
export const RUN_CONTROLS = [
  {
    slug: "pause-run", action: "pause run", label: "Pause", confirm: "Pause the run",
    description: "Grading will pause at its next safe point. Work already saved is kept.",
  },
  {
    slug: "resume-run", action: "resume run", label: "Resume", confirm: "Resume the run",
    description: "This queues the same run. Grading continues from the saved checkpoint when a worker picks it up.",
  },
  {
    slug: "stop-run", action: "stop run", label: "Stop", confirm: "Stop the run",
    description: "Grading will stop. Work already saved is kept, and the run can be resumed later.",
  },
  {
    slug: "cancel-run", action: "cancel run", label: "Cancel", confirm: "Cancel the run",
    description: "Grading will end. Marks already saved are kept, but this run cannot be resumed.",
  },
  {
    slug: "delete-run", action: "delete run", label: "Delete", confirm: "Delete the run",
    description: "This deletes the grading run and its grade data. It cannot be undone.",
  },
] as const;

export type RunControl = (typeof RUN_CONTROLS)[number];

/**
 * The monitor's control split (FR-UI-87, VI-103/230): one contextual primary — Pause while
 * the run works, Resume when it waits — with Stop and Cancel behind the ⋯ menu, and Delete
 * only while the run is stopped, as the menu's danger item. Every control is gated by the
 * server's own `available_actions`: the menu never offers a command the lifecycle would
 * refuse, so a finished run offers none of the four (VI-103's defect).
 */
export function runControlsFor(
  status: string | null,
  permitted: Iterable<string>,
): { primary: RunControl | null; menu: RunControl[] } {
  const allowed = new Set(permitted);
  const control = (slug: RunControl["slug"]): RunControl | undefined =>
    RUN_CONTROLS.find((candidate) => candidate.slug === slug);
  const primary =
    (allowed.has("pause-run") ? control("pause-run") : undefined) ??
    (allowed.has("resume-run") ? control("resume-run") : undefined) ??
    null;
  const menu: RunControl[] = [];
  const stop = control("stop-run");
  if (stop !== undefined && allowed.has("stop-run") && status !== "stopped") {
    menu.push(stop);
  }
  const cancel = control("cancel-run");
  if (cancel !== undefined && allowed.has("cancel-run")) {
    menu.push(cancel);
  }
  const remove = control("delete-run");
  if (remove !== undefined && status === "stopped" && allowed.has("delete-run")) {
    menu.push(remove);
  }
  return { primary, menu };
}

export function runCommandDialog(
  control: RunControl, cohortId: string | undefined, runId: string,
  revision: number | undefined, confirmation?: string,
): PendingAction {
  const nonce = typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return {
    title: `${control.confirm}?`,
    description: control.description,
    confirm: control.confirm,
    action: control.action,
    body: {
      cohort_id: cohortId,
      run_id: runId,
      command_id: `${runId}:${control.slug}:${nonce}`,
      expected_revision: revision ?? 0,
      ...(control.slug === "delete-run" ? { confirmation: confirmation ?? "" } : {}),
    },
  };
}
