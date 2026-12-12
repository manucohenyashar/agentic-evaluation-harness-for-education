"""TC-E2E-25 — the PS9 parking drill (delta §8 row 4P, FR-UI-85; T12 of
`console_visual_test_plan.md` §3.15, issue #1091).

The whole S8 day on the shipped PS9 class: six sheets read in, **three ready and three parked**
(one per reason), then the teacher resolves each parked paper from the page —

* Farah Nasser's nameless paper → **Give it to this student** → it belongs to her and goes
  forward to be graded as hers;
* Dalia Haddad's paper with a doubled tick → a note + **Release to scoring** → the note is in
  the decision trail with who decided and when;
* Elif Demir's paper from another test → **Close as unresolvable** behind its danger confirm →
  closed, and its missing pieces stay missing.

**Result:** the Parked badge reads 3 with the count kept separate, each kept crop opens in a
lightbox, and the badge falls 3 → 0 as the three resolutions land. Every effect is re-read from
the console's own oracles (the parked read and M-INGEST's `quarantine_decision` trail), never
inferred from the toast.

Isolation (§2.2): the real intake (`tests/support/visual_screens.py::served_ps9`), a real
loopback console and store; the browser drives the shipped controls. The PS9 sample world is the
existing `test_quarantine_resolution_b8.py` world: its page transport is the repo's
`verify_sample_materials.ScriptedReader` because no `RecordedFixtureProvider` recording exists
for the PS9 sample PDFs — the closest deterministic transport the plan's §2.4 names for PS9, not
the recorded provider. **Written ahead: no.**

**Disclosed.** The PS9 class has no grading run, so "she is graded as hers" is held to the
console's observable: the submission becomes Farah's (`S9-006`), leaves quarantine and reads as a
ready paper. The note's actor is whatever the console's own action recorded; the read has no
teacher identity, and the built action passes none, so the case asserts a non-empty actor and the
recorded time rather than inventing a name. Only the doubled-mark paper keeps a scan; the other
two cards have none by the existing parked-read contract, and the case asserts no lightbox
control plus the read's stated reason for those.
"""

from __future__ import annotations

import re

import pytest

from tests.support import spa
from tests.support.console_redesign_world import _get_json
from tests.support.visual_screens import PS9_CLASS, card, open_parked, served_ps9

pytestmark = [pytest.mark.browser, pytest.mark.integration]

VIEWPORT = {"width": 1280, "height": 720}

DOUBLED = "S9-004-doubled-mark-and-blank"
WRONG_TEST = "S9-005-wrong-test"
NO_NAME = "S9-006-no-name"
NOTE = "Q1 is C — the second tick was crossed out."


def _submission(store, submission_id: str) -> dict:
    return dict(store.cohort(PS9_CLASS).query(
        "SELECT submission_id, student_ref, ingest_status, quarantined FROM submission "
        "WHERE submission_id = :s", s=submission_id)[0])


def _decision(store, submission_id: str) -> dict:
    rows = [dict(row) for row in store.cohort(PS9_CLASS).query(
        "SELECT resolution, actor, student_ref, note, decided_at FROM quarantine_decision "
        "WHERE submission_id = :s ORDER BY decided_at, decision_id", s=submission_id)]
    assert rows, f"fixture: no decision recorded for {submission_id}"
    return rows[-1]


def _wait_card_gone(page, marker: str) -> None:
    page.wait_for_function(
        """(marker) => Array.from(document.querySelectorAll('li.parked-card'))
               .every((el) => !(el.innerText || '').includes(marker))""", arg=marker)


def _badge_count(page) -> str:
    badge = page.locator('[data-field="sidebar.counts.parked"]')
    return badge.first.inner_text().strip() if badge.count() else "0"


