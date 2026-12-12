"""TC-UI-66 — the selection decision table (FR-UI-72), run on the shipped TypeScript.

Test plan T9: classes A and B; packages pA (class A) and pB (class B); runs rA1 < rA2 for A,
rB1 for B. Choosing a class re-resolves the test and the run to that class's newest
(`chooseClass`); a run of another class is never returned (`resolveSelection`); a class with
no package has no test and no run; an open draft makes the Test segment read "<name> · Draft"
(`hasOpenDraft`, the header's one rule for it); an unknown class id leaves the previous
selection unchanged. Property: every function is pure — same input, deep-equal output, input
not mutated.

Oracle: the hand-built table below. Regression for VI-023 / VI-156 (the header kept the eng7
run and package after switching to ps9-class).
"""

from __future__ import annotations

from typing import Any

from tests.support import ts_module

MODULE = "wizard/derivation.ts"


def _class(cid: str) -> dict[str, Any]:
    return {"cohort_id": cid, "label": cid, "students": 3, "state": "ready", "runs": 0}


def _package(pid: str, *, draft: int | None = None, state: str = "published") -> dict[str, Any]:
    return {"package_id": pid, "state": state, "published_version": f"{pid} version 1",
            "published_version_id": f"{pid}-v1", "version_count": 1,
            "draft_missing_pieces": draft, "wizard": []}


def _run(rid: str, cid: str, pid: str, started: str) -> dict[str, Any]:
    return {"run_id": rid, "cohort_id": cid, "package_id": pid, "package_version_id": f"{pid}-v1",
            "state": "complete", "stage": "done", "started_at": started, "completed_at": None}


def _context(*, packages: list[dict[str, Any]] | None = None,
             classes: tuple[str, ...] = ("A", "B")) -> dict[str, Any]:
    return {
        "classes": [_class(c) for c in classes],
        "cohorts": [],
        "packages": packages if packages is not None else [_package("pA"), _package("pB")],
        "runs": [
            _run("rA1", "A", "pA", "2026-12-01T09:00:00Z"),
            _run("rA2", "A", "pA", "2026-12-02T09:00:00Z"),
            _run("rB1", "B", "pB", "2026-12-01T10:00:00Z"),
        ],
    }


def _sel(cls: str | None, pkg: str | None, run: str | None) -> dict[str, Any]:
    return {"classId": cls, "packageId": pkg, "runId": run}


def test_tc_ui_66_the_selection_decision_table_on_the_shipped_functions():
    ctx = _context()
    on_b = _sel("B", "pB", "rB1")
    with_c = _context(classes=("A", "B", "C"))  # C: a class with no run, hence no package
    drafting = _package("pA", draft=2, state="drafting")
    calls = [
        ("chooseClass", [ctx, _sel("A", "pA", "rA2"), "B"]),            # 0: class B
        ("chooseClass", [ctx, on_b, "A"]),                             # 1: class A, newest run
        ("resolveSelection", [ctx, {"class": "A", "run": "rB1"}]),     # 2: A while rB1 selected
        ("chooseClass", [with_c, on_b, "C"]),                          # 3: no package
        ("hasOpenDraft", [drafting]),                                  # 4: open draft
        ("hasOpenDraft", [_package("pA")]),                            # 5: no draft
        ("chooseClass", [ctx, on_b, "Z"]),                             # 6: unknown class
        ("chooseClass", [ctx, on_b, "A"]),                             # 7: purity — repeat of 1
    ]
    out = ts_module.call(MODULE, calls)
    values = [o["value"] for o in out]

    assert values[0] == _sel("B", "pB", "rB1"), "choosing class B must select pB and rB1"
    assert values[1] == _sel("A", "pA", "rA2"), "choosing class A must select its newest run rA2"
    assert values[2]["runId"] != "rB1", "a run of another class must never be returned"
    assert values[2] == _sel("A", "pA", "rA2")
    assert values[3] == _sel("C", None, None), "a class with no package has no test and no run"
    assert values[4] is True, "an open draft must make the Test segment read '<name> · Draft'"
    assert values[5] is False, "a published package with no draft is not a draft"
    assert values[6] == on_b, "an unknown class id must leave the previous selection unchanged"
    assert values[7] == values[1], "the same input must give deep-equal output (purity)"
    mutated = [calls[i][0] for i, o in enumerate(out) if o["mutated"]]
    assert not mutated, f"these calls mutated their input: {mutated}"


def test_tc_ui_66_negative_the_table_fails_on_a_selection_that_keeps_the_old_run():
    """The decision table can fail: feeding a context where class A owns no runs, choosing A
    must not carry rB1 over — the property the VI-023 bug violated."""
    ctx = _context()
    ctx["runs"] = [r for r in ctx["runs"] if r["cohort_id"] == "B"]
    out = ts_module.call(MODULE, [("chooseClass", [ctx, _sel("B", "pB", "rB1"), "A"])])
    assert out[0]["value"]["runId"] is None
    assert out[0]["value"] != _sel("A", "pB", "rB1")
