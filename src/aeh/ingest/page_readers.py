"""The page readers: the profile's page reader, then its backups, for one whole paper.

A paper is always read by one model (`document.transcriber_ref` names one build). When the first
reader fails on a paper, the next one reads the whole paper again; pages from two readers are
never put together (FR-INGEST-48). What counts as a failure is the closed list below: the reader
could not be reached or gave no usable reply, or the reply shows it could not read the page.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Sequence

from aeh.conf import ModelRef

from .errors import (
    IngestError, IngestJudgingWordsError, IngestMarkupError, IngestTranscriptionError)
from .regions import _evaluative_offences, _parse_regions
from .settings import LOGGER, _ocr_conf_floor

#: The page came back with no words at all.
NO_TEXT = "no_text"
#: The reply's region marks are broken, so the page cannot be stored.
BROKEN_REPLY = "broken_reply"
#: A description of a drawing judges the work, which would hand the graders a verdict.
JUDGING_WORDS = "judging_words"
#: The reader itself is unsure of something it read (below the confidence floor).
LOW_CONFIDENCE = "low_confidence"
#: A tick or circled letter the reader could not settle to one option.
UNCLEAR_MARK = "unclear_mark"
#: A question of this test the reader found nowhere on the paper.
MISSING_QUESTION = "missing_question"

#: The problems that leave a page unusable; any other leaves a reading the checks can still use.
UNUSABLE: frozenset[str] = frozenset({NO_TEXT, BROKEN_REPLY, JUDGING_WORDS})


@dataclass(frozen=True)
class Reading:
    """One model's reading of the whole paper. `pages` is `(transcript, source hash, page
    number)` in reading order; `kept` is whatever the caller needs to store it."""

    pages: tuple[tuple[str, str, int], ...]
    kept: Any


def reading_problems(reading: Reading, questions: Iterable[str]) -> list[dict]:
    """What went wrong in a reading, one entry per page and problem. `questions` are the test's
    question ids, empty when no test is bound."""
    floor = _ocr_conf_floor()
    found: list[dict] = []
    seen: set[str] = set()
    for position, (text, source, page_no) in enumerate(reading.pages, start=1):
        def note(problem: str, page: int = position) -> None:
            entry = {"page": page, "problem": problem}
            if entry not in found:
                found.append(entry)

        if not text.strip():
            note(NO_TEXT)
            continue
        try:
            regions = _parse_regions(text, source, page_no, 0, "reading")
        except IngestMarkupError:
            note(BROKEN_REPLY)
            continue
        for region in regions:
            seen.add(region["element_kind"])
            if region["description"] and _evaluative_offences(region["description"]):
                note(JUDGING_WORDS)
            if region["selection_state"] == "ambiguous":
                note(UNCLEAR_MARK)
            if region["ocr_conf"] is not None and region["ocr_conf"] < floor:
                note(LOW_CONFIDENCE)
    found += [{"question": question, "problem": MISSING_QUESTION}
              for question in questions if question not in seen]
    return found


def _rank(problems: Sequence[dict]) -> tuple[int, int]:
    """How bad a reading is: unusable pages first, then everything else."""
    unusable = sum(1 for entry in problems if entry["problem"] in UNUSABLE)
    return unusable, len(problems) - unusable


class PageReaderChainMixin:
    """Reads one paper with the first reader that manages it."""

    _model_ref: ModelRef
    _backup_refs: tuple[ModelRef, ...]

    def _read_with_backups(
        self, read: Callable[[ModelRef], Reading], questions: Sequence[str],
    ) -> tuple[Any, ModelRef, dict | None]:
        """`read` the paper with the page reader, then with each backup while the reading fails.

        Returns the kept reading, the model that gave it, and the record of every reader tried
        (None when the profile names no backup: there was no choice to record). When every
        reader leaves a problem, the best reading is kept, the earliest on a tie, and the
        checks that follow treat it as they always have. When none could read it, the
        failure names them all and the paper is parked (NFR-INGEST-02)."""
        if not self._backup_refs:
            return read(self._model_ref).kept, self._model_ref, None
        tried: list[dict] = []
        strikes: list[dict] = []
        best: tuple[tuple[int, int], Any, ModelRef] | None = None
        last: IngestError | None = None
        for reader in (self._model_ref, *self._backup_refs):
            try:
                reading = read(reader)
            except (IngestTranscriptionError, IngestMarkupError,
                    IngestJudgingWordsError) as error:
                strikes += getattr(error, "attempts", None) or []
                tried.append({"model": reader.build_id, "outcome": "failed",
                              "problems": [{"problem": "no_reading", "error": str(error)}]})
                LOGGER.warning("page reader %s could not read the paper: %s",
                               reader.build_id, error)
                last = error
                continue
            problems = reading_problems(reading, questions)
            tried.append({"model": reader.build_id,
                          "outcome": "unsure" if problems else "read", "problems": problems})
            rank = _rank(problems)
            if best is None or rank < best[0]:
                best = (rank, reading.kept, reader)
            if not problems:
                break
            LOGGER.info("page reader %s left %d problem(s) on the paper", reader.build_id,
                        len(problems))
        if best is None:
            if isinstance(last, (IngestJudgingWordsError, IngestMarkupError)):
                raise last
            names = ", ".join(entry["model"] for entry in tried)
            raise IngestTranscriptionError(
                f"none of the {len(tried)} page readers could read this paper ({names}); last "
                f"error: {last}", attempts=strikes) from last
        return best[1], best[2], {"used": best[2].build_id, "tried": tried}


__all__ = ["PageReaderChainMixin", "Reading", "reading_problems"]
