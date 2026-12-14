"""`TC-E2E-04` — the air-gapped command-line run (`NFR-SYS-01`, `FR-PIPE-08`, `FR-PIPE-22`).

Issue #392 (TS-98). The block form is the gap-fix test plan §6.2: *`python -m aeh run` over
F-SYNTH with `RecordedFixtureProvider`, the socket guard active, then `python -m aeh console`
and `GET /`. Expected: exit 0; every submission graded; the socket guard records zero outbound
connection attempts; the console serves its page. Failure-path variant: kill the process at 50%
of units, run `python -m aeh recover`, rerun the run; the §4.3 differential against the
uninterrupted run is equal.*

**Where the case runs, and what is disclosed.** The plan's *Where* is E5, networking disabled
at the host. No test process can disable a host's networking, so this case runs at rung 4 with
the acceptance form the design delta gives the same journey (`FR-PIPE-22`, `CT-PIPE-17`):
`edge-local` with the recorded twin (`aeh.pipeline.runtime._LocalTwinProvider`), and a **socket
guard installed inside every process under test** that refuses and records every outbound
connection. That guard is the observable E5's condition exists to prove: if anything in the CLI,
the composed pipeline, the recorder or the console reaches out, the guard records it and the
case fails. It covers TCP connects, UDP sends, forward lookups *and* reverse resolution
(`getfqdn`/`gethostbyaddr`/`getnameinfo`), because the console's stdlib `server_bind` performs a
`getfqdn` whose reverse lookup would otherwise leave the machine unnoticed. Loopback is not
egress — the console must bind and serve — so the guard answers local name resolution locally
(never with a lookup) and the test's own `GET /` runs under `loopback_census`, which keeps the
suite's guard strict for every non-loopback host and records the fetch's loopback target.

**The corpus, and why it is captured here.** §6.2 names F-SYNTH; §4.4's data table assigns
TC-E2E-04 to F-DEV-PIPE. Neither committed corpus can be replayed by the CLI unaltered:
F-DEV-PIPE's recordings were captured through the in-process `CaptureProvider` (`PipeWorld`),
which has no `seats_as_live` attribute, so its widened cells were recorded with derived
escalation arms; the CLI's `edge-local` replay provider is the live-shaped
`_LocalTwinProvider`, which counts seats and would *not* widen those cells. F-LOCAL — the
design's eventual home for this journey, TC-PIPE-44 — has not been captured yet (T22). So the
test captures a corpus the way F-DEV-PIPE itself was captured (`pipe_world.capture`'s
precedent): it drives the composed pipeline over the first three F-SYNTH submissions with the
exact keyword set `aeh run` passes — the corpus's own extractor/synthesizer pins, the
configured escalation judges, and **no** `high_risk_criteria` / second family — recording every
reply into a temp directory. The CLI then replays that corpus with the shipped
`RecordedFixtureProvider`, request-keyed and strict. Disclosed scale: three of F-SYNTH's 350
submissions, the same subset shape `JevSynthWorld` uses for TC-E2E-05, enough for every
assertion this case makes.

**The failure path and FR-PIPE-23.** The plan's steps predate the durable-Start design. Under
FR-PIPE-23 a run that a Start command manages is continued only by a command and its worker;
`recover` deliberately does not resume a managed run (`driver.recover`'s `is_managed_run`
skip), and `aeh run` alone reports an interrupted managed run rather than claiming it. So the
variant keeps the plan's order — a real process kill at half the enumerated units, then
`python -m aeh recover` in a fresh process, then `python -m aeh run` in a fresh process — and
between the last two issues the **Resume command** the design requires (`run_command(..., "resume")`,
the console's own headless door). That is the only divergence from the plan's literal steps,
and it is the design's declared route, not a weaker oracle: the §4.3 projected tables must
still be exactly equal to the uninterrupted run's.

**The differential** is §4.3's: the five tables `evidence`, `verdict`, `criterion_score`,
`submission_grade` and `review_queue`, wall-clock columns projected out and rows ordered by
primary key. The plan names `recorded_at`, `acted_at`, `shown_at` and `latency_ms`; the
`submission_grade` row's `computed_at`, `finalized_at` and `superseded_at` are the same kind of
column and are projected for the same reason.
"""

