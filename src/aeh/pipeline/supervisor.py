"""One pinned grading worker per durable Start or Resume (FR-PIPE-23, NFR-PIPE-04, CT-PIPE-17).

A teacher's Start or Resume is a command M-ORCH records durably (`queued`, with a pickup
deadline). Nothing here decides that a run should execute: the supervisor only finds runs whose
accepted intent no worker has taken yet and gives each one worker, and finishes accepted Stop and
Cancel intents through M-ORCH's `reconcile`. It never issues a command of its own, so a run a
teacher paused or stopped does not start on its own.

* `run_command` / `run_status` are the one door headless and console callers share. An accepted
  Start or Resume wakes this process's supervisor at once; a wake that is lost (the process died,
  a signal was dropped) is found by the next `reconcile_once`, from the durable intent alone.
* **One worker.** The supervisor launches at most one local worker per run, but the guarantee is
  M-ORCH's: `acquire_driver` claims a queued run in one transaction, so a second worker, here or
  in another process, finds the run no longer queued and exits without writing anything.
* **No false Running.** A run reads `queued` until its worker holds the claim. A run no worker
  can take (its frozen settings cannot be loaded or do not match this process's backend, or the
  start is refused) is Blocked with a named reason, without an owner (`block_queued`).
* **Seams (NFR-PIPE-04).** `launcher` decides how a worker runs (a daemon thread by default; the
  command line drives inline), `clock` is the orchestrator clock the lifecycle reads, and
  `spec_for` builds what a worker drives with. All of them default to production.

M-PIPE issues no SQL here: every lifecycle read and write is an M-ORCH door.
"""

from __future__ import annotations

import logging
import os
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping

from aeh.orch import (
    Orchestrator, RunControlUnavailableError, RunKey, RunStateError, StaleAttemptError,
    run_control_intervals,
)

from .hooks import _FAULT_PREFIX
from .results import RunResult, StageTrace
from .runtime import _open_store

LOGGER = logging.getLogger("aeh.pipeline.supervisor")

QUEUED, RUNNING, FINISHING = "queued", "running", "finishing"
STOPPING, CANCELLING, RESULTS_READY = "stopping", "cancelling", "results_ready"


class WorkerBlocked(Exception):
    """A queued run this process cannot drive; `reason` is the code it is Blocked with."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class DriveSpec:
    """What one worker drives a pinned run with: the run's frozen configuration, its providers,
    the keywords `run_to_completion` takes, and what to do once its results are ready."""

    run_config: Any
    provider: Any
    drive_keywords: dict[str, Any] = field(default_factory=dict)
    after: Callable[[Any], Any] | None = None
    #: The drive door; None is `run_to_completion`. A launcher names its own module's, so a
    #: seam replacing it there holds.
    drive: Callable[..., Any] | None = None


# --- the shared command and status door -------------------------------------------------------


def _key(run_key: Any) -> RunKey:
    if isinstance(run_key, RunKey):
        return run_key
    cohort_id, run_id = run_key
    return RunKey(str(cohort_id), str(run_id))


def command_id_for(run_key: Any, action: str, expected_revision: int, origin: str = "") -> str:
    """A command id derived from what the command says, so the same Start sent twice (a double
    click, a replayed request, a second `aeh run`) is the same command and gets the same receipt.
    `origin` separates two deliberate requests at the same revision (a console request key)."""
    key = _key(run_key)
    digest = sha256("\x00".join(
        (key.cohort_id, key.run_id, action, str(int(expected_revision)), origin)).encode("utf-8"))
    return f"{action}-{digest.hexdigest()[:32]}"


def run_status(store: Any, run_key: Any, now: Any = None, *, clock: Any = None) -> Any:
    """The run's lifecycle as M-ORCH projects it at `now` (CT-PIPE-18). Writes nothing."""
    return Orchestrator(store, clock=clock).status(_key(run_key), now)


def run_is_pinned(store: Any, run_key: Any) -> bool:
    """Whether a command manages the run: its controls are commands, not control-queue rows."""
    return Orchestrator(store).is_managed_run(_key(run_key).run_id)


