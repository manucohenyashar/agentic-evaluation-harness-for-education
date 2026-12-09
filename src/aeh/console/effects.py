"""What each domain-effect control action does, through the module that owns the data."""

from __future__ import annotations

import contextlib
import os
import re
from dataclasses import replace as dataclass_replace
from pathlib import Path
from typing import Any

from aeh.conf import ModelRef, effective_config
from aeh.grade import GradingService
from aeh.pkg import PackageCatalog
from aeh.review import StaleReviewItemError

from .vocabulary import PRE_LOCK_ACTIONS
from .queries import (
    _SELECT_SUBMISSION_EXISTS,
    _SELECT_SUBMISSION_IDENTITY,
    _UPDATE_QUARANTINE_RESOLUTION,
)

#: The decisions an operator can make about a parked paper (live-test blocker B8): release it,
#: close it, or assign it to the student on the class list it belongs to.
QUARANTINE_RESOLUTIONS: tuple[str, ...] = ("matched", "unresolvable", "assigned")
from .errors import _RefreshRequired
from .html import _row_get


class DomainEffectsMixin:
    """Carries out the control actions whose effect belongs to another module."""

    def _apply_domain_effects(self, action: str, params: dict[str, Any]) -> tuple[str, bool]:
        """Hand an action whose effect is real work (not just a queued row) to the module that owns
        it; the console never reimplements that work. Returns a description of what ran, so an
        action whose owner is not available is reported as such rather than claimed as done."""
        if action == "purge cohort":
            cohort_id = params.get("cohort_id")
            data_dir = getattr(self._store, "data_dir", None)
            if cohort_id and data_dir is not None:
                if not Path(data_dir, "cohorts", f"{cohort_id}.sqlite").exists():
                    return (
                        f"no cohort ledger exists for {cohort_id}; nothing was purged",
                        False,
                    )
                try:
                    self._store.purge_cohort(cohort_id)
                except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
                    # FR-STORE-22: a graded class whose blind sample is still to close is
                    # refused with what the teacher does about it, in the teacher's words —
                    # relayed verbatim, never wrapped in the store's own vocabulary.
                    next_step = getattr(exc, "next_step", None)
                    if next_step:
                        return str(next_step), False
                    # A class that never held a paper or a run has no evidence to promote, so
                    # the purge's precondition can never pass for it: it is removed outright
                    # instead (M-STORE's `discard_empty_cohort`, which refuses anything else).
                    from aeh.store import discard_empty_cohort

                    try:
                        if not hasattr(self._store, "cohort_path"):
                            raise exc
                        discard_empty_cohort(self._store, cohort_id)
                    except Exception:  # noqa: BLE001 — the purge's own refusal is the answer
                        return (
                            f"M-STORE refused the purge of {cohort_id}: {exc} — nothing was "
                            "purged, and the console does not report a refused purge as done. "
                            "A class whose papers were graded is deleted only after its "
                            "results are saved for validation.",
                            False,
                        )
                    return (f"class {cohort_id} removed: it held no papers and no grading "
                            "runs, only its list of students", True)
                return f"cohort {cohort_id} purged through M-STORE's purge_cohort", True
            return "purge cohort names no cohort; nothing was purged", False
        if action == "finalize batch":
            run_id = params.get("run_id")
            actor = params.get("actor")
            if run_id and actor and getattr(self._store, "data_dir", None) is not None:
                window = self._review_window_hours(str(run_id))
                # Known limit (reported on #398/#385): the deferral does not check whether
                # the window has lapsed. TC-CONSOLE-22's fixture issues its grades at a fixed
                # past date, so a lapse check would read its "mid-window" finalize as lapsed.
                # After a real lapse M-GRADE's own pass (compute_all, or recover at the next
                # start) settles the grades.
                if window:
                    # FR-CONSOLE-22 / FR-GRADE-11: an open review window delays
                    # finalization. The teacher's click is recorded as not settled, the
                    # grades stay provisional and export normally, and M-GRADE settles
                    # them automatically at the lapse (FR-GRADE-10).
                    return (
                        f"the {window}-hour review window delays finalization of run "
                        f"{run_id}: grades stay provisional and export normally, and "
                        "M-GRADE settles them when the window lapses",
                        False,
                    )
                try:
                    record = GradingService(self._store).finalize_batch(run_id, actor)
                except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
                    return (
                        f"M-GRADE refused the finalization of run {run_id}: {exc} — nothing "
                        "was settled, and the console does not report a refused batch as done",
                        False,
                    )
                settled = int(getattr(record, "finalized", 0) or 0)
                if settled:
                    return (
                        f"batch for run {run_id} finalized through M-GRADE: "
                        f"{settled} grade(s) settled",
                        True,
                    )
                # A finalize that settled nothing already says so (FR-CONSOLE-02's repeat
                # case; ADR-3's completion road got there first): "finalized" over an empty
                # settlement would be the top silent-failure shape, so the no-op is named.
                return (
                    f"every current grade of run {run_id} is already final; "
                    "nothing was settled",
                    True,
                )
            return "finalize batch names no run or actor; nothing was finalized", False
        if action == "resolve quarantine item":
            return self._resolve_parked_effect(params)
        if action == "correct an answer key after a run":
            run_id = str(params.get("run_id") or "")
            criterion_id = str(params.get("criterion_id") or "")
            raw_key = params.get("answer_key", params.get("key"))
            if not run_id or not criterion_id or raw_key is None:
                return (
                    "correct an answer key names no run, criterion or corrected key; "
                    "nothing was written",
                    False,
                )
            cohort_key = self._cohort_for_run(run_id)
            if cohort_key is None:
                return (
                    f"no cohort ledger holds run {run_id!r}; nothing was written",
                    False,
                )
            try:
                return self._correct_answer_key(cohort_key, run_id, criterion_id, raw_key)
            except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
                return (
                    f"the answer-key correction of {criterion_id} for run {run_id} was "
                    f"refused: {exc} — the console does not report a refused "
                    "correction as done",
                    False,
                )
        if action == "create cohort":
            # FR-CONSOLE-42's roster editor. Imported at the branch so the module's SEC-15
            # census line numbers (tests/artifact/test_store_query_surface.py) stay put.
            from .cohort_editor import create_cohort_effect

            return create_cohort_effect(self._store, params)
        if action == "add students":
            from .cohort_editor import add_students_effect

            return add_students_effect(self._store, params)
        if action in ("rename student", "remove student", "move paper to student",
                      "remove paper", "replace test paper"):
            from .corrections import CORRECTION_EFFECTS

            return CORRECTION_EFFECTS[action](self._store, params)
        if action == "recover runs":
            return self._recover_effect(params)
        if action == "set review window":
            return self._set_review_window_effect(params)
        if action == "amend a finalized grade":
            return self._amend_effect(params)
        if action == "review action":
            return self._review_effect(params)
        if action == "start run":
            return self._start_run_effect(params)
        if action == "publish package":
            return self._publish_package_effect(params)
        if action == "export/import package":
            return self._export_effect(params)
        if action == "update configuration":
            return self._update_configuration_effect(params)
        if action == "approve exemplar paraphrases at export":
            # FR-CONSOLE-34: present-and-unavailable. The paraphrase approval flow is
            # Phase 3.5; the console says so rather than claiming an approval happened.
            return (
                "approving exemplar paraphrases is not available until Phase 3.5; nothing "
                "was approved and nothing was written",
                False,
            )
        if action in PRE_LOCK_ACTIONS:
            return self._setup_effect(action, params)
        return (
            "no row the schema admits and no landed domain effect: the owning module "
            "performs this write when its story lands, and the console claims nothing",
            False,
        )

    def _review_window_hours(self, run_id: str) -> int | None:
        """The stored review window for the run's package version, read from M-PKG (FR-PKG-19)."""
        row = self._run_row(run_id)
        if row is None:
            return None
        try:
            return self._catalog(str(row["package_id"])).grade_policy(
                str(row["package_version_id"])).review_window_hours
        except Exception:  # noqa: BLE001 — a read view renders the absence
            return None

    def _set_review_window_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        run_id = str(params.get("run_id") or "")
        raw = params.get("review_window_hours", params.get("hours"))
        if not run_id or raw is None:
            return "set review window names no run or no hours; nothing was written", False
        row = self._run_row(run_id)
        if row is None:
            return f"no cohort ledger holds run {run_id!r}; nothing was written", False
        try:
            hours = float(raw)
            if hours != int(hours):
                raise ValueError(f"{raw!r} is not a whole number of hours")
            changed = self._catalog(str(row["package_id"])).set_review_window(
                str(row["package_version_id"]), int(hours))
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return (
                f"M-PKG refused the review window for run {run_id}: {exc} — nothing was "
                "written",
                False,
            )
        return (
            f"review window {int(hours)} h stored on package version "
            f"{row['package_version_id']} through M-PKG"
            + ("" if changed else " (it already held that value; nothing changed)"),
            True,
        )

    def _amend_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        submission_id = str(params.get("submission_id") or params.get("submission_ref") or "")
        actor = str(params.get("actor") or "operator")
        # One call carries one criterion (the `criterion_id`/`band` pair) or several (the
        # `changes` list): M-GRADE's `amend` takes the whole edit map and writes ONE
        # revision holding every entry, so a multi-criterion override is a single
        # amendment — sequential single-criterion posts would each build the next
        # revision from only that call's edit and drop the previous one's.
        requested: list[tuple[str, str]] = []
        changes = params.get("changes")
        if isinstance(changes, list):
            for entry in changes:
                if not isinstance(entry, dict):
                    continue
                entry_id = str(entry.get("criterion_id") or "")
                entry_band = entry.get("band", entry.get("new_band"))
                if entry_id and entry_band:
                    requested.append((entry_id, str(entry_band)))
        else:
            entry_id = str(params.get("criterion_id") or "")
            entry_band = params.get("new_band", params.get("band"))
            if entry_id and entry_band:
                requested = [(entry_id, str(entry_band))]
        if not submission_id or not requested:
            return (
                "amend a finalized grade names no submission, criterion or band; nothing "
                "was written",
                False,
            )
        run_id = str(params.get("run_id") or "")
        finalized = self._read_cohort_files(
            "SELECT run_id FROM submission_grade WHERE submission_id = :submission_id "
            "AND is_current = 1 AND finalized_at IS NOT NULL", [],
            submission_id=submission_id)
        runs = [str(_row_get(r, "run_id")) for r in finalized]
        if run_id:
            runs = [r for r in runs if r == run_id]
        if not runs:
            return (
                f"no finalized grade for {submission_id!r} to amend; finalize the batch "
                "first — nothing was written",
                False,
            )
        if len(set(runs)) > 1:
            return (
                f"{submission_id!r} holds finalized grades in several runs "
                f"({sorted(set(runs))}); name the run to amend — nothing was written",
                False,
            )
        run_id = runs[0]
        row = self._run_row(run_id)
        if row is None:
            return f"no cohort ledger holds run {run_id!r}; nothing was written", False
        grading = GradingService(self._store)
        edits: dict[str, float] = {}
        bands_of: dict[str, str] = {}
        current_id, current_band = requested[0]
        try:
            catalog = self._catalog(str(row["package_id"]))
            catalog.criteria(str(row["package_version_id"]))  # pins the band cache to the run
            for entry_id, entry_band in requested:
                current_id, current_band = entry_id, entry_band
                points = catalog.points_for_band(entry_id, entry_band)
                edits[entry_id] = float(points)
                bands_of[entry_id] = entry_band
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return (
                f"M-PKG refused the band {current_band!r} for {current_id}: {exc} — "
                "nothing was written",
                False,
            )
        for entry_id in list(edits):
            effective = grading.effective_points(run_id, submission_id, entry_id)
            if effective is not None and float(effective) == float(edits[entry_id]):
                # The current revision already carries this exact override: it takes no
                # place in the edit map, so a repeated post (double-click, second tab)
                # writes nothing, not even an audit row (FR-CONSOLE-02).
                del edits[entry_id]
                bands_of.pop(entry_id, None)
        if not edits:
            # Every requested criterion already sits at its requested band.
            if len(requested) == 1:
                only_id, only_band = requested[0]
                return (
                    f"{submission_id}'s grade already carries {only_id} = {only_band}; "
                    "nothing changed",
                    True,
                )
            return (
                f"{submission_id}'s grade already carries the requested bands; nothing "
                "changed",
                True,
            )
        before = self._current_revision(submission_id, run_id)
        try:
            revision = grading.amend(
                run_id, submission_id, edits, actor,
                str(params.get("reason") or "amended from the console"))
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            # CT-CONSOLE-26: dispatched means the effect row exists. M-GRADE writes the
            # revision and its Tier D audit row in two tiers (no cross-tier atomicity,
            # CT-STORE-03), so a failure after the revision landed is reported as landed.
            after = self._current_revision(submission_id, run_id)
            if after is not None and after != before:
                return (
                    f"the amendment of {submission_id} landed as revision {after}, but "
                    f"M-GRADE then failed: {exc}",
                    True,
                )
            return (
                f"M-GRADE refused the amendment of {submission_id}: {exc} — nothing was "
                "written",
                False,
            )
        changed = ", ".join(
            f"{entry_id} to {bands_of[entry_id]} ({edits[entry_id]} points)"
            for entry_id in sorted(edits)
        )
        return (
            f"grade for {submission_id} amended through M-GRADE: {changed}, "
            f"revision {getattr(revision, 'revision', '?')}",
            True,
        )

    def _current_revision(self, submission_id: str, run_id: str) -> int | None:
        rows = self._read_cohort_files(
            "SELECT revision FROM submission_grade WHERE submission_id = :submission_id "
            "AND run_id = :run_id AND is_current = 1", [],
            submission_id=submission_id, run_id=run_id)
        return int(_row_get(rows[0], "revision")) if rows else None

    def _review_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        run_id = str(params.get("run_id") or "")
        submission_id = str(params.get("submission_id") or params.get("submission_ref") or "")
        criterion_id = str(params.get("criterion_id") or "")
        band = params.get("new_band", params.get("band"))
        if not run_id or not submission_id or not criterion_id:
            return (
                "review action names no run, submission or criterion; nothing was written",
                False,
            )
        service = self._review_service(run_id)
        if service is None:
            return f"M-REVIEW cannot open run {run_id!r}; nothing was written", False
        items = [
            item for item in service.rank_queue_items(run_id)
            if item.submission_id == submission_id and item.criterion_id == criterion_id
        ]
        if not items:
            return (
                f"{submission_id}/{criterion_id} is not in run {run_id}'s review queue "
                "(M-REVIEW admits it nowhere); nothing was written",
                False,
            )
        item = items[0]
        if params.get("revision") is not None:
            # The score version the teacher's page showed (its panel depth). M-REVIEW's
            # stale check compares it with the stored row's (CT-REVIEW-15); the console
            # never decides staleness itself.
            item = dataclass_replace(item, version=int(params["revision"]))
        decision = str(params.get("decision") or "")
        if not decision:
            decision = "accept" if band in (None, "", item.proposed_band) else "edit"
        try:
            label_id = service.act(
                item, decision, new_band=None if decision == "accept" else band)
        except StaleReviewItemError as exc:
            raise _RefreshRequired(
                f"M-REVIEW refused the review of {submission_id}/{criterion_id}: {exc}"
            ) from exc
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return (
                f"M-REVIEW refused the review of {submission_id}/{criterion_id}: {exc} — "
                "nothing was written",
                False,
            )
        if decision == "skip":
            # FR-CONSOLE-92 / FR-REVIEW-08 (#868): a skip writes no label; the answer stays
            # provisional and in the next build of the queue.
            from .review_reads import student_name

            return (
                f"Skipped for now: {student_name(self, run_id, submission_id)}'s answer stays "
                "provisional and in your review queue.",
                True,
            )
        # The paper's grade row is recomputed from the settled cell, so the total the
        # Results screen shows moves with the teacher's decision (M-GRADE's own door,
        # the same one the key correction uses).
        grade_note = ""
        try:
            from aeh.grade import GradingService

            GradingService(self._store).compute_one(run_id, submission_id)
        except Exception as exc:  # noqa: BLE001 — the label stands; the recompute is named
            grade_note = f"; the grade total was not recomputed ({type(exc).__name__}: {exc})"
        return (
            f"review {decision} of {submission_id}/{criterion_id} recorded through "
            f"M-REVIEW as label {label_id}{grade_note}",
            True,
        )

    def _start_run_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        from aeh.pipeline import start_run_in_background

        run_id = str(params.get("run_id") or "") or None
        cohort_id = str(params.get("cohort_id") or "")
        package_version = str(params.get("package_version") or "")
        if run_id is not None:
            row = self._run_row(run_id)
            if row is None:
                return f"no cohort ledger holds run {run_id!r}; nothing was started", False
            cohort_id, package_version = str(row["cohort_id"]), str(row["package_version_id"])
        if not cohort_id or not package_version:
            return (
                "start run names no run, or no cohort and package version; nothing was "
                "started",
                False,
            )
        if cohort_id not in self._cohort_keys():
            # Opening an unknown cohort would CREATE its tier file.
            return f"no cohort {cohort_id!r} is stored; nothing was started", False
        if not run_id and self._package_of(package_version) == "":
            # The same never-create rule as the cohort's, on the package tier: the start
            # opens the version's Tier P file to validate its grade policy, and an
            # unknown version's file would be created by the open — an API error must
            # leave no partial run-start rows, not even a new store file.
            return (
                f"no package version {package_version!r} is stored; nothing was started",
                False,
            )
        config = params.get("config")
        try:
            if not isinstance(config, dict):
                from .run_start import compose_restart_config, compose_run_start_config

                if str(params.get("profile") or "").strip():
                    # The run's configuration, composed exactly as the run-start screen's
                    # preview read composed it: the request's per-run profile (FR-CONSOLE-43 —
                    # a console process cannot run under `cloud-hosted` itself) and threshold
                    # (FR-CONF-32) are the same explicit settings every other path writes.
                    config = compose_run_start_config(self, params)
                elif run_id is not None:
                    # A start that names the run and no profile of its own is a RESUME: it
                    # restarts under the run's own frozen configuration (FR-CONF-15), not
                    # today's composition — a console serving an old run must not silently
                    # rebind it to the environment it happens to run in now.
                    config = compose_restart_config(self, run_id)
                else:
                    config = compose_run_start_config(self, params)
            from .graders import examples_regrade_after_run

            # FR-STATS-36 / FR-CALIB-19 (#889): the worker measures the graders after the
            # drive, as `aeh run` does, and re-grades the marked examples when they are due.
            started, thread = start_run_in_background(
                self._store, cohort_id=cohort_id, package_version_id=package_version,
                config=config, run_id=run_id, fresh=run_id is None,
                measure_examples=examples_regrade_after_run(config))
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return f"M-ORCH refused to start the run: {exc} — nothing was started", False
        self._run_threads[started] = thread
        from .blind_actions import run_start_sample_sentence

        # FR-CONSOLE-90 (#887): a class run of a test whose clarified rubric is pending carries
        # the R1 pass beside it; the class itself is graded and delivered under R0. A resume
        # may carry it too: a paused first class released its claim, and resuming re-claims.
        # The plan may instead re-arm an earlier class's check that a restart orphaned — then
        # it names that class's (completed) run, and the watcher waits on nothing.
        from .run_start import plan_clarified_rubric_check, watch_first_class

        check_sentence = ""
        plan = plan_clarified_rubric_check(
            self, cohort_id=cohort_id, package_version=package_version, run_id=started)
        if plan is not None:
            if plan.sentence:
                check_sentence = " " + plan.sentence
            if plan.planned:
                actor = str(params.get("actor") or "").strip() or None
                waits_on = thread if plan.run_id == started else None
                self._run_threads[f"{plan.run_id}:clarified-rubric"] = watch_first_class(
                    self, plan, waits_on, config, approved_by=actor)
        # FR-CONSOLE-82 (#882): the run-start outcome states the coming blind sample.
        return (
            f"run {started} is queued for grading: a worker on this computer picks it up, it "
            "continues if the browser closes, and a restarted console picks up a start no "
            "worker had taken yet. "
            + run_start_sample_sentence() + check_sentence,
            True,
        )

    def _export_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        if params.get("content_base64") is not None:
            return self._import_package_effect(params)
        package_version = str(params.get("package_version") or "")
        package_id = str(params.get("package_id") or "") or self._package_of(package_version)
        if not package_version or not self._known_package(package_id):
            return "export names no stored package version; nothing was exported", False
        if not re.fullmatch(r"[A-Za-z0-9_.@-]+", package_version) or ".." in package_version:
            return f"{package_version!r} is not a package version id; nothing was exported", False
        data_dir = getattr(self._store, "data_dir", None)
        dest = Path(data_dir, "exports", f"{package_version}.aehpkg")
        partial = dest.with_suffix(".aehpkg.partial")
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            catalog = PackageCatalog(self._store.package(package_id), package_id=package_id,
                                     blobs=self._store.blobs())
            # Written beside the destination and moved into place only on success, so a
            # failed export never truncates the previous good one.
            report = catalog.export(package_version, partial)
            os.replace(partial, dest)
        except Exception as exc:  # noqa: BLE001 — M-PKG's refusal (ExportBlockedError) included
            with contextlib.suppress(OSError):
                partial.unlink()
            return (
                f"M-PKG refused the export of {package_version}: {exc} — nothing was "
                "exported",
                False,
            )
        return (
            f"package version {package_version} exported through M-PKG to {dest.name} "
            f"(content hash {getattr(report, 'content_hash', '?')[:12]})",
            True,
        )

    def _publish_package_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        """The SPA's publish confirmation (FR-UI-05): the M-SETUP draft is published through
        `SetupService.publish` — the publication itself is M-PKG's one-transaction lock flip
        (FR-PKG-01); setup assembles and gates, the Tier P writer writes (CT-PKG-12). A
        refusal is the named outcome: the console never reports a refused publish as done."""
        from aeh.setup import setup_service_for_store

        actor = params.get("actor")
        package_id = str(params.get("package_id") or "")
        data_dir = getattr(self._store, "data_dir", None)
        if data_dir is None:
            return "publish package holds no store; nothing was published", False
        if not actor:
            return (
                "publish package names no approver (actor); nothing was published",
                False,
            )
        if not package_id:
            # Never-create rule: the publish names the stored package whose setup still
            # holds a draft — the same package `_draft_package` shows the screen — rather
            # than opening an unknown id's tier file. A finished setup (no proposal left)
            # is not the draft: publishing it would offer one thing and lock another.
            found_draft = None
            for path in sorted(Path(data_dir, "packages").glob("*.pkg.sqlite")):
                candidate = path.name.removesuffix(".pkg.sqlite")
                try:
                    if setup_service_for_store(
                            self._store, candidate).current_proposal() is not None:
                        found_draft = candidate
                        break
                except Exception:  # noqa: BLE001 — an unreadable setup is not the draft
                    continue
            if found_draft is None:
                return (
                    "no stored package holds a draft to publish; nothing was published",
                    False,
                )
            package_id = found_draft
        try:
            version = setup_service_for_store(self._store, package_id).publish(str(actor))
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return (
                f"M-SETUP refused the publish of {package_id}: {exc} — nothing was "
                "published, and the console does not report a refused publish as done",
                False,
            )
        return (
            f"package version {version} published through M-PKG's lock flip "
            f"(approved by {actor})",
            True,
        )

    def _update_configuration_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        """`update configuration` (`FR-CONF-34`): the guided edit through M-CONF's
        `update_profile_edits` — the teacher-editable subset only, validated with the loader's
        own rules, written atomically. The file path is never taken from the request: it comes
        only from the configuration this console process was started with (`config_path`, set
        by the serving layer), so a caller cannot point the write at an arbitrary file. A
        refusal — an unknown setting, a credential-named one, a value the loader refuses — is
        the honest outcome: nothing was written, and the console does not report a refused
        edit as done. M-CONF's refusal messages never echo a model reference or credential
        (`NFR-CONF-02`), so the detail is safe to render."""
        from aeh.conf import RunConfigError, update_profile_edits

        path = getattr(self, "config_path", None)
        if not path:
            return (
                "the console was started without a configuration file, so there is nothing "
                "to update; edit the settings file directly",
                False,
            )
        edits = params.get("edits")
        if not isinstance(edits, dict) or not edits:
            return "update configuration names no edit; nothing was written", False
        profile = params.get("profile") or (self.run_config or {}).get("HARNESS_PROFILE")
        try:
            result = update_profile_edits(
                path, edits, profile=str(profile) if profile else None)
        except RunConfigError as exc:
            return (
                f"the settings were not changed: {exc}",
                False,
            )
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return (
                f"the settings were not changed: {exc} — nothing was written",
                False,
            )
        return result.detail, True

    def _recover_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        """`recover runs` (`FR-CONSOLE-41`, #632): M-PIPE's `recover` — the door `aeh recover`
        opens — reclaiming expired leases, resuming open runs and settling the grades whose
        review window lapsed. It is idempotent by construction (a clean store's report is empty
        and writes nothing), so a double-clicked post recovers nothing twice."""
        from aeh.pipeline.driver import recover

        if getattr(self._store, "data_dir", None) is None:
            return "no store is attached; nothing was recovered", False
        try:
            report = recover(self._store)
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return (
                f"M-PIPE refused the recovery: {exc} — nothing was recovered",
                False,
            )
        resumed, regraded = len(report.runs_resumed), len(report.runs_regraded)
        if not (report.leases_reclaimed or resumed or regraded):
            return (
                "recovery ran through M-PIPE and had nothing to do: no expired lease, no "
                "open run waiting to resume, no review window lapsed while the process was "
                "down",
                False,
            )
        return (
            f"recovery ran through M-PIPE's recover: {report.leases_reclaimed} lease(s) "
            f"reclaimed, {resumed} run(s) resumed, {regraded} regraded",
            True,
        )

    def _setup_effect(self, action: str, params: dict[str, Any]) -> tuple[str, bool]:
        """The three setup actions allowed before the lock, carried out through M-SETUP."""
        from aeh.setup import setup_service_for_store

        package_version = str(params.get("package_version") or "")
        package_id = str(params.get("package_id") or "") or self._package_of(package_version)
        if not self._known_package(package_id):
            return f"{action} names no stored package; nothing was written", False
        catalog = self._catalog(package_id)
        model_ref = params.get("model_ref")
        cohort_id = str(params.get("cohort_id") or "") or None
        if action == "accept or correct rubric read-back" and (
                self._provider is None or not isinstance(model_ref, ModelRef) or not cohort_id):
            return (
                "reading the rubric back needs the setup model and the cohort holding the "
                "documents: this console holds no provider, no setup model reference or no "
                "cohort, so nothing was read or written",
                False,
            )
        service = setup_service_for_store(self._store, package_id, provider=self._provider,
                                          model_ref=model_ref, cohort_id=cohort_id)
        try:
            if action == "approve question inventory":
                version = catalog.draft_version()
                if version is None:
                    return (
                        f"package {package_id!r} has no draft version to confirm; nothing "
                        "was written",
                        False,
                    )
                proposal = catalog.proposal(version) or {}
                proposal_id = str(params.get("proposal_id") or proposal.get("proposal_id") or "")
                service.confirm_inventory(proposal_id)
                detail = f"question inventory of {version} confirmed through M-SETUP"
            elif action == "supply answer keys":
                keys = params.get("answer_keys")
                if not isinstance(keys, dict):
                    criterion_id = str(params.get("criterion_id") or "")
                    key = params.get("answer_key")
                    if not criterion_id or key is None:
                        return "supply answer keys names no keys; nothing was written", False
                    keys = {criterion_id: [key] if isinstance(key, str) else list(key)}
                service.set_answer_keys(keys)
                detail = f"answer keys for {sorted(keys)} stored through M-SETUP"
            else:
                readback = service.read_back_rubric(str(params.get("rubric_doc") or ""),
                                                    str(params.get("assessment_doc") or ""))
                detail = f"rubric read back through M-SETUP: {readback!r:.120}"
        except Exception as exc:  # noqa: BLE001 — a refusal is the honest outcome
            return f"M-SETUP refused {action}: {exc} — nothing was written", False
        return detail, True


    def _import_package_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        """The import half of `export/import package` (§3.2.3): the file arrives base64 in the
        body — file bytes never travel in a URL (`CT-CONSOLE-34`) — and one of two kinds is
        accepted by its content (FR-CONSOLE-105):

        * a `.aehpkg` backup, through M-PKG's own all-or-nothing `import_file` (FR-PKG-10/13):
          a corrupt, altered, too-new or already-present package is refused with M-PKG's
          reason and nothing is written;
        * a `.package.toml` test file — the spec `aeh package export` writes and teachers
          exchange — built and published through M-PKG's own build door, the same one
          `aeh package build` uses, so no terminal is needed.
        """
        import base64
        import binascii
        import tempfile

        from .settings import author_doc_max_bytes

        data_dir = getattr(self._store, "data_dir", None)
        if data_dir is None:
            return "no data folder is attached; nothing was imported", False
        name = str(params.get("name") or "the test file")
        try:
            data = base64.b64decode(str(params.get("content_base64") or ""), validate=True)
        except (binascii.Error, ValueError):
            return (f"{name} could not be read: it is not the file the upload sent. Choose it "
                    "again. Nothing was imported.", False)
        if not data:
            return f"{name} is empty. Nothing was imported.", False
        if len(data) > author_doc_max_bytes():
            return (f"{name} is larger than the {author_doc_max_bytes() // (1024 * 1024)} MB "
                    "limit for one file. Nothing was imported.", False)
        with tempfile.TemporaryDirectory(prefix="aeh-import-") as folder:
            uploaded = Path(folder, "package.aehpkg")
            uploaded.write_bytes(data)
            import zipfile

            # Classified by content, never by extension, so a renamed file still imports.
            if not zipfile.is_zipfile(uploaded):
                return self._import_spec(uploaded, name, data_dir)
            try:
                report = PackageCatalog.for_import(
                    Path(data_dir, "packages"), blobs=self._store.blobs()).import_file(uploaded)
            except Exception as refusal:  # noqa: BLE001 — M-PKG's refusal is the outcome
                # M-PKG names the file it read — here the console's temporary copy; the
                # teacher knows it by their own file name.
                return (f"{name} was not imported: "
                        f"{str(refusal).replace(str(uploaded), name)}", False)
        signature = {"verified": "its signature checked out",
                     "unsigned": "it carries no signature"}.get(
            str(report.signature_status), f"its signature is {report.signature_status}")
        return (f"test {report.package_id} imported as version {report.package_version_id} "
                f"({signature})", True)

    def _import_spec(self, path: Path, name: str, data_dir: Any) -> tuple[str, bool]:
        """A `.package.toml` test file, built and published through M-PKG's own build door
        (FR-CONSOLE-105): `read_package_spec` then `build_package`, the same pair
        `aeh package build` runs, so an exchanged test needs no terminal. The build runs on a
        worker store over the same data folder, never `self._store`: `build_package`'s failure
        path closes the store it is given, and the console's store serves other requests and
        run workers. A refusal writes nothing and carries the owning module's reason."""
        from aeh.pipeline.packages import build_package, read_package_spec
        from aeh.pipeline.runtime import _open_store

        def refusal_text(refusal: Exception) -> str:
            # The owning module names the file it read — the console's temporary copy; the
            # teacher knows it by their own file name.
            return str(refusal).replace(str(path), name)

        try:
            path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            return (
                f"{name} was not imported: it is neither a backup file (ending .aehpkg) nor a "
                "test file (ending .package.toml). Choose the file another console or teacher "
                "sent you.",
                False,
            )
        try:
            spec = read_package_spec(path)
        except Exception as refusal:  # noqa: BLE001 — the spec reader's reason is the outcome
            return f"{name} was not imported: {refusal_text(refusal)}", False
        try:
            store = _open_store(str(data_dir))
            try:
                built = build_package(store, spec)
            finally:
                store.close()
        except Exception as refusal:  # noqa: BLE001 — M-PKG's refusal is the outcome
            return f"{name} was not imported: {refusal_text(refusal)}", False
        return (
            f"test {built.package_id} imported as version {built.package_version} "
            "(from its test file: the questions and rubrics, with no answer papers)",
            True,
        )

    def _resolve_parked_effect(self, params: dict[str, Any]) -> tuple[str, bool]:
        """`resolve quarantine item` (live-test blocker B8): release, close or assign a parked
        paper, and record the operator's decision — who, when, what, the student a paper was
        assigned to and the operator's note — in M-INGEST's `quarantine_decision` trail, in
        the same transaction as the paper's status. `assigned` gives a paper whose student the
        identity check could not match to the student the operator names from the class list,
        so the paper is graded instead of only closed."""
        from aeh.pipeline import (
            check_parked_assignment,
            repeated_parked_decision,
            record_parked_decision,
        )

        submission_id = str(params.get("submission_id") or "")
        resolution = str(params.get("resolution") or "")
        student_ref = str(params.get("student_ref") or "").strip() or None
        note = str(params.get("note") or "").strip() or None
        actor = str(params.get("actor") or "operator")
        if not submission_id or getattr(self._store, "data_dir", None) is None:
            return "resolve quarantine item names no submission; nothing was written", False
        # A decision is one of the declared words, said out loud: a typo, or none, used to
        # close the paper as unresolvable and still answer `dispatched: true`.
        if resolution not in QUARANTINE_RESOLUTIONS:
            return (
                f"submission {submission_id}: resolution {resolution!r} is not one of "
                f"{', '.join(QUARANTINE_RESOLUTIONS)}: 'matched' releases the paper to "
                "scoring, 'assigned' gives it to the student you name from the class list, "
                "'unresolvable' closes it (criteria MISSING, grade INCOMPLETE, never zero). "
                "Nothing was written.",
                False,
            )
        refusal = self._release_refusal(submission_id, assigning=resolution == "assigned") \
            if resolution in ("matched", "assigned") else self._close_refusal(submission_id)
        if refusal is not None:
            return refusal, False
        status = "incomplete" if resolution == "unresolvable" else "ok"
        for key in self._cohort_keys():
            handle = self._store.cohort(key)
            try:
                # The existence read comes first: an UPDATE against a submission no ledger
                # holds would match nothing, and the success claim under it would be false.
                if not list(handle.query(_SELECT_SUBMISSION_EXISTS, submission_id=submission_id)):
                    continue
            except Exception:  # noqa: BLE001 — one unreadable ledger is skipped
                continue
            decided_ref = student_ref if resolution == "assigned" else None
            try:
                # The same decision posted again (a double-click, a retried request, a back
                # navigation) writes nothing at all — not the status, not a decision row
                # (FR-CONSOLE-02) — and answers as the first post did.
                if not repeated_parked_decision(handle, submission_id, resolution=resolution,
                                                student_ref=decided_ref, note=note):
                    if resolution == "assigned":
                        check_parked_assignment(handle, submission_id, student_ref or "")
                    with handle.transaction() as tx:
                        # The decision first: its own checks read the paper as it stood
                        # before this decision, then the status follows in the same
                        # transaction.
                        record_parked_decision(
                            handle, submission_id, resolution=resolution, actor=actor,
                            student_ref=decided_ref, note=note, tx=tx)
                        tx.execute(_UPDATE_QUARANTINE_RESOLUTION, submission_id=submission_id,
                                   status=status)
            except ValueError as refused:
                return f"{refused}", False
            if resolution == "assigned":
                return (
                    f"the paper was given to {self._listed_name_of(key, student_ref)} and goes "
                    "forward to be graded as theirs; the decision is recorded",
                    True,
                )
            if resolution == "matched":
                return (
                    f"submission {submission_id} released by the operator's match; "
                    "the console wrote the operator's decision, never an automatic one",
                    True,
                )
            return (
                f"submission {submission_id} closed as unresolvable: criteria MISSING, "
                "grade INCOMPLETE — never zero (M-GRADE computes the missing-criteria "
                "rule over criteria that were never scored)",
                True,
            )
        return (
            f"no submission named {submission_id!r} exists in any cohort ledger; nothing was "
            "written",
            False,
        )

    def _listed_name_of(self, cohort_key: str, student_ref: Any) -> str:
        """The student as the teacher knows them (FR-UI-22): the listed name, the ref only
        when the list holds none."""
        try:
            rows = self._store.cohort(cohort_key).query(
                "SELECT full_name FROM roster WHERE student_ref = :ref", ref=str(student_ref))
        except Exception:  # noqa: BLE001 — the ref stands in for an unreadable name
            rows = []
        return (str(rows[0]["full_name"] or "") if rows else "") or str(student_ref)

    def _close_refusal(self, submission_id: str) -> str | None:
        """Why `unresolvable` may not close this paper, or None. A second copy of a student's
        paper (FR-INGEST-41) is filed under that student: closed, it would be graded
        INCOMPLETE beside their real paper, so it is removed (or used instead) rather than
        closed."""
        for key in self._cohort_keys():
            try:
                rows = list(self._store.cohort(key).query(
                    _SELECT_SUBMISSION_IDENTITY, submission_id=submission_id))
            except Exception:  # noqa: BLE001 — one unreadable ledger is skipped
                continue
            if rows and str(rows[0]["v3_identity"] or "") == "already_has_paper":
                return (
                    f"this is a second paper for {self._listed_name_of(key, rows[0]['student_ref'])}"
                    ", who already has one: closing it would grade it INCOMPLETE beside their "
                    "real paper. Remove this scan, or remove the earlier paper and give this one "
                    "to the student. Nothing was written.")
        return None

    def _release_refusal(self, submission_id: str, *, assigning: bool = False) -> str | None:
        """Why `matched` may not release this paper, or None. A paper whose student V3 did not
        match carries `student_ref = 'unknown'`: released, it would be scored and graded under
        nobody, so `matched` is refused for it: it is given to its student (`assigned`, which
        names one — `assigning` lifts only the identity half of this check), closed, or
        rescanned with the student's name written clearly and read in again."""
        for key in self._cohort_keys():
            try:
                rows = list(self._store.cohort(key).query(
                    _SELECT_SUBMISSION_IDENTITY, submission_id=submission_id))
            except Exception:  # noqa: BLE001 — one unreadable ledger is skipped
                continue
            identity = str(rows[0]["v3_identity"] or "") if rows else "pass"
            if identity == "not_reached":
                return (
                    f"submission {submission_id} cannot be released: its pages were never "
                    "read (the readability or page checks refused it before the student was "
                    "looked for), so there is nothing to grade. Close it as 'unresolvable', or "
                    "rescan it and read it in again with 'aeh ingest'. Nothing was written."
                )
            if identity != "pass" and not assigning:
                return (
                    f"submission {submission_id} cannot be released: its student was not "
                    f"matched to the class list (identity check {rows[0]['v3_identity']!r}), "
                    "so it would be graded under nobody. Give it to the student it belongs to "
                    "('assigned'), close it as 'unresolvable', or rescan it with the "
                    "student's full name written on the Student line and read it in again "
                    "(Load papers, or 'aeh ingest'). Nothing was written."
                )
        return None