from __future__ import annotations

import json
import os
import queue
import sqlite3
import subprocess
import sys
import textwrap
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.support import pipe_world
from tests.support.composed_synth import ComposedSynthWorld
from tests.support.conf_builders import EDGE_TRANSCRIBER, edge_cfg, edge_panel
from tests.support.guards import loopback_census
from aeh.conf import CohortRef, ModelRef, resolve_run_config
from aeh.orch import Orchestrator
from aeh.pipeline import run_to_completion

pytestmark = [pytest.mark.e2e, pytest.mark.slow]

REPO = Path(__file__).resolve().parents[2]

#: F-SYNTH submissions this case drives. Three — the F-DEV-PIPE corpus's own size — keep the
#: capture and every replay under a minute while exercising extraction, a disputed panel,
#: escalation, synthesis and grading.
SUBMISSION_COUNT = 3

#: The run and cohort both the capture and the replayed worlds declare, so the two data dirs'
#: projections are comparable row for row.
COHORT_ID = "coh-e2e-overnight"
RUN_ID = "run-e2e-airgapped"

#: The escalation seats the run config declares and the CLI derives (`escalation-arm-4/5`).
#: Edge-weights builds because `edge-local` resolves only that form; distinct from the panel.
ESCALATION_REFS = tuple(
    ModelRef(role="judge", provider="ollama",
             build_id=f"/models/escalation-{seat}.gguf@sha256:{seat * 4}",
             quantization="q4", served_as="served-model")
    for seat in (4, 5)
)

#: §4.3's differential tables, and the wall-clock columns projected out of them.
DIFF_TABLES = ("evidence", "verdict", "criterion_score", "submission_grade", "review_queue")
WALL_CLOCK_COLUMNS = frozenset({
    "recorded_at", "acted_at", "shown_at", "latency_ms",
    "computed_at", "finalized_at", "superseded_at",
})

#: The guard installed in each child process as `sitecustomize`. It must install before `aeh`
#: is imported; `PYTHONPATH` puts this directory first. It records every outbound attempt to
#: `AEH_SOCKET_GUARD_LOG` and raises, and it leaves a `.installed` marker so a test can assert
#: the guard was actually in force rather than guessing from an empty log.
GUARD_SOURCE = textwrap.dedent('''
    """The air-gapped journey's socket guard, installed at interpreter startup."""
    import json
    import os
    import socket

    _LOG = os.environ.get("AEH_SOCKET_GUARD_LOG")
    _LOCAL = {None, "", "localhost", "localhost.localdomain", "127.0.0.1", "::1"}

    def _local(host):
        return host in _LOCAL or (
            isinstance(host, str) and (host.startswith("127.") or host == "::1"))

    def _record(api, address):
        if _LOG:
            with open(_LOG, "a", encoding="utf-8") as handle:
                handle.write(json.dumps({"api": api, "address": repr(address)}) + "\\n")
        raise AssertionError(
            f"blocked {api}({address!r}) - the air-gapped journey opens no outbound socket")

    def _connect(sock, address, *args, **kwargs):
        _record("socket.connect", address)

    def _connect_ex(sock, address, *args, **kwargs):
        _record("socket.connect_ex", address)

    def _create_connection(address, *args, **kwargs):
        _record("socket.create_connection", address)

    def _sendto(sock, data, *args, **kwargs):
        _record("socket.sendto", args[-1] if args else kwargs.get("address"))

    _real_getaddrinfo = socket.getaddrinfo

    def _getaddrinfo(host, port, *args, **kwargs):
        if isinstance(host, str) and host in _LOCAL:
            return _real_getaddrinfo(host, port, *args, **kwargs)
        _record("socket.getaddrinfo", (host, port))

    # Reverse and forward name resolution are egress too, and the console's stdlib
    # `HTTPServer.server_bind` calls `getfqdn` on every bind. Loopback names are answered
    # locally (never looked up); everything else is recorded and refused. Without these,
    # the console child could perform a reverse DNS query the guard would not see.
    def _getfqdn(name=""):
        if not name or _local(name):
            return name or "localhost"
        _record("socket.getfqdn", name)

    def _gethostbyaddr(ip, *args, **kwargs):
        if _local(ip):
            return (ip, [], [ip])
        _record("socket.gethostbyaddr", ip)

    def _getnameinfo(sockaddr, *args, **kwargs):
        host = sockaddr[0] if isinstance(sockaddr, tuple) and sockaddr else sockaddr
        if _local(host):
            return (host, str(sockaddr[1]) if isinstance(sockaddr, tuple) else "")
        _record("socket.getnameinfo", sockaddr)

    def _gethostbyname(host):
        if _local(host):
            return "127.0.0.1"
        _record("socket.gethostbyname", host)

    def _gethostbyname_ex(host):
        if _local(host):
            return (host, [], ["127.0.0.1"])
        _record("socket.gethostbyname_ex", host)

    socket.socket.connect = _connect
    socket.socket.connect_ex = _connect_ex
    socket.socket.sendto = _sendto
    socket.create_connection = _create_connection
    socket.getaddrinfo = _getaddrinfo
    socket.getfqdn = _getfqdn
    socket.gethostbyaddr = _gethostbyaddr
    socket.getnameinfo = _getnameinfo
    socket.gethostbyname = _gethostbyname
    socket.gethostbyname_ex = _gethostbyname_ex

    if _LOG:
        with open(_LOG + ".installed", "w", encoding="utf-8") as marker:
            marker.write("installed\\n")
''')