def run_command(
    store: Any, run_key: Any, action: str, *, expected_revision: int | None = None,
    command_id: str | None = None, confirmation: str | None = None, origin: str = "",
    supervisor: "RunSupervisor | None" = None, clock: Any = None, wake: bool = True,
) -> Any:
    """Send one run command through M-ORCH and return its durable receipt (CT-PIPE-17).

    `expected_revision` is the revision the caller last saw; omitted, the current one is read
    (a headless caller acting on its own intent). An accepted Start or Resume wakes this
    process's supervisor, so a worker starts without a browser; with `wake=False` the caller
    drives the run itself (`aeh run`)."""
    key = _key(run_key)
    orch = Orchestrator(store, clock=clock)
    if expected_revision is None:
        expected_revision = orch.status(key).revision
    if command_id is None:
        command_id = command_id_for(key, action, expected_revision, origin)
    receipt = orch.command(key, action, command_id, expected_revision, confirmation)
    if wake and receipt.accepted and receipt.state == QUEUED:
        try:
            target = supervisor if supervisor is not None else supervisor_for(store)
            if target is not None:
                target.wake(key)
        except Exception as error:  # noqa: BLE001 — the receipt is already durable
            # A supervisor tick can pick up the queued run later. A lost wake is not a
            # rejected command, and its exception may contain configuration or file details.
            LOGGER.warning("run wake unavailable: run=%s error=%s", key.run_id,
                           type(error).__name__)
    return receipt


# --- what a worker drives with -----------------------------------------------------------------


def frozen_drive_spec(store: Any, run_key: Any, config: Mapping[str, Any] | None = None) -> DriveSpec:
    """The spec a run is driven with when no launcher handed one over (a lost wake, a restarted
    console): rebuilt from the run row's frozen configuration, never from today's settings.

    The one input a run row does not freeze is the escalation seats' real models; they are
    resolved from `config` (the serving process's configuration) exactly as a restart resolved
    them before. Raises `WorkerBlocked` naming why the run cannot be driven here."""
    from aeh.conf import effective_config, rehydrate_run_config

    from .background import _reapply_frozen_pins
    from .decision_engine import _decision_provider_for_run
    from .runtime import _escalation_judge_refs, _provider_for

    key = _key(run_key)
    orch = Orchestrator(store)
    handle = orch.run_handle(key.run_id)
    if not handle.persisted_config:
        raise WorkerBlocked("run_config_unavailable")
    try:
        run_config = rehydrate_run_config(handle.persisted_config)
    except Exception as error:  # noqa: BLE001 - named, never a silent fallback to today's config
        LOGGER.warning("run settings could not be rehydrated: run=%s error=%s", key.run_id,
                       type(error).__name__)
        raise WorkerBlocked("run_config_unavailable") from error
    # The environment's profile only, the rule M-ORCH's own Resume check applies
    # (`_refuse_profile_switch`): a run started with a per-run profile from a console whose file
    # names another is not this process's to refuse.
    current = str(effective_config({}).get("HARNESS_PROFILE") or "")
    if current and run_config.backend_profile and current != run_config.backend_profile:
        # FR-CONF-15: a run resumes on the backend it froze, never this process's.
        raise WorkerBlocked("backend_profile_changed")
    try:
        provider = _provider_for(run_config)
        keywords: dict[str, Any] = {
            "decision_provider": _decision_provider_for_run(run_config, provider, None)}
        keywords["judge_refs"] = _escalation_judge_refs(
            dict(config or {}), run_config, orch.cohort_ref(key.cohort_id), provider)
    except Exception as error:  # noqa: BLE001 - named on the run, not raised into a tick
        LOGGER.warning("no worker could be built: run=%s error=%s", key.run_id,
                       type(error).__name__)
        raise WorkerBlocked("worker_unavailable") from error
    _reapply_frozen_pins(handle, keywords)

    def after(worker_store: Any) -> None:
        # The run-side graders check every run path makes once results are ready (FR-STATS-36).
        from .graders import measure_graders_after_run

        measure_graders_after_run(worker_store, run_id=key.run_id, cohort_id=key.cohort_id,
                                  package_version_id=handle.package_version_id)

    return DriveSpec(run_config=run_config, provider=provider, drive_keywords=keywords,
                     after=after)


