"""Reading uploaded papers from the console (live-test blocker B4, design delta §3.2.3).

The papers upload is "the existing PDF scan staging path, multi-file, with the paper check
naming rejections in plain language and parking what fails". Before this module the upload
route staged the scan's chunks and recorded its file name, and nothing ever read it: reading
the papers took `aeh ingest` in a terminal. This module is the missing half, and it adds no
write path of its own — the upload stays the one non-control mutation the API carries
(`FR-CONSOLE-04`), and the read is `aeh ingest`'s own door (`aeh.pipeline.read_uploaded_paper`
over `ingest_files`), so the console and the command line read a paper identically.

The shape follows the authoring draft job (`authoring_actions`):

* **Checked before a byte is staged.** An upload that asks to be read names its class, the
  published test version it is read against and whether it is the test paper or an answer
  sheet; an unknown class or version, or a class whose consent forbids this profile's
  page reader (`FR-CONF-08`), is refused before the body is read.
* **No long work in the request handler** (`FR-CONSOLE-04`): the handler queues the staged
  file and returns. One worker thread per class drains that class's queue in arrival order —
  so the test paper the screen sends first is read before the sheets that need it — opening
  its own store (a SQLite connection belongs to its thread).
* **Progress is a job** (`ADR-47`): one `paper_intake` job per worker, its `done`/`total`
  counting files and its `current` line naming the last file and what the check said. Files
  queued while the worker runs join its job; the next upload after it finishes starts a new
  one. The jobs registry is console memory; the papers' state is the submission rows.

* **A keyed upload is read once per registry epoch** (`FR-CONSOLE-103`, §4.8.7): an upload
  that names an `operation_key` (with an optional per-file `file_key`) and the
  `registry_epoch` it was prepared against is accepted at most once for that key. A replay of
  the same class, test, kind and verified file digest is acknowledged with the first receipt
  and queues nothing; the same key with anything else is a conflict and queues nothing; a
  key from an earlier epoch (the console restarted, so the registry that held its receipt is
  gone) is answered "receipt unavailable" and must be refreshed and confirmed again. The
  check and the queue insertion happen under one guard. An upload with no key reads as it
  always has.

Nothing here reaches the provider directly or writes SQL; no document byte reaches a detail
message, a log line or a URL (`CT-CONSOLE-34`) — the file name is the teacher's own label.
"""

from __future__ import annotations

import collections
import logging
import re
import threading
import uuid
from dataclasses import dataclass
from typing import Any, Mapping

from .html import _now
from .jobs import job_failure_detail
from .spa_reads import _strip_exception_name

_MISSING_TEST_PAPER = "This class has no test paper yet: upload the test paper first."


def _reading_failure(error: BaseException) -> str:
    # The reader checks this prerequisite locally before contacting the model service.
    if isinstance(error, ValueError) and str(error).startswith("this class has no test paper yet:"):
        return _MISSING_TEST_PAPER
    return job_failure_detail(error, "The reader could not read a file.")

#: Content-free outcomes of keyed uploads (accepted, replayed, conflict, stale epoch,
#: invalid key): no key, digest, file name or class is logged.
LOGGER = logging.getLogger("aeh.console")

#: The job kind the registry and the jobs page carry for a papers read.
INTAKE_JOB_KIND = "paper_intake"

#: What an uploaded paper may be: the class's test paper, or one student's answer sheet.
PAPER_KINDS: tuple[str, ...] = ("assessment", "sheet")

#: The upload query flag that asks for the read, in the forms a query string spells "yes".
_TRUE_WORDS = frozenset({"1", "true", "yes", "on"})

#: The intake statuses that leave a paper readable by the grading run (`FR-INGEST-29`):
#: everything else is parked for the operator.
_ADMITTED_STATUSES = frozenset({"ok", "low_confidence_ocr"})


def wants_read(query: Mapping[str, Any]) -> bool:
    """Whether an upload asked to be read as it lands (`read=1`)."""
    return str(query.get("read") or "").strip().lower() in _TRUE_WORDS