# --- fixtures -------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def airgap_corpus(tmp_path_factory):
    """Capture a CLI-shaped recorded corpus over F-SYNTH's first three submissions.

    The drive is the one `aeh run` makes below the argument parsing: the extractor and
    synthesizer identities the CLI's pinned run is driven with (`pipe_world.corpus_refs()`,
    the builds F-DEV-PIPE's own recordings were captured under), a configured escalation
    ladder, and the CLI's empty `high_risk_criteria` (no second extraction family).
    `CaptureProvider` records every reply, request-keyed, into the temp recordings directory —
    F-DEV-PIPE's own capture route.
    """
    root = tmp_path_factory.mktemp("tc-e2e-04")
    recordings = root / "recordings"
    with pipe_world.pinned_uuid4():
        world = ComposedSynthWorld(root / "capture", recordings,
                                   n_submissions=SUBMISSION_COUNT, quarantine_indices=(),
                                   cohort_id=COHORT_ID, run_id=RUN_ID)
    world.build_run()
    world.start_run()
    refs = pipe_world.corpus_refs()
    judge_refs = {f"escalation-arm-{4 + index}": ref
                  for index, ref in enumerate(ESCALATION_REFS)}
    try:
        result = run_to_completion(
            world.store, world.run_id, provider=world.provider, run_config=world.resolved,
            extractor=refs["extractor"], synthesizer=refs["synthesizer"],
            judge_refs=judge_refs, high_risk_criteria=())
    finally:
        world.store.close()
    assert result.status == "complete", (
        f"fixture: the capture drive did not complete: {result.status!r} "
        f"({result.pause_reason!r})")
    recordings_list = sorted(recordings.glob("*.json"))
    assert recordings_list, "fixture: the capture wrote no recordings"
    return SimpleNamespace(root=root, recordings=recordings, refs=refs)


# --- helpers --------------------------------------------------------------------------------


def _guard_dir(root: Path) -> Path:
    directory = root / "guard"
    directory.mkdir(exist_ok=True)
    (directory / "sitecustomize.py").write_text(GUARD_SOURCE, encoding="utf-8")
    return directory


