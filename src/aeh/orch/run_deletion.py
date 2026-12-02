"""Release protection and run deletion, arbitrated in one cohort write path (design §4.8.5).

A run's results are **protected** once any of them has left or been made durable elsewhere: a
release marker written before a results read, an export or a validation promotion sends or
writes anything (`run_release`), a finalized or amended grade, or a blind sample. A run no
command has managed is protected by any grade at all, as is every run that held a grade when
this schema arrived: nothing recorded where those grades went.

A Delete of an unprotected, quiescent run, confirmed for the revision the teacher saw, removes
the run's disposable rows (its units, evidence, verdicts, scores, grades, narratives, review
items and run control) and leaves a tombstone with no content. It never touches papers,
documents, rosters, packages, other runs, the durable tier's audit, or blobs (which are shared
by content address). Both decisions take the cohort's write lock, so whichever commits first
wins (FR-ORCH-51, CT-ORCH-38).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from aeh.store import RunReleaseRefusedError
from aeh.store.run_fence import register_release_guard
from aeh.store.run_purge import RUN_PURGE_DELETES, RUN_PURGE_ORDER

from .errors import RunDeletedError, WorkLedgerError
from .run_control_statements import RUN_CONTROL_STATEMENTS, RUN_DELETION_STATEMENTS
from .run_control_types import (
    DELETABLE_STATES, DELETE, DELETED, CommandReceipt, RunKey, delete_confirmation,
)
from .run_fencing import LOGGER, Lifecycle, Projection, count_event, run_presence

#: How a release is recorded: a results read's first exposure, an export, a finalization or a
#: validation promotion. `legacy` is written only by the schema and by adoption.
RELEASE_KINDS = ("release", "export", "finalization", "promotion")

#: The run's disposable rows, in the order they are deleted (children before parents). The
#: statements are M-STORE's (`aeh.store.run_purge`): it owns every irreversible delete.
DELETION_ORDER = RUN_PURGE_ORDER

#: Run-scoped tables a deletion keeps: the tombstone is what remains of the run.
KEPT_ON_DELETION = frozenset({"run_tombstone"})

_UNKNOWN_TABLES = ("this cohort holds run-scoped rows in {names}, which run deletion does not "
                   "know; list each in aeh.orch.run_deletion.DELETION_ORDER")


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def tombstone_of(read: Any, run_id: str) -> Any | None:
    rows = read(RUN_DELETION_STATEMENTS["select_tombstone"], run_id=run_id)
    return rows[0] if rows else None


def tombstone_by_command(read: Any, command_id: str) -> Any | None:
    """The tombstone a Delete with this command id left, whichever run it deleted."""
    rows = read(RUN_DELETION_STATEMENTS["select_tombstone_by_command"], command_id=command_id)
    return rows[0] if rows else None


def refuse_if_deleted(read: Any, run_id: str) -> None:
    """Raise `RunDeletedError` when the run's tombstone exists."""
    tomb = tombstone_of(read, run_id)
    if tomb is not None:
        raise RunDeletedError(int(tomb["revision"]), str(tomb["deleted_at"]))


def protection_of(read: Any, run: Lifecycle) -> str | None:
    """Why the run's results are protected from its deletion, as a content-free code, or None."""
    row = read(RUN_DELETION_STATEMENTS["select_protection"], run_id=run.run_id)[0]
    if row["released"] is not None:
        return f"released_{row['released']}"
    if row["finalized"] is not None:
        return "finalized"
    if row["amended"] is not None:
        return "amended"
    if row["blind_sample"] is not None:
        return "blind_sample"
    if not run.managed and row["graded"] is not None:
        return "legacy"
    return None


def _active(read: Any, run: Lifecycle) -> bool:
    """A run no command manages may still be driven the old way: running, or holding leases."""
    if run.managed:
        return False
    return run.run_status == "running" or bool(
        read(RUN_DELETION_STATEMENTS["select_leased_unit"], run_id=run.run_id))


def delete_refusal(
    read: Any, run: Lifecycle, seen: Projection, key: RunKey, expected_revision: int,
    confirmation: str | None,
) -> str | None:
    """Why this Delete may not be accepted, or None. Checked in the order a teacher can act
    on: a stale view, a missing or wrong confirmation, a run still active, protected results."""
    if expected_revision != seen.revision:
        return "stale_revision"
    if confirmation is None:
        return "confirmation_required"
    if confirmation != delete_confirmation(key, expected_revision):
        return "confirmation_mismatch"
    if seen.state not in DELETABLE_STATES or _active(read, run):
        return "run_active"
    protection = protection_of(read, run)
    if protection is not None:
        count_event("delete_protected", protection)
        return "run_protected"
    return None


