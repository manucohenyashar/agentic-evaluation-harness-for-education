"""The run-control clocks' knobs (FR-ORCH-47), read at call time and checked as a set."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import WorkLedgerError
from .settings import MAX_ATTEMPTS_ENV, ORCH_MAX_ATTEMPTS, _env_float, _env_int

#: How often a driver renews its ownership, in seconds.
DRIVER_HEARTBEAT_ENV = "HARNESS_ORCH_DRIVER_HEARTBEAT_S"
DRIVER_HEARTBEAT_DEFAULT = 5.0

#: How long ownership lasts without a renewal.
DRIVER_TTL_ENV = "HARNESS_ORCH_DRIVER_TTL_S"
DRIVER_TTL_DEFAULT = 20.0

#: How long a queued run may wait for a worker before it is Blocked.
PICKUP_DEADLINE_ENV = "HARNESS_ORCH_PICKUP_DEADLINE_S"
PICKUP_DEADLINE_DEFAULT = 60.0

#: How long an owned run may go without progress when no step or declared wait is active.
NO_HEADWAY_ENV = "HARNESS_ORCH_NO_HEADWAY_S"
NO_HEADWAY_DEFAULT = 60.0

#: The longest declared waits may hold a run open, counted from its last progress.
MAX_WAIT_ENV = "HARNESS_ORCH_MAX_WAIT_S"
MAX_WAIT_DEFAULT = 900.0

#: One step's deadline. Unset, it is derived from the provider deadlines (`step_deadline_s`).
STEP_DEADLINE_ENV = "HARNESS_ORCH_STEP_DEADLINE_S"

_LONGEST_S = 86_400.0


@dataclass(frozen=True)
class RunControlIntervals:
    """The five intervals, validated together."""

    heartbeat_s: float
    ttl_s: float
    pickup_s: float
    no_headway_s: float
    max_wait_s: float


def _seconds(name: str, default: float) -> float:
    return _env_float(name, default, low=0.001, high=_LONGEST_S)


def run_control_intervals() -> RunControlIntervals:
    """The configured intervals. Refused when a heartbeat could not arrive before the lease ends."""
    found = RunControlIntervals(
        heartbeat_s=_seconds(DRIVER_HEARTBEAT_ENV, DRIVER_HEARTBEAT_DEFAULT),
        ttl_s=_seconds(DRIVER_TTL_ENV, DRIVER_TTL_DEFAULT),
        pickup_s=_seconds(PICKUP_DEADLINE_ENV, PICKUP_DEADLINE_DEFAULT),
        no_headway_s=_seconds(NO_HEADWAY_ENV, NO_HEADWAY_DEFAULT),
        max_wait_s=_seconds(MAX_WAIT_ENV, MAX_WAIT_DEFAULT),
    )
    if found.heartbeat_s >= found.ttl_s:
        raise WorkLedgerError(
            f"{DRIVER_HEARTBEAT_ENV}={found.heartbeat_s} must be below "
            f"{DRIVER_TTL_ENV}={found.ttl_s}: a lease that ends before its first renewal "
            "would interrupt every run.")
    return found


def step_deadline_s() -> float:
    """One step's bounded deadline, derived from the configured provider deadlines.

    A unit makes at most two model passes (the second extraction family, or Jev and then the
    judge), each with the ledger's attempts, each attempt with the provider's transport retries,
    and each retry waiting at most the Retry-After ceiling. `HARNESS_ORCH_STEP_DEADLINE_S`
    overrides the product.
    """
    from aeh.prov.settings import (
        DEFAULT_RETRY_AFTER_CEILING_S, DEFAULT_RETRY_MAX, RETRY_AFTER_CEILING_S_ENV,
        RETRY_MAX_ENV, call_timeout_s,
    )

    retries = _env_float(RETRY_MAX_ENV, DEFAULT_RETRY_MAX, low=0, high=1000)
    ceiling = _env_float(RETRY_AFTER_CEILING_S_ENV, DEFAULT_RETRY_AFTER_CEILING_S,
                         low=0, high=_LONGEST_S)
    calls = 2 * _env_int(MAX_ATTEMPTS_ENV, ORCH_MAX_ATTEMPTS)
    derived = calls * (call_timeout_s() * (1 + retries) + ceiling * retries)
    return _seconds(STEP_DEADLINE_ENV, min(derived, _LONGEST_S))