def _child_env(corpus, guard_dir: Path, log: Path) -> dict[str, str]:
    """The child's environment: the checkout's `aeh`, the guard first on `PYTHONPATH`, the
    recorded corpus as the only provider, and every knob the drive froze in the one place a
    subprocess can see it. `HARNESS_*` from the caller is dropped so a developer's shell cannot
    change what the journey resolves."""
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith("HARNESS_")}
    env.update({
        "PYTHONPATH": os.pathsep.join([str(guard_dir), str(REPO / "src"), str(REPO)]),
        "PYTHONUNBUFFERED": "1",
        "AEH_SOCKET_GUARD_LOG": str(log),
        "HARNESS_PROFILE": "edge-local",
        "HARNESS_HARDWARE_PROFILE": "unified-large",
        "HARNESS_FIXTURE_DIR": str(corpus.recordings),
        "HARNESS_DECISION_ENGINE": "off",
        # The corpus's own escalation budget (`pipe_world.CORPUS_ESCALATION_BUDGET`): at the
        # shipped default this cohort's disputed cells defer and the run never completes.
        "HARNESS_ORCH_ESCALATION_BUDGET": pipe_world.CORPUS_ESCALATION_BUDGET,
        "HARNESS_ORCH_RANDOM_ARM_RATE": "0",
        # The kill polls the ledger every 5 ms; the pass sleep only paces stalled re-passes,
        # so it is a cadence bound, never the kill's synchronisation. The short TTL and
        # heartbeat let the dead driver's ownership (and the work-unit leases) end before
        # `recover` runs. Production values elsewhere.
        "HARNESS_PIPE_PASS_SLEEP_MS": "100",
        "HARNESS_ORCH_LEASE_SECONDS": "1",
        "HARNESS_ORCH_DRIVER_TTL_S": "1",
        "HARNESS_ORCH_DRIVER_HEARTBEAT_S": "0.5",
        "HARNESS_INGEST_DPI": "72",
        "HARNESS_INGEST_V4_SEMANTIC_FLOOR": "0.0",
        "HARNESS_CONSOLE_AUTO_OPEN": "0",
    })
    return env


def _run_config_document() -> str:
    """The `--config` file both CLI commands load: the same `edge_cfg` the world resolves,
    with the escalation ladder the run freezes (FR-CONF-41)."""
    def table(name: str, ref: ModelRef, *, array: bool = False) -> list[str]:
        lines = [f"[[{name}]]" if array else f"[{name}]"]
        for field in ("role", "provider", "build_id", "quantization", "served_as"):
            value = getattr(ref, field)
            if value is not None:
                lines.append(f"{field} = {json.dumps(value)}")
        return lines

    lines = ['prompt_template_v = "judge-prompt/7"', "[profiles.edge-local]",
             'HARNESS_HARDWARE_PROFILE = "unified-large"',
             'HARNESS_DECISION_ENGINE = "off"']
    lines += table("profiles.edge-local.transcriber", EDGE_TRANSCRIBER)
    for ref in edge_panel(3):
        lines += table("profiles.edge-local.panel", ref, array=True)
    for ref in ESCALATION_REFS:
        lines += table("profiles.edge-local.escalation_judge", ref, array=True)
    return "\n".join(lines) + "\n"


def _build_cli_world(corpus, data_dir: Path, config_path: Path) -> SimpleNamespace:
    """Ingest the corpus into a fresh data dir and create the run the CLI will drive.

    The run is created through the real orchestrator with the corpus's model pins and the
    escalation jury frozen on its config — the console's Start shape, and the only way the CLI
    can replay a corpus whose extractor/synthesizer builds are not `edge-local`-resolvable pin
    forms. Nothing is driven here: every stage below runs in the CLI's own process.
    """
    with pipe_world.pinned_uuid4():
        world = ComposedSynthWorld(data_dir, corpus.recordings,
                                   n_submissions=SUBMISSION_COUNT, quarantine_indices=(),
                                   cohort_id=COHORT_ID, run_id=RUN_ID,
                                   record_as_you_go=False)
    try:
        world.orchestrator = Orchestrator(world.store, provider=world.provider)
        resolved = resolve_run_config(
            edge_cfg(panel=world.panel_refs, escalation_judge=list(ESCALATION_REFS),
                     **world._run_cfg_overrides()),
            CohortRef(cohort_id=world.cohort_id, consent_class="synthetic"))
        run_id = world.orchestrator.create_run(
            world.cohort_id, world.version, resolved, run_id=world.run_id,
            model_pins={"extractor": corpus.refs["extractor"],
                        "synthesizer": corpus.refs["synthesizer"]},
            escalation_refs=ESCALATION_REFS)
        cohort_id, version = world.cohort_id, world.version
    finally:
        world.store.close()
    config_path.write_text(_run_config_document(), encoding="utf-8")
    return SimpleNamespace(data_dir=data_dir, run_id=run_id, cohort_id=cohort_id,
                           version=version, config=config_path)