def check_paper_upload(app: Any, query: Mapping[str, Any]) -> str | None:
    """The refusal an upload that asks to be read earns before any byte is staged, or `None`.

    Every check is a look, never a write: the class and the version are matched against what
    the store already holds (an unknown id's open would CREATE its tier file), and the consent
    gate resolves the configuration exactly as `aeh ingest` does."""
    from aeh.pipeline import resolve_intake_config

    store = getattr(app, "_store", None)
    if store is None or getattr(store, "data_dir", None) is None:
        return "no data folder is attached to the console, so a paper cannot be read."
    kind = str(query.get("kind") or "")
    if kind not in PAPER_KINDS:
        return ("say whether the file is the test paper or an answer sheet, then upload it "
                "again. Nothing was stored.")
    filename = str(query.get("filename") or "").strip()
    if not filename:
        return "the upload carries no file name. Choose the file again. Nothing was stored."
    cohort_id = str(query.get("cohort_id") or "")
    if cohort_id not in app._cohort_keys():
        return (f"no class named {cohort_id!r} exists. Make the class first, then upload "
                "the papers. Nothing was stored.")
    package_version = str(query.get("package_version") or "")
    if not package_version or app._package_of(package_version) == "":
        return ("choose the published test these papers answer, then upload them again. "
                "Nothing was stored.")
    try:
        resolve_intake_config(store, _intake_config(app), cohort_id)
    except Exception as refusal:  # noqa: BLE001 - the consent gate's own wording
        return (f"these papers cannot be read under this console's settings: "
                f"{_strip_exception_name(refusal)} Nothing was stored.")
    return None


def _intake_config(app: Any) -> dict[str, Any]:
    """The configuration a paper is read under: the console's own effective one, composed
    the way a run started here is composed — never a console-private spelling."""
    from .run_start import compose_run_start_config

    return compose_run_start_config(app, {})


def queue_paper_intake(
    app: Any, *, cohort_id: str, package_version: str, kind: str, filename: str,
    chunk_refs: tuple[str, ...],
) -> str:
    """Queue one fully-received upload for reading and answer the job id that will read it.

    A worker already draining the class's queue takes the file into its own job (its total
    grows by one); otherwise a new job is registered and its worker started. Taken under the
    one guard the worker's last look at the queue is taken under, so a file queued as the
    worker finishes is never stranded."""
    item = _queue_item(package_version, kind, filename, chunk_refs)
    # Composed before anything is registered: a composition that raises must not leave the
    # class with a job no worker drains (every later upload would join it).
    config = _intake_config(app)
    with app._intake_guard:
        job_id, started = _enqueue_locked(app, cohort_id, item)
    if started:
        _start_worker(app, cohort_id, job_id, config)
    return job_id


def _queue_item(package_version: str, kind: str, filename: str,
                chunk_refs: tuple[str, ...]) -> dict[str, Any]:
    """One queued file, as the worker reads it."""
    return {
        "package_version": package_version,
        "kind": kind,
        "filename": filename,
        "chunk_refs": tuple(chunk_refs),
    }


def _enqueue_locked(app: Any, cohort_id: str, item: Mapping[str, Any]) -> tuple[str, bool]:
    """Append `item` to the class's queue — the caller holds `app._intake_guard`.

    Answers the job that will read it and whether that job is new (its worker must then be
    started, outside the guard)."""
    queue = app._intake_queues.setdefault(cohort_id, collections.deque())
    queue.append(dict(item))
    live = app._intake_jobs.get(cohort_id)
    if live is not None:
        record = app._jobs.get(live)
        total = int((record or {}).get("progress", {}).get("total") or 0)
        app._jobs.update(live, total=total + 1)
        return live, False
    attempts = int(app._intake_attempts.get(cohort_id, 0)) + 1
    app._intake_attempts[cohort_id] = attempts
    job_id = f"papers-{cohort_id}-{attempts}"
    app._jobs.register(job_id=job_id, kind=INTAKE_JOB_KIND, total=1,
                       current=f"{item['filename']} is waiting to be read",
                       started_at=_now(), cohort_id=cohort_id)
    app._intake_jobs[cohort_id] = job_id
    return job_id, True


def _start_worker(app: Any, cohort_id: str, job_id: str, config: dict[str, Any]) -> bool:
    """Start the worker that drains the class's queue under `job_id`; `False` when it could
    not start (the job is then failed, its queue dropped and every keyed receipt that points
    at it withdrawn, so a replay is read afresh rather than acknowledged as taken in)."""
    thread = threading.Thread(
        target=_intake_worker, name=f"aeh-papers-{job_id}", daemon=True,
        args=(app, cohort_id, job_id, config),
    )
    try:
        thread.start()
        return True
    except Exception as error:  # noqa: BLE001 - a worker that never ran owns nothing
        with app._intake_guard:
            app._intake_jobs.pop(cohort_id, None)
            app._intake_queues.pop(cohort_id, None)
            _withdraw_receipts_locked(app, job_id)
        app._jobs.finish(job_id, state="failed", finished_at=_now(),
                         error_detail=job_failure_detail(error, "The papers reader could not start."),
                         error_next_action="upload the papers again.")
        return False


