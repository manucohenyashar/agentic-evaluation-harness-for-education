#!/usr/bin/env python3
"""Rehearse stored rubric agreement with scripted bands; no provider or recordings.

    python docs/live-tests/sample-materials/rehearse_agreement.py [--pairs 29|30|32]

The response text and both simulated marks are in agreement-pairs.csv. We seed only the
machine bands, then draft the teacher bands through M-REVIEW and promote through M-PIPE.
The scratch store is discarded. This is a checkout-only rehearsal (needs the dev install).
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(REPO), str(REPO / "src")]

# Load the complete migration chain before opening a store.
import aeh.agg, aeh.det, aeh.extract, aeh.grade, aeh.ingest, aeh.integ  # noqa: E401,E402,F401
import aeh.judge, aeh.orch, aeh.pkg, aeh.review, aeh.synth  # noqa: E401,E402,F401
from aeh.stats import package_record  # noqa: E402
from tests.support.validity_seed import HOLISTIC, HOLISTIC_BANDS, ValidityStore  # noqa: E402

# Independent known values from TC-STATS-44's confusion counts, not recomputed here.
EXPECTED = {29: None, 30: (23, 93 / 163, 66 / 101), 32: (25, 49 / 81, 121 / 177)}


def read_samples() -> dict[str, list[dict[str, str]]]:
    classes: dict[str, list[dict[str, str]]] = {"A": [], "C": []}
    seen: set[str] = set()
    with (HERE / "agreement-pairs.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            group, answer_id = row["administration"], row["answer_id"]
            if (group not in classes or not answer_id or answer_id in seen or not row["response"]
                    or any(row[key] not in HOLISTIC_BANDS for key in (
                        "simulated_teacher_band", "simulated_machine_band"))):
                raise ValueError(f"Invalid or duplicate rehearsal row: {row!r}")
            seen.add(answer_id)
            classes[group].append(row)
    if (len(classes["A"]), len(classes["C"])) != (12, 20):
        raise ValueError("Expected 12 sample rows for class A and 20 for class C")
    return classes


def administer(world: ValidityStore, cohort: str, rows: list[dict[str, str]], count: int) -> None:
    run = world.administer(cohort, {HOLISTIC: [row["simulated_machine_band"] for row in rows]})
    seats = world.draw(run, max(15, len(rows)))
    teacher = {(run.submission(index), HOLISTIC): row["simulated_teacher_band"]
               for index, row in enumerate(rows[:count])}
    marked = world.mark(run, seats, teacher)
    if len(seats) != len(rows) or marked != count:
        raise ValueError(f"{cohort}: expected {len(rows)} seats and {count} drafts")
    finished = world.finish(run)
    if len(finished.label_ids) != count:
        raise ValueError(f"{cohort}: Finish did not write {count} labels")
    promotion = world.promote(run, "finish")
    if not promotion.promoted:
        raise ValueError(f"{cohort}: {promotion.reason}")


def run_rehearsal(n: int) -> None:
    classes = read_samples()
    with tempfile.TemporaryDirectory(prefix="aeh-agreement-rehearsal-") as folder:
        world = ValidityStore(Path(folder))
        try:
            administer(world, "rehearsal-a", classes["A"], 12)
            skipped = world.administer("rehearsal-b", {HOLISTIC: ["B2"]})
            world.draw(skipped, 15)
            world.skip(skipped)
            outcome = world.promote(skipped, "skip")
            if not outcome.promoted:
                raise ValueError(outcome.reason)
            administer(world, "rehearsal-c", classes["C"], n - 12)
            record = package_record(world.store, skipped.package_version_id)
        finally:
            world.close()

    (figure,) = record.criteria
    contributions = [(item.cohort_id, item.blind_count, item.absence_reason, item.unmarked_count)
                     for item in record.administrations]
    if (figure.criterion_id != HOLISTIC or figure.n != n or record.blind_labels != n
            or contributions != [("rehearsal-a", 12, None, 0), ("rehearsal-b", 0, "skipped", 0),
                                 ("rehearsal-c", n - 12, None, 32 - n)]):
        raise ValueError(f"Unexpected stored counts: {figure!r}; {contributions!r}")
    expected = EXPECTED[n]
    if expected is None:
        if not figure.too_few or any(value is not None for value in (
                figure.matched, figure.kappa, figure.qwk)):
            raise ValueError("The package record did not withhold the below-threshold figures")
    else:
        exact, kappa, qwk = expected
        if (figure.too_few or figure.matched != exact or figure.kappa is None or figure.qwk is None
                or not math.isclose(figure.kappa, kappa, abs_tol=1e-9)
                or not math.isclose(figure.qwk, qwk, abs_tol=1e-9)):
            raise ValueError(f"Stored figures did not match the known answers: {figure!r}")

    print("Offline rehearsal: simulated teacher and scripted machine bands, not accuracy evidence.")
    print(f"{HOLISTIC} (holistic): {n} paired; A contributed 12, B skipped, C contributed {n - 12}.")
    if expected is None:
        print(f"Too few ({n} of {record.min_n_for_headline}); coefficients withheld.")
    else:
        print(f"{figure.matched} exact matches; Cohen's kappa {figure.kappa:.4f}; QWK {figure.qwk:.4f}.")
    print("Disagreements in the scripted pairs:")
    for row in classes["A"] + classes["C"][:n - 12]:
        teacher, machine = row["simulated_teacher_band"], row["simulated_machine_band"]
        if teacher != machine:
            direction = ("more" if HOLISTIC_BANDS.index(machine) > HOLISTIC_BANDS.index(teacher)
                         else "less")
            print(f"  {row['answer_id']}: teacher {teacher}, machine {machine} ({direction} credit)")
    print("OK: stored package record matches the rehearsal oracle.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, choices=sorted(EXPECTED), default=32)
    try:
        run_rehearsal(parser.parse_args().pairs)
    except ValueError as error:
        parser.exit(1, f"Rehearsal failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