def _cli(corpus, world: SimpleNamespace, guard_dir: Path, log: Path, subcommand: str,
         *arguments: str) -> tuple[list[str], dict[str, str]]:
    command = [sys.executable, "-m", "aeh", subcommand,
               "--data-dir", str(world.data_dir), *arguments]
    if subcommand in {"run", "console"}:
        command += ["--config", str(world.config)]
    return command, _child_env(corpus, guard_dir, log)


def _run_cli(corpus, world, guard_dir, log, *, timeout: int = 900):
    command, env = _cli(corpus, world, guard_dir, log, "run",
                        "--cohort", world.cohort_id, "--package-version", world.version)
    return subprocess.run(command, capture_output=True, text=True, env=env, cwd=str(REPO),
                          timeout=timeout)


def _result_of(done: subprocess.CompletedProcess) -> dict:
    """The `RunResult` JSON the CLI prints last, after the profile banner."""
    lines = done.stdout.splitlines()
    start = max(index for index, line in enumerate(lines) if line == "{")
    return json.loads("\n".join(lines[start:]))


def _is_loopback(attempt) -> bool:
    address = attempt.address
    host = address[0] if isinstance(address, tuple) and address else address
    return host in {"127.0.0.1", "::1", "localhost"}


def _attempts(log: Path) -> list[dict]:
    assert (log.parent / (log.name + ".installed")).exists(), (
        f"the socket guard was not installed in the process that logged to {log} - "
        "PYTHONPATH did not put its sitecustomize first, so the zero-egress claim is vacuous")
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def _cohort_db(data_dir: Path, cohort_id: str) -> Path:
    return data_dir / "cohorts" / f"{cohort_id}.sqlite"


def _read_after_child(operation):
    """Run a SQLite read against a store a child process just wrote, retrying the Windows
    "disk I/O error" transient.

    A terminated process's file mapping is released asynchronously; the RES-25 discovery
    (`test_ts134_closeout_pipe.py`) is that the first read after (or while) a child exits can
    meet it for a moment. The retry does not soften any assertion — the same read runs, and a
    persistent I/O error still fails the case.
    """
    for _attempt in range(50):
        try:
            return operation()
        except sqlite3.OperationalError as error:
            if "disk I/O" not in str(error):
                raise
            time.sleep(0.2)
    pytest.fail("TC-E2E-04: a store stayed unreadable for 10 s after its writer exited")


def _projection(data_dir: Path, cohort_id: str) -> dict[str, list[tuple]]:
    """§4.3's five tables, wall-clock columns projected out, rows ordered by primary key."""
    def read() -> dict[str, list[tuple]]:
        database = sqlite3.connect(_cohort_db(data_dir, cohort_id))
        try:
            projected: dict[str, list[tuple]] = {}
            for table in DIFF_TABLES:
                info = list(database.execute(f"PRAGMA table_info({table})"))
                columns = [row[1] for row in info if row[1] not in WALL_CLOCK_COLUMNS]
                primary_key = [row[1] for row in sorted(
                    (r for r in info if r[5]), key=lambda r: r[5])]
                order = ", ".join(primary_key or columns)
                rows = database.execute(
                    f"SELECT {', '.join(columns)} FROM {table} ORDER BY {order}").fetchall()
                projected[table] = rows
            return projected
        finally:
            database.close()

    return _read_after_child(read)


