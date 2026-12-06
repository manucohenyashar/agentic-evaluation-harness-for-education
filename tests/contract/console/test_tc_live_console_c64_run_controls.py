"""`TC-LIVE-CONSOLE-C-64` (issue #975, TS-177) — run reads and lifecycle controls never
fabricate success.

Test plan §4.8.1.4 (`CT-CONSOLE-64`, `FR-CONSOLE-102`), consumed by `M-UI`; rung 3.

| Case | Clause | What is asserted |
|---|---|---|
| `TC-LIVE-CONSOLE-C-64` | `CT-CONSOLE-64` | The run read exposes one actionable state (status, revision, enumerated operations) and the Monitor and past-tests views agree at that revision. The enumerated `pause-run`/`resume-run`/`stop-run`/`cancel-run`/`delete-run` commands answer the designed matrix: accepted async transition `202`, malformed `400`, unknown/out-of-scope run `404`, stale/illegal `409`, unavailable authority `503`. A legacy HTTP 200 carrying `dispatched:false` is never success. |

**State.** The run-control surface (`pause-run` and the rest, the per-run revision/actions
projection) is #1001's and is green on `main`; the case runs unmarked. It is written against the interface named in
detailed design §4.8.7 ("Use explicit `pause-run`, `resume-run`, `stop-run`, `cancel-run`,
`delete-run` semantics"; "A command carries cohort, run, idempotency key, expected revision and
confirmation for Delete"; the `400/404/409/503/202` matrix).

**Stimulus, not mock.** The 503 arm replaces the console's store with a proxy whose `cohort()`
raises `sqlite3.OperationalError`, the authority-unavailable fault the design names. The other
arms are real HTTP against the real loopback server; no response is canned.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from tests.support.console_redesign_world import _request, served_console
from tests.support.console_world import seed_scored_run

pytestmark = pytest.mark.contract

ENUMERATED = ("pause-run", "resume-run", "stop-run", "cancel-run", "delete-run")

#: Keys a view may use for the same two facts. The design pins the facts, not the JSON spelling,
#: so the test accepts the spellings a reader would recognize and still requires one of them.
ACTION_KEYS = ("actions", "available_actions", "controls")
REVISION_KEYS = ("revision", "run_revision")


def _get(port: int, path: str) -> dict:
    status, _headers, raw = _request(port, "GET", path)
    assert status == 200, f"GET {path} answered {status}: {raw[:400]!r}"
    return json.loads(raw)


def _post(port: int, slug: str, body: dict) -> tuple[int, dict]:
    status, _headers, raw = _request(port, "POST", f"/api/v1/actions/{slug}", body)
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {"raw": raw.decode("utf-8", "replace")[:400]}
    return status, payload


def _actions_of(view: dict) -> list[str] | None:
    for key in ACTION_KEYS:
        value = view.get(key)
        if isinstance(value, list):
            return [entry.get("action", entry.get("slug", entry)) if isinstance(entry, dict)
                    else str(entry) for entry in value]
    return None


def _revision_of(view: dict) -> object:
    for key in REVISION_KEYS:
        if view.get(key) is not None:
            return view[key]
    return None


def _success(payload: dict) -> bool:
    """A durable acceptance, never a transport-level 200 alone."""
    return (payload.get("dispatched") is True or payload.get("accepted") is True
            or payload.get("receipt") == "accepted")


class _UnavailableStore:
    """The console's store with its cohort authority refusing: the design's `503` stimulus."""

    def __init__(self, inner):
        self._inner = inner

    @property
    def data_dir(self):
        return self._inner.data_dir

    def cohort(self, *_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked")

    def __getattr__(self, name):
        return getattr(self._inner, name)


def test_tc_live_console_c64_run_reads_and_controls_never_fabricate_success(served_console):
    """`TC-LIVE-CONSOLE-C-64` / `CT-CONSOLE-64`, the whole matrix collected into one failure."""
    server, port, store, _data_dir = served_console
    world = seed_scored_run(store, submissions=1)
    with store.cohort(world.cohort_id).transaction() as tx:
        tx.execute("UPDATE run SET status='running' WHERE run_id=:r", r=world.run_id)

    problems: list[str] = []

    monitor = _get(port, f"/api/v1/monitor?run_id={world.run_id}")
    past = _get(port, "/api/v1/past-tests")
    past_run = next((run for run in past.get("runs", []) if run.get("run_id") == world.run_id),
                    None)
    if past_run is None:
        problems.append("past-tests does not list the run, so its revision cannot agree")
        past_run = {}

    if monitor.get("status") != "running":
        problems.append(f"monitor status is {monitor.get('status')!r}, not the run's 'running'")
    if past_run.get("status") != "running":
        problems.append(
            f"past-tests status is {past_run.get('status')!r}, not the run's 'running'")

    revision = _revision_of(monitor)
    if revision is None:
        problems.append("the run read exposes no revision; a command cannot name the one it saw")
    actions = _actions_of(monitor)
    if actions is None:
        problems.append(
            "the run read exposes no enumerated actions; Jobs/Monitor cannot show the same "
            "controls")
    else:
        missing = sorted(set(ENUMERATED) - set(actions))
        if missing:
            problems.append(f"the run read omits the enumerated operations {missing}")

    if past_run:
        if _revision_of(past_run) != revision:
            problems.append(
                f"Monitor and past-tests disagree on the revision "
                f"({_revision_of(past_run)!r} vs {revision!r})")
        if _actions_of(past_run) is not None and _actions_of(past_run) != actions:
            problems.append(
                f"Monitor and past-tests disagree on the operations "
                f"({_actions_of(past_run)!r} vs {actions!r})")

    expected_revision = revision if revision is not None else 1
    valid = {
        "cohort_id": world.cohort_id,
        "run_id": world.run_id,
        "command_id": "cmd-c64-1",
        "expected_revision": expected_revision,
    }

    status, accepted = _post(port, "pause-run", valid)
    if status != 202:
        problems.append(f"pause-run on a valid command answered {status}, not 202: {accepted!r}")
    elif not _success(accepted):
        problems.append(f"the 202 answer is not a durable acceptance: {accepted!r}")

    status, malformed = _post(port, "pause-run", {"run_id": world.run_id})
    if status != 400:
        problems.append(f"a malformed command answered {status}, not 400: {malformed!r}")

    unknown = dict(valid, run_id="no-such-run-c64")
    status, out_of_scope = _post(port, "resume-run", unknown)
    if status != 404:
        problems.append(
            f"an unknown run answered {status}, not 404: {out_of_scope!r}")

    stale = dict(valid, expected_revision=(
        expected_revision - 1 if isinstance(expected_revision, int) else 0))
    status, refused = _post(port, "stop-run", stale)
    if status != 409:
        problems.append(f"a stale revision answered {status}, not 409: {refused!r}")

    # Authority temporarily unavailable: the store's cohort read fails.
    original = server.app._store
    server.app._store = _UnavailableStore(original)
    try:
        status, unavailable = _post(port, "cancel-run", valid)
    finally:
        server.app._store = original
    if status != 503:
        problems.append(
            f"an unavailable authority answered {status}, not 503: {unavailable!r}")

    # The old run-specific alias: an HTTP 200 with dispatched:false is not success.
    status, legacy = _post(port, "cancel-job", {"job_id": "no-such-job-c64"})
    if status != 200:
        problems.append(f"the legacy cancel-job alias answered {status}, not 200: {legacy!r}")
    elif legacy.get("dispatched") is not False:
        problems.append(
            f"the legacy refusal is not marked unsuccessful: {legacy!r}")
    elif _success(legacy):
        problems.append(f"the legacy refusal is represented as success: {legacy!r}")

    assert not problems, (
        "TC-LIVE-CONSOLE-C-64 (written ahead of #1001): the run-control surface does not yet "
        "satisfy the clause:\n  " + "\n  ".join(problems))


def test_tc_live_console_c64_jobs_explain_a_blocker_without_leaking_the_ledger(served_console):
    """The readable blocker, its remedy and permitted control are one run projection."""
    _server, port, store, _ = served_console
    world = seed_scored_run(store, submissions=1)
    with store.cohort(world.cohort_id).transaction() as tx:
        tx.execute("UPDATE run SET status='paused', pause_reason=:why WHERE run_id=:r",
                   r=world.run_id, why="RuntimeError: private-provider-body-sentinel")
        tx.execute(
            "INSERT OR REPLACE INTO run_lifecycle "
            "(run_id, revision, state, phase, reason, config_digest, generation, state_entered_at) "
            "VALUES (:r, 7, 'blocked', 'finishing', 'results_not_committed', 'fixture', 1, "
            "'2026-12-05T14:07:03+00:00')", r=world.run_id)

    listing = _get(port, "/api/v1/jobs")
    row = next(item for item in listing["jobs"] if item["job_id"] == world.run_id)
    detail = _get(port, f"/api/v1/jobs/{world.run_id}")
    monitor = _get(port, f"/api/v1/monitor?run_id={world.run_id}")
    assert row["state"] == detail["state"] == monitor["status"] == "blocked"
    assert row["revision"] == detail["revision"] == monitor["revision"] == 7
    assert row["error"] == detail["error"] == monitor["error"]
    assert row["error"]["detail"] == "Grading stopped before its results were prepared."
    assert "finishing steps" in row["error"]["next_action"]
    assert "resume-run" in row["available_actions"]
    assert "private-provider-body-sentinel" not in json.dumps([row, detail, monitor])

    stale, refused = _post(port, "resume-run", {
        "cohort_id": world.cohort_id,
        "run_id": world.run_id,
        "command_id": "stale-job-resume",
        "expected_revision": 6,
    })
    assert stale == 409 and not _success(refused)
    assert _get(port, f"/api/v1/jobs/{world.run_id}")["revision"] == 7