# --- keyed uploads: one read per key in a registry epoch (FR-CONSOLE-103) -------------------

#: An operation or file key: short, and spelled so no display filter can alter its echo.
_KEY_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,128}")

#: A declared file digest: SHA-256 over the whole file, `sha256:<hex>` (bare hex accepted).
_DIGEST_PATTERN = re.compile(r"(?:sha256:)?([0-9a-f]{64})")

#: The query fields that make an upload keyed.
_KEY_FIELDS = ("operation_key", "file_key", "registry_epoch")

#: Refusals of a keyed upload, in the teacher's words (no key, digest or epoch in them).
_KEY_INCOMPLETE = ("the upload's retry details are incomplete or malformed, so it was not "
                   "taken in. Nothing was stored.")
_KEY_INCOMPLETE_NEXT = "Reload the papers list, then send the files again."
_RECEIPT_UNAVAILABLE = ("the console was restarted after these files were prepared, so it "
                        "cannot tell whether this file was already taken in. Nothing new was "
                        "read.")
_RECEIPT_UNAVAILABLE_NEXT = ("Reload the papers list to see which papers were read, then "
                             "choose any missing files and confirm sending them again.")
_KEY_OTHER_TARGET = ("this upload repeats an earlier one but names a different class, test "
                     "or kind of paper, so nothing new was read.")
_KEY_OTHER_FILE = ("this upload repeats an earlier one with a different file, so nothing "
                   "new was read.")
_KEY_CONFLICT_NEXT = "Reload the papers list, then choose the files and send them again."
_DIGEST_MISMATCH = ("the file that arrived is not the file that was prepared, so it was not "
                    "taken in.")
_DIGEST_MISMATCH_NEXT = "Choose the file again, then send it."
_READER_NOT_STARTED = "the papers reader could not start, so this file was not taken in."
_READER_NOT_STARTED_NEXT = "Send the files again in a moment."


@dataclass(frozen=True)
class UploadKey:
    """A keyed paper upload's identity (`FR-CONSOLE-103`): the batch `operation_key`, the
    per-file `file_key` (empty for a one-file operation), the `registry_epoch` the client
    prepared it against and, when the client declared one, the file's `digest`."""

    operation_key: str
    file_key: str
    registry_epoch: str
    digest: str | None = None

    @property
    def slot(self) -> tuple[str, str]:
        """The registry entry this key owns."""
        return (self.operation_key, self.file_key)


@dataclass(frozen=True)
class UploadReceipt:
    """What a keyed upload earned.

    `receipt` is `accepted` (queued now), `replayed` (the first receipt, nothing queued),
    `conflict` (the key already holds other input), `unavailable` (an earlier registry epoch)
    or `refused` (incomplete key, or bytes that do not match the declared digest). `status`
    is the HTTP status the upload route answers; `job_id` is set for accepted and replayed."""

    receipt: str
    status: int
    job_id: str | None = None
    why: str | None = None
    next_action: str | None = None

    @property
    def dispatched(self) -> bool:
        return self.receipt in ("accepted", "replayed")


def registry_epoch(app: Any) -> str:
    """The epoch of this console's paper-reading registry: minted once with the registry and
    never reused, so a key prepared against an earlier console is recognisably stale."""
    epoch = getattr(app, "_registry_epoch", None)
    if not epoch:
        epoch = uuid.uuid4().hex
        app._registry_epoch = epoch
    return str(epoch)


def _receipts(app: Any) -> dict[tuple[str, str], dict[str, Any]]:
    """The registry's receipts by key slot — console memory beside the queues, read and
    written under `app._intake_guard`."""
    receipts = getattr(app, "_upload_receipts", None)
    if receipts is None:
        receipts = {}
        app._upload_receipts = receipts
    return receipts