def _failed_calls(data_dir: Path, cohort_id: str) -> list[dict]:
    """Every AI-call journal record in the data folder whose outcome is `failed`.

    The replay must *replay*: an empty failed-call set is the positive half of "the recorded
    corpus answered every request the CLI's drive made". A run can still reach `complete` with
    unanswered narratives (they are not the grading path), so exit 0 alone would not catch a
    corpus/drive mismatch — this does.
    """
    failures: list[dict] = []
    for path in sorted((data_dir / "logs" / "ai-calls").rglob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                # A process killed mid-write can leave a partial line. That is the kill's own
                # artefact, not a provider failure; every complete record is still checked.
                continue
            if record.get("outcome") == "failed" and record.get("cohort_id") == cohort_id:
                failures.append(record)
    return failures


def _current_grades(data_dir: Path, cohort_id: str, run_id: str) -> list[dict]:
    def read() -> list[dict]:
        database = sqlite3.connect(_cohort_db(data_dir, cohort_id))
        database.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in database.execute(
                "SELECT submission_id, grade, total, state FROM submission_grade "
                "WHERE run_id = ? AND is_current = 1 ORDER BY submission_id", (run_id,))]
        finally:
            database.close()

    return _read_after_child(read)


def _unit_counts(data_dir: Path, cohort_id: str, run_id: str) -> tuple[int, int]:
    """`(done, enumerated)` work units at the moment of the read."""
    def read() -> tuple[int, int]:
        database = sqlite3.connect(f"file:{_cohort_db(data_dir, cohort_id)}?mode=ro", uri=True)
        try:
            total = database.execute(
                "SELECT COUNT(*) FROM work_unit WHERE run_id = ?", (run_id,)).fetchone()[0]
            done = database.execute(
                "SELECT COUNT(*) FROM work_unit WHERE run_id = ? AND status = 'done'",
                (run_id,)).fetchone()[0]
            return int(done), int(total)
        finally:
            database.close()

    return _read_after_child(read)


def _open_store_after_child(data_dir: Path):
    """Open a store a child process left behind, under the same disk-I/O retry."""
    from aeh.store import open_store

    return _read_after_child(lambda: open_store(data_dir))


# --- the uninterrupted run, shared by both arms ---------------------------------------------


@pytest.fixture(scope="module")
def uninterrupted(airgap_corpus, tmp_path_factory):
    """The control: one `python -m aeh run` over the recorded corpus, uninterrupted."""
    root = tmp_path_factory.mktemp("tc-e2e-04-control")
    world = _build_cli_world(airgap_corpus, root / "data", root / "harness.toml")
    guard_dir = _guard_dir(root)
    log = root / "guard-run.jsonl"
    done = _run_cli(airgap_corpus, world, guard_dir, log)
    return SimpleNamespace(corpus=airgap_corpus, world=world, guard_dir=guard_dir, log=log,
                           done=done,
                           projection=_projection(world.data_dir, world.cohort_id))


# --- TC-E2E-04: the air-gapped command-line run ---------------------------------------------


def test_tc_e2e_04_the_cli_run_completes_grades_every_submission_and_opens_no_socket(uninterrupted):
    """`python -m aeh run` over the recorded corpus: exit 0, `complete`, every submission
    graded, and not one outbound connection attempt in the child process.

    The child's guard is the oracle. It is a `sitecustomize` installed before `aeh` loads, so
    it sees every socket call the pipeline could make, including one swallowed by an
    `except Exception`; its `.installed` marker keeps "zero attempts" from being the vacuous
    absence of a guard.
    """
    done = uninterrupted.done
    assert done.returncode == 0, (
        f"TC-E2E-04: the air-gapped CLI run exited {done.returncode}, not 0. "
        f"stdout tail:\n{done.stdout[-2500:]}\nstderr:\n{done.stderr[-2500:]}")
    result = _result_of(done)
    assert result["status"] == "complete", result
    assert _attempts(uninterrupted.log) == [], (
        f"TC-E2E-04: the run process made outbound connection attempt(s): "
        f"{_attempts(uninterrupted.log)}")

    grades = _current_grades(uninterrupted.world.data_dir, uninterrupted.world.cohort_id,
                             uninterrupted.world.run_id)
    submissions = SUBMISSION_COUNT
    assert len(grades) == submissions, (
        f"TC-E2E-04: {len(grades)} current grade(s) for {submissions} admitted submission(s) - "
        "every submission must be graded (FR-PIPE-06)")
    assert {grade["state"] for grade in grades} == {"final"}, (
        f"TC-E2E-04: a grade is not final after a complete run: {grades}")
    failures = _failed_calls(uninterrupted.world.data_dir, uninterrupted.world.cohort_id)
    assert failures == [], (
        f"TC-E2E-04: {len(failures)} model request(s) missed the recorded corpus during the "
        f"replay; the air-gapped run must answer every request from the recordings, not "
        f"recover from a miss. First: {failures[0] if failures else None}")


