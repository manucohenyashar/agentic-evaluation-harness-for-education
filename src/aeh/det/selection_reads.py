"""Reading each question's recorded selection from the submission's ingested document."""

from __future__ import annotations

from typing import Any

from .schema import DET_STATEMENTS
from .records import SelectionRead


class SelectionReadingMixin:
    """Reads each question's recorded selection from a submission's head document."""

    def _selection_read(
        self, cohort_handle: Any, submission_id: str, question_id: str
    ) -> SelectionRead:
        """One question's answer regions in the head document, turned into the scoring rule's input
        under the retraction rule (R47). This is the single-criterion path; the cohort pass uses
        `_selection_reads`."""
        return self._selection_reads(cohort_handle, submission_id).get(
            question_id,
            SelectionRead("absent", None, None),
        )

    def _selection_reads(
        self, cohort_handle: Any, submission_id: str, *, document_id: str | None = None
    ) -> dict[str, SelectionRead]:
        """Every question's answer in the head document, from one query for the head and one for
        its regions, so the cohort pass stays a single pass (NFR-DET-01).

        `document_id` reads a named revision instead of the head: a pinned run's member is
        scored on the revision the run pinned (`FR-PIPE-24`) — a paper re-read after the pin is
        another document, and the run never reads it (`§4.8.5`). None given, or a revision the
        paper does not hold, reads the head as before."""
        if document_id is not None:
            regions = cohort_handle.query(
                DET_STATEMENTS["select_det_regions"], document_id=document_id
            )
            if not regions:
                return {}
            return self._reads_by_question(regions)
        documents = cohort_handle.query(
            DET_STATEMENTS["select_det_document_head"], submission_id=submission_id
        )
        if not documents:
            return {}
        head = documents[-1]
        regions = cohort_handle.query(
            DET_STATEMENTS["select_det_regions"], document_id=head["document_id"]
        )
        return self._reads_by_question(regions)

    def _reads_by_question(self, regions: list[Any]) -> dict[str, SelectionRead]:
        """Group one document's region rows by question and read each group."""
        mine: dict[str, list[Any]] = {}
        for row in regions:
            # Grouped by `element_kind`, DELIBERATELY, although `#373` added
            # `document_region.question_id` and it is the better name for ownership.
            #
            # `_read_from_regions` below reads one question's regions on the premise its
            # own docstring states — "today's ingest writes one region per question,
            # making the mixed case defensive". Grouping by `element_kind` is what makes
            # that true here: a graphic lands under its own kind ("free_body_diagram"),
            # never under the question, so a question's group holds the one region that
            # answers it.
            #
            # Regrouping by `question_id` would put a question's text region AND every
            # region that follows it — its graphic, its continuation — in one group, and
            # `len(candidates) > 1` would read them as `multiple_marks`. Measured: a
            # BLANK answer with a graphic after it goes from `SelectionRead("blank", ...)`
            # — a legitimate zero under R47 — to an unresolved `multiple_marks`. That is a
            # scoring change, and it belongs to whatever issue teaches the kernel to read
            # a mixed group, not to the one that added the column.
            mine.setdefault(row["element_kind"], []).append(row)
        reads: dict[str, SelectionRead] = {}
        for question_id, rows in mine.items():
            reads[question_id] = self._read_from_regions(rows)
        return reads

    def _read_from_regions(self, mine: list[Any]) -> SelectionRead:
        """Apply the retraction rule (R47) to one question's regions (see docs/code-notes/det.md).

        Live selection-mark regions come first: if there are any they are the candidates, and more
        than one is multiple marks, so the answer is unresolved (never "take the darkest"). A
        question with no live selection mark but other live regions is still read, because a letter
        written in the margin is a valid answer recorded as a description (§7.8): one such region
        is read, more than one is multiple marks."""
        live = [row for row in mine if row["retraction"] is None]
        if not live:
            # Every region for the question was struck through: the student
            # retracted their answer and left nothing visible. That reads empty,
            # but an empty reading is not a zero (§4.8.4): it scores only if the
            # paper's recorded facts confirm the blank, and M-INGEST confirms a
            # retraction only where the cancellation is clear — otherwise it
            # routes (`DeterministicEvaluator._score_one`, FR-DET-14).
            return SelectionRead("blank", None, None)
        marks = [row for row in live if row["region_kind"] == "selection_mark"]
        candidates = marks if marks else live
        if len(candidates) > 1:
            return SelectionRead("present", "multiple_marks", None)
        region = candidates[0]
        selection: tuple[str, ...] | None = None
        selection_state = region["selection_state"]
        if selection_state == "resolved" and region["selection"]:
            # FR-INGEST-17: selection is populated only when resolved, and
            # today's ingest writes at most one option id; the kernel is
            # list-valued so the situation table stays enumerable either way.
            selection = (region["selection"],)
        return SelectionRead(
            region["content_state"], selection_state, selection
        )