def _withdraw_receipts_locked(app: Any, job_id: str) -> None:
    """Withdraw every keyed receipt pointing at `job_id`, whose queue was dropped unread —
    the caller holds the guard. A replay of such a key is then taken in afresh (papers already
    read are skipped by the intake) instead of being acknowledged as queued."""
    receipts = _receipts(app)
    for slot in [s for s, held in receipts.items() if held.get("job_id") == job_id]:
        del receipts[slot]


def _refused(receipt: str, status: int, why: str, next_action: str,
             outcome: str) -> UploadReceipt:
    LOGGER.info("keyed paper upload: %s", outcome)
    return UploadReceipt(receipt=receipt, status=status, why=why, next_action=next_action)


def parse_upload_key(query: Mapping[str, Any]) -> UploadKey | UploadReceipt | None:
    """The upload's key, `None` for an unkeyed upload (read as before), or the refusal an
    incomplete or malformed key earns. A keyed upload must carry `operation_key` and
    `registry_epoch`; `file_key` and `digest` are optional."""
    if not any(str(query.get(field) or "") for field in _KEY_FIELDS):
        return None
    operation_key = str(query.get("operation_key") or "")
    file_key = str(query.get("file_key") or "")
    epoch = str(query.get("registry_epoch") or "")
    declared = str(query.get("digest") or "").strip().lower()
    well_formed = (_KEY_PATTERN.fullmatch(operation_key) is not None
                   and _KEY_PATTERN.fullmatch(epoch) is not None
                   and (not file_key or _KEY_PATTERN.fullmatch(file_key) is not None))
    digest_match = _DIGEST_PATTERN.fullmatch(declared) if declared else None
    if not well_formed or (declared and digest_match is None):
        return _refused("refused", 400, _KEY_INCOMPLETE, _KEY_INCOMPLETE_NEXT, "invalid key")
    digest = f"sha256:{digest_match.group(1)}" if digest_match is not None else None
    return UploadKey(operation_key=operation_key, file_key=file_key, registry_epoch=epoch,
                     digest=digest)


def _binding(query: Mapping[str, Any]) -> dict[str, str]:
    """What a key binds besides the file's bytes: the class, the test version and the kind."""
    return {
        "cohort_id": str(query.get("cohort_id") or ""),
        "package_version": str(query.get("package_version") or ""),
        "kind": str(query.get("kind") or ""),
    }


def _verdict_locked(app: Any, key: UploadKey, binding: Mapping[str, str],
                    digest: str | None) -> UploadReceipt | None:
    """The verdict an existing receipt (or a stale epoch) gives — the caller holds the guard.
    `None` when the key is free in this epoch. `digest` `None` checks only what is known
    before the bytes arrive."""
    if key.registry_epoch != registry_epoch(app):
        return _refused("unavailable", 409, _RECEIPT_UNAVAILABLE, _RECEIPT_UNAVAILABLE_NEXT,
                        "stale registry epoch")
    receipts = _receipts(app)
    # The class binds the whole operation: any file of it already taken in for another
    # class, test or kind makes this one a conflict, whatever its file key.
    for (operation_key, _file_key), other in receipts.items():
        if operation_key == key.operation_key and (
                other["cohort_id"] != binding["cohort_id"]
                or (_file_key == key.file_key
                    and any(other[field] != binding[field] for field in binding))):
            return _refused("conflict", 409, _KEY_OTHER_TARGET, _KEY_CONFLICT_NEXT,
                            "conflict (class, test or kind)")
    held = receipts.get(key.slot)
    if held is None:
        return None
    if digest is not None and held["digest"] != digest:
        return _refused("conflict", 409, _KEY_OTHER_FILE, _KEY_CONFLICT_NEXT,
                        "conflict (file digest)")
    if digest is None:
        return None
    LOGGER.info("keyed paper upload: replayed")
    return UploadReceipt(receipt="replayed", status=200, job_id=held["job_id"])


def check_upload_key(app: Any, key: UploadKey, query: Mapping[str, Any]) -> UploadReceipt | None:
    """The refusal a keyed upload earns before a byte is staged — a stale epoch, or a key
    already bound to another class, test, kind or declared digest — or `None`. Advisory: the
    binding check is repeated, authoritatively, where the file is queued. A replay is never
    acknowledged here: only the bytes that arrive prove it is the same file."""
    with app._intake_guard:
        verdict = _verdict_locked(app, key, _binding(query), None)
        held = _receipts(app).get(key.slot)
    if verdict is None and held is not None and key.digest is not None \
            and held["digest"] != key.digest:
        return _refused("conflict", 409, _KEY_OTHER_FILE, _KEY_CONFLICT_NEXT,
                        "conflict (file digest)")
    return verdict