# --- the worker ----------------------------------------------------------------------------------


class _Heartbeat:
    """Renews a driver's ownership every heartbeat interval, on its own thread and store, until
    stopped or until the ownership has ended."""

    def __init__(self, data_dir: Any, store: Any, lease: Any, clock: Any) -> None:
        self._data_dir, self._store, self._lease, self._clock = data_dir, store, lease, clock
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name=f"aeh-heartbeat-{lease.run_key.run_id}", daemon=True)

    def __enter__(self) -> "_Heartbeat":
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._stop.set()
        self._thread.join()

    def _run(self) -> None:
        store = self._store
        try:
            interval = run_control_intervals().heartbeat_s
            store = _open_store(self._data_dir) if self._data_dir is not None else self._store
            orch = Orchestrator(store, clock=self._clock)
            while not self._stop.wait(interval):
                try:
                    orch.heartbeat_driver(self._lease)
                except StaleAttemptError:
                    return  # the ownership ended: results ready, paused, stopped or expired
                except RunControlUnavailableError:
                    continue  # the next beat may land; the TTL is several beats long
        except Exception as error:  # noqa: BLE001 - named: the run will read Interrupted
            LOGGER.warning("driver heartbeat stopped: run=%s error=%s",
                           self._lease.run_key.run_id, type(error).__name__, exc_info=True)
        finally:
            if store is not self._store:
                store.close()


def _owner_id() -> str:
    """A content-free id for one worker instance: minted, so two paths driving the same run
    write rows that differ only where a minted id may (the row differential's own rule)."""
    return uuid.uuid4().hex


def _result_revision() -> str:
    """The results revision a driver generation commits: minted, one per commit."""
    return "results-" + uuid.uuid4().hex


def _not_driven(key: RunKey, status: Any) -> RunResult:
    """What a caller gets for a run it did not drive: the lifecycle as it stands, named."""
    return RunResult(
        run_id=key.run_id,
        status="complete" if status.state == RESULTS_READY else status.state,
        pause_reason=status.reason_text,
        stages=(StageTrace("lifecycle", detail=(
            f"state {status.state}" + (f": {status.reason}" if status.reason else ""),)),),
        grades_computed=0, grades_final=0)


def refused_result(receipt: Any) -> RunResult:
    """What a caller whose Start or Resume was refused gets: the refusal, named in the
    teacher's words (the raw reason code stays on the trace's detail, never in pause_reason)."""
    from aeh.orch.run_control_types import DELETE_REFUSAL_TEXT, REASON_TEXT

    reason = str(receipt.reason or "")
    text = REASON_TEXT.get(reason) or DELETE_REFUSAL_TEXT.get(
        reason, "Grading could not be started now.")
    return RunResult(
        run_id=receipt.run_key.run_id, status=receipt.state,
        pause_reason=f"the {receipt.action} was refused: {text}",
        stages=(StageTrace("lifecycle", detail=(
            f"{receipt.action} {receipt.outcome}: {receipt.reason}",)),),
        grades_computed=0, grades_final=0)


def drive_frozen_run(store: Any, run_key: Any, config: Mapping[str, Any] | None = None, *,
                     drive: Callable[..., Any] | None = None) -> RunResult:
    """Drive an already pinned run on this thread with its frozen configuration, if it is waiting
    for a worker; otherwise report its lifecycle. A run that cannot be driven here is Blocked
    with the named reason, as the supervisor would block it."""
    key = _key(run_key)
    orch = Orchestrator(store)
    status = orch.status(key)
    if status.state != QUEUED:
        return _not_driven(key, status)
    try:
        spec = frozen_drive_spec(store, key, config)
    except WorkerBlocked as blocked:
        _block_queued(orch, key, blocked.reason)
        return _not_driven(key, orch.status(key))
    spec.drive = drive
    return drive_pinned_run(store, key, spec)