def test_tc_e2e_25_the_ps9_parking_drill(tmp_path, monkeypatch):
    """TC-E2E-25 (see the module docstring)."""
    with served_ps9(tmp_path, monkeypatch) as served:
        origin, port, store, ids = (served["origin"], served["port"], served["store"],
                                    served["ids"])
        problems: list[str] = []

        # The intake's result, from the reads: three ready, three parked.
        papers = _get_json(port, f"/api/v1/papers?cohort_id={PS9_CLASS}")
        parked = _get_json(port, "/api/v1/parked")
        ready = [sheet for sheet in papers["sheets"] if not sheet["parked"]]
        held = [sheet for sheet in papers["sheets"] if sheet["parked"]]
        if (len(ready), len(held)) != (3, 3):
            problems.append(f"the intake READY={len(ready)} PARKED={len(held)}, not 3 and 3")
        if parked["counts"]["total"] != 3:
            problems.append(f"the parked read holds {parked['counts']['total']}, not 3")
        # The known doubled-mark paper's scan is the world's kept crop; losing it must fail,
        # not empty the lightbox loop.
        scanned = [entry for entry in parked["parked"] if entry["crops"]]
        if len(scanned) != 1 or scanned[0]["matched_name"] != "Dalia Haddad":
            problems.append(f"the kept scans are {[(e['matched_name'], bool(e['crops'])) for e in parked['parked']]!r}, "
                            "not Dalia Haddad's one doubled-mark page")

        with spa.spa_page(origin, viewport=VIEWPORT) as (page, _log):
            page.set_default_timeout(15000)
            open_parked(page, origin)
            toggle = page.get_by_role("button", name=re.compile(r"^Operations"))
            if toggle.get_attribute("aria-expanded") != "true":
                toggle.click()
            if _badge_count(page) != "3":
                problems.append(f"the sidebar Parked badge reads {_badge_count(page)}, not 3")
            cards = page.locator("li.parked-card")
            if cards.count() != 3:
                problems.append(f"{cards.count()} parked cards, not 3")

            # Each kept crop opens in a lightbox (the world keeps one mark's scan); a paper
            # with no kept scan has no lightbox control, and the read says why.
            for entry in parked["parked"]:
                marker = entry["matched_name"] or "No student could be matched"
                target = card(page, marker)
                if not entry["crops"]:
                    if target.locator(".parked-crop-open").count() != 0:
                        problems.append(f"{marker}: a lightbox control with no scanned page")
                    if not (entry["crop_note"] or "").strip():
                        problems.append(f"{marker}: no scan and no stated reason")
                    continue
                target.get_by_role("button", name="Open the scanned page larger").click()
                dialog = page.locator("dialog[open]")
                dialog.wait_for()
                if dialog.locator("img.parked-lightbox").count() != 1:
                    problems.append(f"{marker}: the lightbox holds no enlarged page")
                page.keyboard.press("Escape")
                dialog.wait_for(state="detached")

            # Farah Nasser: the nameless paper is hers and goes forward to be graded.
            farah = card(page, "No student could be matched")
            farah.locator("select").select_option(label="Farah Nasser")
            farah.get_by_role("button", name="Give it to this student").click()
            dialog = page.locator("dialog[open]")
            dialog.wait_for()
            dialog.get_by_role("button", name="Give it").click()
            _wait_card_gone(page, "No student could be matched")
            assigned = _submission(store, ids[NO_NAME])
            if (assigned["student_ref"], assigned["quarantined"], assigned["ingest_status"]) \
                    != ("S9-006", 0, "ok"):
                problems.append(f"Farah's paper after Give is {assigned!r}")
            decision = _decision(store, ids[NO_NAME])
            if decision["resolution"] != "assigned" or decision["student_ref"] != "S9-006":
                problems.append(f"Farah's decision is {decision!r}")
            papers = _get_json(port, f"/api/v1/papers?cohort_id={PS9_CLASS}")
            if not any(sheet["full_name"] == "Farah Nasser" and not sheet["parked"]
                       for sheet in papers["sheets"]):
                problems.append("Farah has no ready paper after the assignment")

            # Dalia Haddad: a note plus Release to scoring; the trail keeps the note, the
            # teacher who decided and the time.
            dalia = card(page, "Dalia Haddad")
            dalia.locator("input[id^='note-']").fill(NOTE)
            dalia.get_by_role("button", name="Release to scoring").click()
            dialog = page.locator("dialog[open]")
            dialog.wait_for()
            dialog.get_by_role("button", name="Release").click()
            _wait_card_gone(page, "Dalia Haddad")
            released = _submission(store, ids[DOUBLED])
            if (released["quarantined"], released["ingest_status"]) != (0, "ok"):
                problems.append(f"Dalia's paper after Release is {released!r}")
            decision = _decision(store, ids[DOUBLED])
            if decision["resolution"] != "matched" or decision["note"] != NOTE:
                problems.append(f"Dalia's decision is {decision!r}")
            if not decision["actor"] or not decision["decided_at"]:
                problems.append(f"Dalia's decision names no actor/time: {decision!r}")

            # Elif Demir: Close as unresolvable behind its danger confirm.
            elif_ = card(page, "Elif Demir")
            elif_.get_by_role("button", name="Close as unresolvable").click()
            dialog = page.locator("dialog[open]")
            dialog.wait_for()
            if "dialog-danger" not in (dialog.get_attribute("class") or ""):
                problems.append("Close as unresolvable opened a non-danger confirm")
            dialog.get_by_role("button", name="Close").click()
            _wait_card_gone(page, "Elif Demir")
            closed = _submission(store, ids[WRONG_TEST])
            if (closed["quarantined"], closed["ingest_status"]) != (0, "incomplete"):
                problems.append(f"Elif's paper after Close is {closed!r}")
            decision = _decision(store, ids[WRONG_TEST])
            if decision["resolution"] != "unresolvable":
                problems.append(f"Elif's decision is {decision!r}")

            # The Parked badge falls 3 -> 0, and the read agrees.
            parked = _get_json(port, "/api/v1/parked")
            if parked["counts"]["total"] != 0:
                problems.append(f"the parked read still holds {parked['counts']['total']}")
            page.reload(wait_until="networkidle")
            spa.wait_for_screen(page)
            # The group's open state persists in localStorage, so open it only if it is closed;
            # the badge must be read with the Parked link on screen (a closed group hides it).
            toggle = page.get_by_role("button", name=re.compile(r"^Operations"))
            if toggle.get_attribute("aria-expanded") != "true":
                toggle.click()
            if _badge_count(page) != "0":
                problems.append(f"the sidebar Parked badge reads {_badge_count(page)} after the drill")

    assert not problems, "TC-E2E-25:\n  " + "\n  ".join(problems)