def queue_keyed_paper_intake(
    app: Any, *, key: UploadKey, digest: str, cohort_id: str, package_version: str,
    kind: str, filename: str, chunk_refs: tuple[str, ...],
) -> UploadReceipt:
    """Queue a fully-received keyed upload at most once in this registry epoch
    (`FR-CONSOLE-103`). `digest` is the SHA-256 of the bytes that actually arrived.

    The receipt check, the queue insertion and the receipt's record happen under the one
    guard the queue is drained under, so two same-key uploads at once queue one read."""
    if key.digest is not None and key.digest != digest:
        return _refused("refused", 400, _DIGEST_MISMATCH, _DIGEST_MISMATCH_NEXT,
                        "declared digest mismatch")
    binding = {"cohort_id": cohort_id, "package_version": package_version, "kind": kind}
    config = _intake_config(app)
    with app._intake_guard:
        verdict = _verdict_locked(app, key, binding, digest)
        if verdict is not None:
            return verdict
        job_id, started = _enqueue_locked(
            app, cohort_id, _queue_item(package_version, kind, filename, chunk_refs))
        _receipts(app)[key.slot] = {**binding, "digest": digest, "job_id": job_id}
    if started and not _start_worker(app, cohort_id, job_id, config):
        return _refused("refused", 503, _READER_NOT_STARTED, _READER_NOT_STARTED_NEXT,
                        "reader could not start")
    LOGGER.info("keyed paper upload: accepted")
    return UploadReceipt(receipt="accepted", status=200, job_id=job_id)


def _reassembled(store: Any, chunk_refs: tuple[str, ...]) -> bytes:
    """The uploaded file, put back together from the chunks the upload staged in order.
    The route names each chunk `sha256:<hex>`; the blob store keys it by the bare digest."""
    blobs = store.blobs()
    return b"".join(blobs.get(ref.split(":", 1)[-1]) for ref in chunk_refs)


#: The tallies one file adds to its job's summary, in the summary's order.
_TALLIES = ("ready", "parked", "skipped", "failed")


def _sheet_line(filename: str, result: Any) -> tuple[str, str | None]:
    """One file's progress line, and the tally it adds to the job's summary (`None` for the
    test paper, which is no student's paper)."""
    sheets = tuple(getattr(result, "sheets", ()) or ())
    if not sheets:
        return f"{filename}: the test paper is {result.assessment}", None
    sheet = sheets[0]
    status = str(sheet.status)
    if status in _ADMITTED_STATUSES:
        return f"{filename}: read", "ready"
    if status == "skipped":
        return f"{filename}: already read for this class", "skipped"
    if sheet.submission_id:
        return f"{filename}: parked ({status.replace('_', ' ')})", "parked"
    detail = str(sheet.detail or status)
    return f"{filename}: not read — {detail}", "failed"


def _tallies(app: Any, job_id: str) -> dict[str, Any]:
    """The job's running file tallies, kept on the app so a Resume continues them."""
    store = getattr(app, "_intake_tallies", None)
    if store is None:
        store = {}
        try:
            app._intake_tallies = store
        except AttributeError:  # pragma: no cover - an app that refuses attributes
            pass
    return store.setdefault(job_id, {**dict.fromkeys(_TALLIES, 0), "last_error": None})


def _money(value: Any) -> str:
    """A cost as a teacher reads it: the decimal as recorded, with no trailing exponent."""
    from decimal import Decimal

    return format(Decimal(str(value)).normalize(), "f")


def _paused_reason(session: Any, done: int, waiting: int) -> str:
    """The sentence a paused reading job carries on Jobs and on Papers (FR-CONSOLE-97)."""
    currency = session.currency
    return (f"Reading paused at the reading cost limit of {_money(session.ceiling())} "
            f"{currency}: the {done} file(s) read so far cost {_money(session.spent)} "
            f"{currency}. {waiting} file(s) wait unread. Press Resume to read up to "
            f"{_money(session.ceiling())} {currency} more; papers already read are kept and "
            f"are not read again.")