def _block_queued(orch: Any, key: RunKey, reason: str) -> None:
    try:
        orch.block_queued(key, reason)
    except RunStateError:
        pass  # no longer queued: taken by another worker or changed by a teacher


def _end_ownership(orch: Any, lease: Any, reason: str) -> None:
    try:
        orch.block_run(lease, reason)
    except StaleAttemptError:
        pass  # the ownership had already ended


def drive_pinned_run(
    store: Any, run_key: Any, spec: DriveSpec, *, clock: Any = None, owner_id: str | None = None,
    drive: Callable[..., Any] | None = None, on_claim: Callable[[], Any] | None = None,
) -> RunResult:
    """Claim a queued run and drive it under that claim: the worker a Start or Resume wakes.

    `acquire_driver` is the claim, so a run reads Running only from here on. The driver renews
    its ownership on a heartbeat thread, drives the run with the frozen spec, and then either
    commits that a results revision is ready, or ends its ownership with a named reason. A run
    that is not queued (taken by another worker, paused or stopped meanwhile) is left as it is,
    and the caller gets its status as a `RunResult`.

    `drive` is the drive door, `run_to_completion` by default; a launcher passes the one its own
    module names, so a seam that replaces it there still holds."""
    from aeh.prov import ConfigurationError

    from .driver import run_to_completion

    drive = drive if drive is not None else spec.drive
    run_to_completion = drive if drive is not None else run_to_completion
    key = _key(run_key)
    orch = Orchestrator(store, provider=spec.provider,
                        decision_provider=spec.drive_keywords.get("decision_provider"),
                        clock=clock)
    try:
        try:
            lease = orch.acquire_driver(key, owner_id or _owner_id())
        finally:
            if on_claim is not None:
                on_claim()  # one attempt per worker, won or lost
    except RunStateError:
        status = orch.status(key)
        if status.state == QUEUED:
            # Still queued: the claim was refused because the frozen settings moved.
            _block_queued(orch, key, "frozen_config_changed")
            status = orch.status(key)
        return _not_driven(key, status)
    except ConfigurationError:
        _block_queued(orch, key, "start_refused")  # FR-ORCH-37's estimate refusal
        return _not_driven(key, orch.status(key))
    except RunControlUnavailableError:
        # Storage is down, not the settings: blocking would fail too, so the run stays queued
        # and the next tick retries the claim once storage answers (NFR-ORCH-07).
        LOGGER.warning("run claim unavailable: run=%s", key.run_id)
        return _not_driven(key, orch.status(key))
    except Exception as error:  # noqa: BLE001 - a stranded queued intent is the worst outcome
        # The claim's own preliminaries (the start estimate, FR-ORCH-15) run before the claim
        # transaction; one that raises must still name the run, not leave it queued for a
        # worker that will never come back.
        LOGGER.warning("run claim refused: run=%s error=%s", key.run_id,
                       type(error).__name__, exc_info=True)
        _block_queued(orch, key, "start_refused")
        return _not_driven(key, orch.status(key))
    LOGGER.info("run claimed: run=%s generation=%s", key.run_id, lease.generation)
    data_dir = getattr(store, "data_dir", None)
    with _Heartbeat(data_dir, store, lease, clock), orch.driving(lease):
        try:
            if orch.finish_parked_run(lease):
                result = RunResult(
                    run_id=key.run_id, status="complete", pause_reason=None,
                    stages=(StageTrace("grade", detail=(
                        "No papers were admitted. The results record why each paper was held back.",
                    )),), grades_computed=0, grades_final=0,
                )
            else:
                result = run_to_completion(
                    store, key.run_id, provider=spec.provider, run_config=spec.run_config,
                    finishing_step=lambda step: orch.driver_step(lease, step),
                    **spec.drive_keywords)
        except StaleAttemptError:
            return _not_driven(key, orch.status(key))
        except Exception as error:  # noqa: BLE001 - named on the run, never a stuck owner
            LOGGER.warning("run drive refused: run=%s error=%s", key.run_id,
                           type(error).__name__)
            _end_ownership(orch, lease, "start_refused")
            return _not_driven(key, orch.status(key))
        _settle(orch, store, key, lease, result)
        settled = orch.status(key)
        if result.status == "complete" and settled.state != RESULTS_READY:
            # Readiness was not committed: report the durable outcome, not the driver's
            # pre-settlement "complete", so no caller reads success for a blocked run.
            return RunResult(
                run_id=result.run_id, status=settled.state,
                pause_reason=settled.reason_text or settled.reason,
                stages=result.stages, grades_computed=result.grades_computed,
                grades_final=result.grades_final)
    return result