def deletable(read: Any, run: Lifecycle, seen: Projection) -> bool:
    """Whether a confirmed Delete would be accepted now: for `available_actions`."""
    return (seen.state in DELETABLE_STATES and not _active(read, run)
            and protection_of(read, run) is None)


def delete_rows(tx: Any, run_id: str) -> dict[str, int]:
    """Remove the run's disposable rows, and return how many each table lost.

    Refuses (`WorkLedgerError`, nothing deleted: the caller's transaction rolls back) when the
    cohort holds a run-scoped table this deletion does not know, so a later migration's table
    is never left behind silently."""
    scoped = {str(row["name"]) for row in
              tx.execute(RUN_DELETION_STATEMENTS["select_run_scoped_tables"])}
    unknown = scoped - set(DELETION_ORDER) - KEPT_ON_DELETION
    if unknown:
        raise WorkLedgerError(_UNKNOWN_TABLES.format(names=sorted(unknown)))
    counts: dict[str, int] = {}
    for table in DELETION_ORDER:
        if table not in scoped:
            continue
        tx.execute(RUN_PURGE_DELETES[table], run_id=run_id)
        counts[table] = int(tx.execute(RUN_DELETION_STATEMENTS["select_changes"])[0]["n"])
    return counts


def receipt_after_deletion(
    tomb: Any, key: RunKey, action: str, command_id: str, digest: str, now: datetime,
) -> CommandReceipt:
    """What any command addressed to a deleted run receives. The Delete itself, replayed with
    the same input, gets its own receipt back; anything else is refused and changes nothing."""
    revision = int(tomb["revision"])
    if tomb["command_id"] == command_id:
        if tomb["payload_digest"] == digest:
            return CommandReceipt(command_id, key, DELETE, "accepted", None, DELETED, revision,
                                  str(tomb["deleted_at"]))
        return CommandReceipt(command_id, key, action, "conflict", "command_id_reused", DELETED,
                              revision, _stamp(now))
    return CommandReceipt(command_id, key, action, "refused", "run_deleted", DELETED, revision,
                          _stamp(now))


def write_tombstone(
    tx: Any, run_id: str, command_id: str, digest: str, revision: int, actor_context: str,
    now: datetime,
) -> None:
    tx.execute(RUN_DELETION_STATEMENTS["insert_tombstone"], run_id=run_id,
               command_id=command_id, payload_digest=digest, revision=revision,
               actor_context=actor_context, deleted_at=_stamp(now))


def mark_legacy_release(tx: Any, run_id: str, now: datetime) -> None:
    """A run brought under command with grades already stored: nothing recorded where they
    went, so they protect it."""
    tx.execute(RUN_DELETION_STATEMENTS["mark_legacy_release"], run_id=run_id,
               recorded_at=_stamp(now))


def record_release(
    cohort: Any, run_id: str, artifact: str, revision: str, kind: str, now: datetime,
) -> bool:
    """Record one release of a run's results before it happens (FR-ORCH-51). True when this
    call wrote the marker; False when it already existed or the run is not managed.

    Raises `RunReleaseRefusedError` for a deleted or unknown run, and `WorkLedgerError` for a
    kind or name that is not one. Reads first and takes the write lock only for the first
    release of an artifact and revision, so repeated reads do not contend with drivers."""
    if kind not in RELEASE_KINDS:
        raise WorkLedgerError(f"{kind!r} is not a release kind; they are {RELEASE_KINDS}")
    for name, value in (("artifact", artifact), ("revision", revision)):
        if not isinstance(value, str) or not value or len(value) > 128:
            raise WorkLedgerError(f"a release names its {name} as a short non-empty string")
    params = {"run_id": run_id, "artifact": artifact, "result_revision": revision}
    managed, deleted = run_presence(cohort.query, run_id)
    if deleted:
        raise RunReleaseRefusedError("run_deleted")
    if not managed or cohort.query(RUN_DELETION_STATEMENTS["select_release_marker"], **params):
        return False
    with cohort.transaction() as tx:
        managed, deleted = run_presence(tx.execute, run_id)
        if deleted:
            raise RunReleaseRefusedError("run_deleted")
        if not tx.execute(RUN_CONTROL_STATEMENTS["select_lifecycle"], run_id=run_id):
            raise RunReleaseRefusedError("run_not_found")
        tx.execute(RUN_DELETION_STATEMENTS["insert_release_marker"], kind=kind,
                   recorded_at=_stamp(now), **params)
    count_event("release", kind)
    LOGGER.info("run results released: run=%s artifact=%s kind=%s", run_id, artifact, kind)
    return True


def _guard_release(cohort: Any, run_id: str, *, artifact: str, revision: str,
                   kind: str = "release") -> None:
    record_release(cohort, run_id, artifact, revision, kind, datetime.now(timezone.utc))


register_release_guard(_guard_release)