def _intake_worker(app: Any, cohort_id: str, job_id: str, config: dict[str, Any], *,
                   done: int = 0, spent: Any = 0) -> None:
    """Drain one class's queue under one job: reassemble each file from the blob store and
    read it through `aeh ingest`'s door, reporting each file as it is done.

    FR-CONSOLE-97 / FR-PROV-48: the files are read through one `ReadingSession`, built before
    the first file — it verifies the page reader's retention on a remote profile unless the
    OpenRouter account manages it (an OpenRouter page reader, owner decision 2026-11-22), and meters
    what each file cost. Before each next file the job's spend since it started (or resumed)
    is checked against the reading cost limit; at the limit the job pauses with the files still
    queued, and **Resume** (`resume_reading`) continues from the next unread file. `done` and
    `spent` are what the job had already done when it is resumed."""
    from aeh.pipeline import ReadingSession
    from aeh.pipeline.runtime import _open_store

    registry = app._jobs
    tally = _tallies(app, job_id)
    worker_store = None
    session = None
    paused_waiting: int | None = None
    try:
        registry.update(job_id, state="running")
        worker_store = _open_store(str(app._store.data_dir))
        session = ReadingSession(worker_store, config, cohort_id, spent=spent)
        while True:
            with app._intake_guard:
                queue = app._intake_queues.get(cohort_id)
                if not queue:
                    app._intake_jobs.pop(cohort_id, None)
                    break
                if session.ceiling_reached():
                    # Paused, not finished: the queue and the class's job stay, so a later
                    # upload joins this job and waits with the rest for Resume.
                    paused_waiting = len(queue)
                    break
                item = queue.popleft()
            filename = str(item["filename"])
            registry.update(job_id, current=f"reading {filename}")
            try:
                result = session.read(
                    str(item["package_version"]), kind=str(item["kind"]), filename=filename,
                    data=_reassembled(worker_store, item["chunk_refs"]))
                line, counted = _sheet_line(filename, result)
            except Exception as error:  # noqa: BLE001 - one file's failure, never the queue's
                tally["last_error"] = _reading_failure(error)
                line, counted = f"{filename}: not read — {tally['last_error']}", "failed"
            done += 1
            if counted is not None:
                tally[counted] += 1
            registry.update(job_id, done=done, current=line, cost_usd=float(session.spent))
        if paused_waiting is not None:
            registry.update(job_id, state="paused", cost_usd=float(session.spent),
                            current=_paused_reason(session, done, paused_waiting))
            return
        summary = (f"{done} file(s) done: {tally['ready']} paper(s) ready to grade, "
                   f"{tally['parked']} parked, {tally['skipped']} already read, "
                   f"{tally['failed']} not read")
        spend = float(session.spent)
        if done and tally["failed"] == done:
            registry.update(job_id, current=summary)
            registry.finish(
                job_id, state="failed", finished_at=_now(), cost_usd=spend,
                error_detail=tally["last_error"] or "no file could be read.",
                error_next_action=(
                    "Open Papers and load the test paper, then upload the answer sheets again."
                    if tally["last_error"] == _MISSING_TEST_PAPER else
                    "check the page reader's key, credit and model name in the settings, "
                    "then upload the papers again — papers already read are skipped."))
        else:
            registry.update(job_id, current=summary)
            registry.finish(job_id, state="succeeded", finished_at=_now(), cost_usd=spend)
    except Exception as error:  # noqa: BLE001 - recorded on the job, never swallowed
        with app._intake_guard:
            app._intake_jobs.pop(cohort_id, None)
            app._intake_queues.pop(cohort_id, None)
            _withdraw_receipts_locked(app, job_id)
        registry.finish(
            job_id, state="failed", finished_at=_now(),
            cost_usd=float(session.spent) if session is not None else None,
            error_detail=job_failure_detail(error, "The papers could not be read."),
            error_next_action="upload the papers again; papers already read are skipped.")
    finally:
        if paused_waiting is None:
            getattr(app, "_intake_tallies", {}).pop(job_id, None)
        if worker_store is not None:
            try:
                worker_store.close()
            except Exception:  # noqa: BLE001 - a close failure must not mask the outcome
                pass


#: The control action that continues a reading job paused at its cost limit (FR-CONSOLE-97).
RESUME_READING_ACTION = "resume reading"