def _readiness_blocker(store: Any, orch: Any, key: RunKey) -> str | None:
    """Why this run's results may not be readied yet, or None when they may be (FR-PIPE-26).

    Readiness is committed only after the expected manifest is durably graded: a drive that
    returns `complete` while an admitted paper has no current grade would otherwise publish a
    results revision that silently omits that paper. The results revision is also prepared once
    here, so a revision that cannot be built becomes the same named blocker instead of a
    readiness token for content nobody can read.

    A run with no pinned manifest (the legacy shape) keeps the older gate — its grading pass
    covers every paper it grades, and there is no expected set to check against.
    """
    from aeh.grade import open_grade

    manifest = orch.run_manifest(key.run_id)
    if manifest is None:
        return None
    admitted = set(manifest.admitted)
    grading = open_grade(store)
    if admitted and not admitted <= grading.current_grade_ids(key.run_id):
        return "results_not_committed"
    grading.results_revision(key.run_id, manifest)
    return None


def _settle(orch: Any, store: Any, key: RunKey, lease: Any, result: RunResult) -> None:
    """End the drive: commit readiness on a clean finish, else end the ownership by name. A run
    paused, stopped or cancelled meanwhile already ended it and is left as it is."""
    state = orch.status(key).state
    faulted = str(getattr(result, "pause_reason", None) or "").startswith(_FAULT_PREFIX)
    if state == FINISHING and getattr(result, "status", None) == "complete" and not faulted:
        try:
            blocker = _readiness_blocker(store, orch, key)
        except Exception as error:  # noqa: BLE001 - a gate that cannot answer does not publish
            LOGGER.warning("readiness gate unavailable: run=%s error=%s", key.run_id,
                           type(error).__name__)
            blocker = "results_not_committed"
        if blocker is not None:
            _end_ownership(orch, lease, blocker)
            return
        try:
            with store.cohort(key.cohort_id).transaction() as tx:
                orch.commit_results_ready(tx, key.run_id, _result_revision())
        except StaleAttemptError:
            pass  # a Pause, Stop or Cancel won the revision; its own state stands
        return
    if state in (RUNNING, FINISHING):
        # The drive ended with the run still executing and no readiness committed: a pass
        # limit, a stall it reported, or a drive that claims completion the ledger does not
        # show. Readiness is #997's gate, so nothing is committed here; the ownership ends
        # with the one truthful name for all three, resumable either way.
        _end_ownership(orch, lease, "results_not_committed")


# --- the supervisor ------------------------------------------------------------------------------


def thread_launcher(run_key: RunKey, target: Callable[[], Any]) -> threading.Thread:
    """The production launcher: one daemon thread per worker, so nothing outlives the process
    and no console window opens."""
    thread = threading.Thread(target=target, name=f"aeh-run-{run_key.run_id}", daemon=True)
    thread.start()
    return thread


class _Reserved:
    """A run an inline driver holds until its claim: reads as a live worker."""

    def is_alive(self) -> bool:
        return True

    def join(self, timeout: float | None = None) -> None:
        return None


class _Finished:
    """A worker that ran inline: already done."""

    def is_alive(self) -> bool:
        return False

    def join(self, timeout: float | None = None) -> None:
        return None


def inline_launcher(run_key: RunKey, target: Callable[[], Any]) -> _Finished:
    """Drive the worker on the caller's thread (`aeh run`, tests)."""
    target()
    return _Finished()