def test_tc_e2e_04_the_console_serves_its_page_with_no_egress(uninterrupted, network_guard):
    """`python -m aeh console` over the same data folder serves `GET /` (200), and the console
    process makes no outbound attempt either.

    The fetch is the test's own loopback connection; `loopback_census` keeps the suite's guard
    strict for every non-loopback host and records the target so the readable assertion is
    "the fetch went to loopback", not merely "a request was made".
    """
    guard_dir = _guard_dir(uninterrupted.world.data_dir.parent)
    log = uninterrupted.world.data_dir.parent / "guard-console.jsonl"
    command, env = _cli(uninterrupted.corpus, uninterrupted.world, guard_dir, log,
                        "console", "--no-open")
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, env=env, cwd=str(REPO))
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(line) for line in process.stdout],
                     daemon=True).start()
    port = None
    try:
        deadline = time.monotonic() + 90
        while port is None:
            if process.poll() is not None:
                pytest.fail("TC-E2E-04: the console exited before it served: "
                            f"{process.stderr.read()[-2000:]}")
            try:
                line = lines.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                pytest.fail("TC-E2E-04: the console never reported its port")
            if "listening on port" in line:
                port = int(line.split("listening on port", 1)[1].split()[0])
        with loopback_census(network_guard) as census:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=60) as response:
                page = response.read()
                assert response.status == 200
        assert census, "TC-E2E-04: the fetch made no loopback connection"
        assert all(_is_loopback(attempt) for attempt in census), (
            f"TC-E2E-04: the console fetch left loopback: {census}")
        assert page.lstrip().lower().startswith(b"<!doctype html"), page[:120]
        assert b"<html" in page.lower(), page[:120]
    finally:
        process.terminate()
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
    assert _attempts(log) == [], (
        f"TC-E2E-04: the console process made outbound connection attempt(s): {_attempts(log)}")