def resume_reading(app: Any, params: Mapping[str, Any]) -> Any:
    """**Resume** (FR-CONSOLE-97): continue the class's reading job that paused at the reading
    cost limit, from the next unread file, under the same job — its count of files done and its
    spend carry on, and nothing already read is read again (the files left are exactly the
    queue the pause kept). Each Resume allows up to one more limit's worth of reading.

    Refuses, in the teacher's words, a class with no paused reading job, or a job that is not
    the class's paused reading job. Writes no store row: the queue and the job are console
    memory (`ADR-47`); the papers' real state is the submission rows the read writes."""
    from .records import ControlOutcome

    def refused(detail: str, next_action: str) -> ControlOutcome:
        return ControlOutcome(rows_written=(), refused=True, dispatched=False,
                              detail=detail, next_action=next_action)

    cohort_id = str(params.get("cohort_id") or "")
    try:
        config = _intake_config(app)
    except Exception as error:  # noqa: BLE001 - the composition's own wording
        return refused(f"the reading could not resume: {_strip_exception_name(error)}",
                       "check the console's settings, then press Resume again.")
    # The check and the flip out of `paused` happen under the one guard, so two Resume presses
    # at once (a double click, a second tab) start one worker, never two on the same job.
    with app._intake_guard:
        live = app._intake_jobs.get(cohort_id)
        job_id = str(params.get("job_id") or live or "")
        record = app._jobs.get(job_id) if job_id else None
        resumable = (record is not None and record.get("kind") == INTAKE_JOB_KIND
                     and live == job_id and record.get("state") == "paused")
        if resumable:
            app._jobs.update(job_id, state="queued",
                             current="reading resumes with the next unread file")
    if not resumable:
        return refused(
            "there is no paused reading of papers for this class to resume.",
            "open Load papers for the class; a reading that paused at its cost limit shows a "
            "Resume button there.")
    done = int((record.get("progress") or {}).get("done") or 0)
    spent = record.get("cost_usd") or 0
    thread = threading.Thread(
        target=_intake_worker, name=f"aeh-papers-{job_id}-resumed", daemon=True,
        args=(app, cohort_id, job_id, config), kwargs={"done": done, "spent": spent},
    )
    try:
        thread.start()
    except Exception as error:  # noqa: BLE001 - a worker that never ran owns nothing
        with app._intake_guard:
            app._intake_jobs.pop(cohort_id, None)
            app._intake_queues.pop(cohort_id, None)
            _withdraw_receipts_locked(app, job_id)
        getattr(app, "_intake_tallies", {}).pop(job_id, None)
        app._jobs.finish(job_id, state="failed", finished_at=_now(),
                         error_detail=job_failure_detail(error, "The papers reader could not start."),
                         error_next_action="upload the papers again; papers already read "
                                           "are skipped.")
        return refused("the reading could not resume: the papers reader could not start.",
                       "upload the papers again; papers already read are skipped.")
    return ControlOutcome(rows_written=(), refused=False, dispatched=True, job_id=job_id,
                          detail="reading resumed with the next unread file; papers already "
                                 "read are kept.")


def reading_state(app: Any, cohort_id: str) -> dict[str, Any] | None:
    """The class's live reading job for the Papers screen (FR-CONSOLE-97): its state, files
    done and waiting, its spend and — when it paused at the cost limit — the reason, in the
    teacher's words. `None` when no reading job is live for the class."""
    if getattr(app, "_intake_guard", None) is None or getattr(app, "_jobs", None) is None:
        return None
    with app._intake_guard:
        job_id = app._intake_jobs.get(cohort_id)
        waiting = len(app._intake_queues.get(cohort_id) or ())
    record = app._jobs.get(job_id) if job_id else None
    if record is None:
        return None
    paused = record.get("state") == "paused"
    return {
        "job_id": job_id,
        "state": record.get("state"),
        "paused": paused,
        "done": (record.get("progress") or {}).get("done"),
        "waiting": waiting,
        "spend": record.get("cost_usd"),
        "reason": (record.get("progress") or {}).get("current") if paused else None,
    }


__all__ = [
    "INTAKE_JOB_KIND",
    "PAPER_KINDS",
    "RESUME_READING_ACTION",
    "UploadKey",
    "UploadReceipt",
    "check_paper_upload",
    "check_upload_key",
    "parse_upload_key",
    "queue_keyed_paper_intake",
    "queue_paper_intake",
    "reading_state",
    "registry_epoch",
    "resume_reading",
    "wants_read",
]