@dataclass
class SupervisorReport:
    """What one reconciliation did, by run id: content-free."""

    launched: tuple[str, ...] = ()
    already_running: tuple[str, ...] = ()
    blocked: tuple[tuple[str, str], ...] = ()
    reconciled: tuple[str, ...] = ()


class RunSupervisor:
    """This process's local supervisor of pinned runs (FR-PIPE-23)."""

    def __init__(
        self, data_dir: Any, *, config: Mapping[str, Any] | None = None,
        launcher: Callable[[RunKey, Callable[[], Any]], Any] | None = None,
        clock: Any = None, spec_for: Callable[..., DriveSpec] | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.config = dict(config or {})
        self._launcher = launcher or thread_launcher
        self._clock = clock
        self._spec_for = spec_for or frozen_drive_spec
        self._specs: dict[RunKey, DriveSpec] = {}
        self._workers: dict[RunKey, Any] = {}
        #: Set once a worker has made its one claim attempt.
        self._claimed: dict[RunKey, threading.Event] = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._loop: threading.Thread | None = None

    # -- handing over and waking --------------------------------------------------------------

    def register(self, run_key: Any, spec: DriveSpec) -> None:
        """Hand over the spec a launcher prepared for the run's next worker."""
        with self._lock:
            self._specs[_key(run_key)] = spec

    def discard(self, run_key: Any) -> None:
        """Drop a handed-over spec whose command was refused."""
        with self._lock:
            self._specs.pop(_key(run_key), None)

    def worker(self, run_key: Any) -> Any:
        """The run's local worker (thread-like), or None."""
        with self._lock:
            return self._workers.get(_key(run_key))

    def wake(self, run_key: Any) -> SupervisorReport:
        """Give a queued run its worker now, rather than at the next tick."""
        return self._with_store(lambda store: self._supervise(store, [_key(run_key)]))

    def reconcile_once(self) -> SupervisorReport:
        """One pass over the durable intents: every queued run gets a worker if it has none, and
        an accepted Stop or Cancel is finished. Never starts a run nobody asked to run."""
        def body(store: Any) -> SupervisorReport:
            orch = Orchestrator(store, clock=self._clock)
            keys = orch.managed_run_keys((QUEUED, STOPPING, CANCELLING))
            return self._supervise(store, list(keys))

        return self._with_store(body)

    def _with_store(self, body: Callable[[Any], SupervisorReport]) -> SupervisorReport:
        store = _open_store(str(self.data_dir))
        try:
            return body(store)
        finally:
            store.close()

    def _supervise(self, store: Any, keys: list[RunKey]) -> SupervisorReport:
        report = SupervisorReport()
        orch = Orchestrator(store, clock=self._clock)
        for key in keys:
            try:
                state = orch.status(key).state
                if state in (STOPPING, CANCELLING):
                    orch.reconcile(key)
                    report.reconciled += (key.run_id,)
                elif state == QUEUED:
                    self._ensure_worker(store, orch, key, report)
            except Exception as error:  # noqa: BLE001 - one run never stops the others
                LOGGER.warning("supervision of a run failed: run=%s error=%s", key.run_id,
                               type(error).__name__)
        return report

    def _ensure_worker(self, store: Any, orch: Any, key: RunKey,
                       report: SupervisorReport) -> None:
        with self._lock:
            running = self._workers.get(key)
            claimed = self._claimed.get(key)
            if running is not None and running.is_alive() and (
                    claimed is None or not claimed.is_set()):
                # Still on its way to the claim (or an inline driver reserved the run). A worker
                # past its claim attempt never claims again, so a queued run it outlived is a
                # new intent and gets a worker of its own; the old one's writes are fenced.
                report.already_running += (key.run_id,)
                return
            spec = self._specs.pop(key, None)
            if spec is None:
                try:
                    spec = self._spec_for(store, key, self.config)
                except WorkerBlocked as blocked:
                    _block_queued(orch, key, blocked.reason)
                    report.blocked += ((key.run_id, blocked.reason),)
                    return
            claimed = self._claimed[key] = threading.Event()
            target = self._worker_target(key, spec, claimed)
            try:
                worker = self._launcher(key, target)
            except Exception as error:  # noqa: BLE001 - a launch that failed is named
                LOGGER.warning("worker launch failed: run=%s error=%s", key.run_id,
                               type(error).__name__)
                _block_queued(orch, key, "worker_unavailable")
                report.blocked += ((key.run_id, "worker_unavailable"),)
                return
            self._workers[key] = worker
            report.launched += (key.run_id,)

    def _worker_target(self, key: RunKey, spec: DriveSpec,
                       claimed: threading.Event) -> Callable[[], Any]:
        data_dir, clock = str(self.data_dir), self._clock

        def target() -> None:
            store = None
            try:
                store = _open_store(data_dir)
                drive_pinned_run(store, key, spec, clock=clock, on_claim=claimed.set)
                if spec.after is not None and Orchestrator(store, clock=clock).status(
                        key).state == RESULTS_READY:
                    try:
                        spec.after(store)
                    except Exception as error:  # noqa: BLE001 - never fails the run
                        LOGGER.warning("after-results step failed: run=%s error=%s",
                                       key.run_id, type(error).__name__)
            except Exception as error:  # noqa: BLE001 - logged; the lifecycle names the rest
                LOGGER.warning("worker failed: run=%s error=%s", key.run_id,
                               type(error).__name__, exc_info=True)
            finally:
                claimed.set()
                if store is not None:
                    store.close()

        return target

    @contextmanager
    def reserve(self, run_key: Any) -> Iterator[None]:
        """Hold a run for a driver on the caller's thread (`aeh run`, `drive_run`) between its
        Start and its claim, so this process's tick does not launch a worker for it meanwhile.
        Another process's worker may still win the claim; the inline caller then reports it."""
        key = _key(run_key)
        with self._lock:
            self._workers[key] = _Reserved()
            self._claimed.pop(key, None)
        try:
            yield
        finally:
            with self._lock:
                if isinstance(self._workers.get(key), _Reserved):
                    del self._workers[key]

    # -- the tick ------------------------------------------------------------------------------

    def start(self) -> None:
        """Reconcile on a daemon thread every `HARNESS_PIPE_SUPERVISOR_TICK_S` until `stop`."""
        from .settings import supervisor_tick_s

        tick = supervisor_tick_s()  # validated before the loop exists
        with self._lock:
            if self._loop is not None and self._loop.is_alive():
                return
            self._stop.clear()

            def loop() -> None:
                while not self._stop.wait(tick):
                    try:
                        self.reconcile_once()
                    except Exception as error:  # noqa: BLE001 - the loop outlives a bad tick
                        LOGGER.warning("supervisor tick failed: error=%s", type(error).__name__)

            self._loop = threading.Thread(target=loop, name="aeh-run-supervisor", daemon=True)
            self._loop.start()

    def stop(self, timeout: float | None = None) -> None:
        """Stop the tick. Workers already running finish their drive."""
        self._stop.set()
        loop = self._loop
        if loop is not None:
            loop.join(timeout)


# --- one supervisor per data folder in this process --------------------------------------------

_SUPERVISORS: dict[str, RunSupervisor] = {}
_SUPERVISORS_LOCK = threading.Lock()


def supervisor_for(store_or_dir: Any, **options: Any) -> RunSupervisor | None:
    """This process's supervisor for a data folder, created on first use. None for a store with
    no data folder (nothing could open it on another thread). `options` apply on creation only;
    `config` also refreshes the configuration an existing one rehydrates with."""
    data_dir = getattr(store_or_dir, "data_dir", store_or_dir)
    if data_dir is None or not isinstance(data_dir, (str, os.PathLike)):
        return None
    folder = str(Path(data_dir).resolve())
    with _SUPERVISORS_LOCK:
        found = _SUPERVISORS.get(folder)
        if found is None:
            found = _SUPERVISORS[folder] = RunSupervisor(folder, **options)
        elif "config" in options and options["config"] is not None:
            found.config = dict(options["config"])
        return found