def test_tc_e2e_04_a_kill_at_half_the_units_recovers_to_the_same_result(airgap_corpus,
                                                                       uninterrupted,
                                                                       tmp_path_factory):
    """The failure-path variant: a real `TerminateProcess` at ≥50% of the enumerated units,
    `python -m aeh recover` in a fresh process, the design's Resume command, then
    `python -m aeh run` in a fresh process. The §4.3 projected tables equal the uninterrupted
    run's, exactly.

    The kill is made from outside by polling the run's own ledger, not injected: the process
    dies with its leases held, which is the injury recovery exists to repair. The poll reads
    the ledger every 5 ms and kills the moment the done count reaches half of the units the
    run enumerated; the assertion below fails loudly, naming both counts, if the drive
    finished before the poll could observe it — the test never asserts on a run it did not
    actually interrupt.
    """
    root = tmp_path_factory.mktemp("tc-e2e-04-killed")
    world = _build_cli_world(airgap_corpus, root / "data", root / "harness.toml")
    guard_dir = _guard_dir(root)
    run_log = root / "guard-killed-run.jsonl"
    recover_log = root / "guard-killed-recover.jsonl"
    resume_log = root / "guard-killed-resume.jsonl"

    command, env = _cli(airgap_corpus, world, guard_dir, run_log, "run",
                        "--cohort", world.cohort_id, "--package-version", world.version)
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, env=env, cwd=str(REPO))
    deadline = time.monotonic() + 120
    total = 0
    while total == 0 and time.monotonic() < deadline:
        try:
            _done, total = _unit_counts(world.data_dir, world.cohort_id, world.run_id)
        except sqlite3.OperationalError:
            total = 0
        if total == 0:
            time.sleep(0.01)
    assert total > 0, "TC-E2E-04: the run enumerated no units, so there was nothing to kill"
    halfway = total // 2
    killed_at = 0
    try:
        while process.poll() is None and time.monotonic() < deadline:
            try:
                done, _total = _unit_counts(world.data_dir, world.cohort_id, world.run_id)
            except sqlite3.OperationalError:
                done = 0
            if done >= halfway:
                process.kill()  # TerminateProcess on Windows, SIGKILL on POSIX
                killed_at = done
                break
            time.sleep(0.005)
        process.wait(timeout=60)
    finally:
        if process.poll() is None:
            process.kill()
    assert halfway <= killed_at < total, (
        "TC-E2E-04: the kill did not land mid-run - it saw "
        f"{killed_at} of {total} enumerated unit(s) done (halfway {halfway}). At or past the "
        "enumerated total the drive had already finished its work, so recovery would be "
        "trivial and the variant would not test an interrupted run")
    assert process.returncode != 0, (
        "TC-E2E-04: the killed process reported success, so it was not killed mid-run")

    # The driver's ownership ends at its TTL; `recover` is the plan's step and must be clean.
    time.sleep(2.0)
    recover_command, recover_env = _cli(airgap_corpus, world, guard_dir, recover_log,
                                        "recover")
    recovered = subprocess.run(recover_command, capture_output=True, text=True,
                               env=recover_env, cwd=str(REPO), timeout=600)
    assert recovered.returncode == 0, (
        f"TC-E2E-04: `python -m aeh recover` exited {recovered.returncode}:\n"
        f"{recovered.stderr[-2000:]}")
    assert _attempts(recover_log) == [], (
        f"TC-E2E-04: the recover process made outbound connection attempt(s): "
        f"{_attempts(recover_log)}")

    # FR-PIPE-23: an interrupted managed run is continued by a Resume command, its declared
    # door. `recover` deliberately leaves a managed run to its own command and driver.
    from aeh.pipeline.supervisor import run_command, run_status
    from aeh.store import open_store

    store = _open_store_after_child(world.data_dir)
    try:
        status = run_status(store, (world.cohort_id, world.run_id))
        assert status.state == "interrupted", (
            f"TC-E2E-04: the killed run projects {status.state!r}, not interrupted "
            f"({status.reason!r}) - recovery was not required")
        receipt = run_command(store, (world.cohort_id, world.run_id), "resume",
                              expected_revision=status.revision, wake=False)
        assert receipt.accepted, f"TC-E2E-04: the Resume was refused: {receipt!r}"
    finally:
        store.close()

    resumed = _run_cli(airgap_corpus, world, guard_dir, resume_log)
    assert resumed.returncode == 0, (
        f"TC-E2E-04: the resumed run exited {resumed.returncode}, not 0:\n"
        f"{resumed.stdout[-2500:]}\n{resumed.stderr[-2500:]}")
    result = _result_of(resumed)
    assert result["status"] == "complete", result
    assert _attempts(run_log) == [], (
        f"TC-E2E-04: the killed run made outbound connection attempt(s): {_attempts(run_log)}")
    assert _attempts(resume_log) == [], (
        f"TC-E2E-04: the resumed run made outbound connection attempt(s): "
        f"{_attempts(resume_log)}")
    failures = _failed_calls(world.data_dir, world.cohort_id)
    assert failures == [], (
        f"TC-E2E-04: {len(failures)} model request(s) missed the recorded corpus across the "
        f"killed and resumed drives; recovery replays, it never asks for something the "
        f"recordings do not hold. First: {failures[0] if failures else None}")

    recovered_projection = _projection(world.data_dir, world.cohort_id)
    control_projection = uninterrupted.projection
    for table in DIFF_TABLES:
        assert recovered_projection[table] == control_projection[table], (
            f"TC-E2E-04: the §4.3 table {table!r} differs between the killed-and-recovered "
            f"run ({len(recovered_projection[table])} row(s)) and the uninterrupted run "
            f"({len(control_projection[table])} row(s)); a restart replays, it never "
            "recomputes (NFR-PIPE-01, CT-PIPE-03)")
    assert len(recovered_projection["submission_grade"]) == SUBMISSION_COUNT
