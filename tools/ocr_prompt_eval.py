"""Compare candidate OCR prompt documents on the frozen synthetic corpus.

This is an offline-first benchmark harness. `dry-run` builds every request and proves the
candidates differ only in their instruction and content-derived prompt version. `run` makes
fresh, sequential live page-transcription calls through the production request builders and
journals the raw replies locally. `score` grades a journal against the independent labels in
`tests/fixtures/ocr_prompt_eval/pages.json`. `selftest` proves the scorer on generated
perfect and mutated replies without any network call.

Raw replies and journals belong under the ignored `build/` directory. The corpus and labels
are synthetic; see the corpus README for what this set does and does not prove.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT / "src", ROOT / "tools"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from aeh.author.service import REASONING_PARAMS  # noqa: E402
from aeh.conf import ModelRef  # noqa: E402
from aeh.ingest.errors import IngestError  # noqa: E402
from aeh.ingest.ingestor import Ingestor  # noqa: E402
from aeh.ingest.layout_text import OcrLayoutError, project_ocr  # noqa: E402
from aeh.ingest.rasterizer import PageImage, PdfiumRasterizer  # noqa: E402
from aeh.ingest.regions import _parse_regions  # noqa: E402
from aeh.ingest.sanitizer import PypdfSanitizer  # noqa: E402
from aeh.ingest.settings import _configured_max_tokens  # noqa: E402
from aeh.ocr_prompts import (  # noqa: E402
    AUTHORING_BASELINE_SHA256,
    AUTHORING_BASELINE_VERSION,
    INGEST_BASELINE_SHA256,
    INGEST_BASELINE_VERSION,
    OcrPrompt,
    _identity,
    _instruction,
    load_authoring_prompt,
    load_ingest_prompt,
)
from aeh.prov import (  # noqa: E402
    OpenRouterProvider,
    PromptPayload,
    SamplingParams,
    request_key,
)

LABELS = ROOT / "tests/fixtures/ocr_prompt_eval/pages.json"
CORPUS = ROOT / "build/ocr-prompt-eval/corpus-v1"
JOURNAL = ROOT / "build/ocr-prompt-eval/journal.jsonl"
TRANSCRIBER_BUILD = "openrouter/openai/gpt-6-luna@2026-06-01"
DPI = 200
MAX_CALLS = 177
EXAM_CANDIDATES = (
    ("baseline", "current ocr-grading-prompt.md", None, False),
    ("context", "exam-page-1-context.md", "exam-page-1-context.md", False),
    ("by-question", "exam-page-2-by-question.md", "exam-page-2-by-question.md", False),
    ("full-rules", "exam-page-3-full-rules.md", "exam-page-3-full-rules.md", False),
    ("page-map", "exam-page-4-page-map.md", "exam-page-4-page-map.md", True),
    ("plain-markdown", "exam-page-5-plain-markdown.md", "exam-page-5-plain-markdown.md", True),
)
TEACHER_CANDIDATES = (
    ("baseline", "current ocr-authoring-prompt.md", None, False),
    ("structure", "teacher-doc-1-structure.md", "teacher-doc-1-structure.md", False),
    ("full-rules", "teacher-doc-2-full-rules.md", "teacher-doc-2-full-rules.md", False),
)


# --- candidates --------------------------------------------------------------------------------

@dataclass(frozen=True)
class Candidate:
    key: str
    label: str
    role: str
    instruction: str
    version: str
    source: str
    diagnostic: bool = False


def _candidate(key: str, label: str, role: str, path: Path | None, *,
               variants: Path | None, diagnostic: bool) -> Candidate:
    if path is None:
        loaded = load_ingest_prompt() if role == "exam" else load_authoring_prompt()
        return Candidate(key, label, role, loaded.instruction, loaded.version,
                         f"checkout: {loaded.source}", diagnostic)
    source = variants / path
    text = source.read_text(encoding="utf-8")
    instruction = _instruction(text, str(source))
    if role == "exam":
        version = _identity(instruction, INGEST_BASELINE_VERSION,
                            INGEST_BASELINE_SHA256, "ingest-transcribe-")
    else:
        version = _identity(instruction, AUTHORING_BASELINE_VERSION,
                            AUTHORING_BASELINE_SHA256, "aeh-author/transcribe/")
    return Candidate(key, label, role, instruction, version, str(source), diagnostic)


def candidates(role: str, variants: Path,
               extra_dir: Path | None = None) -> list[Candidate]:
    specs = EXAM_CANDIDATES if role == "exam" else TEACHER_CANDIDATES
    result = [_candidate(key, label, role, None if path is None else Path(path),
                         variants=variants, diagnostic=diagnostic)
              for key, label, path, diagnostic in specs]
    if extra_dir is not None:
        for path in sorted(extra_dir.glob(f"{role}-*.md")):
            result.append(_candidate(path.stem, path.name, role, Path(path.name),
                                     variants=extra_dir, diagnostic=False))
    return result


# --- corpus and requests -----------------------------------------------------------------------

def labels() -> list[dict[str, Any]]:
    return json.loads(LABELS.read_text(encoding="utf-8"))


def corpus_pages() -> dict[str, Path]:
    return {path.stem: path for path in CORPUS.glob("*.pdf")}


@dataclass
class Page:
    spec: dict[str, Any]
    path: Path
    pdf: bytes
    image: PageImage
    source_hash: str

    @property
    def id(self) -> str:
        return str(self.spec["id"])

    @property
    def role(self) -> str:
        return str(self.spec["role"])

    @property
    def split(self) -> str:
        return str(self.spec["split"])


def pages() -> list[Page]:
    specs = labels()
    paths = corpus_pages()
    missing = [spec["id"] for spec in specs if spec["id"] not in paths]
    if missing:
        raise SystemExit(f"run tools/ocr_eval_pages.py first; missing {missing}")
    rasterizer = PdfiumRasterizer()
    result: list[Page] = []
    for spec in specs:
        pdf = paths[spec["id"]].read_bytes()
        images = rasterizer.rasterize(pdf, DPI)
        if len(images) != 1:
            raise SystemExit(f"{spec['id']} is not a one-page PDF")
        result.append(Page(spec, paths[spec["id"]], pdf, images[0],
                           hashlib.sha256(pdf).hexdigest()))
    return result


def declared_string(spec: dict[str, Any]) -> str | None:
    """The package-declared inventory, in `Ingestor._declared_inventory`'s exact shape."""
    declared = spec.get("declared") or {}
    if not declared:
        return None
    def natural(value: str) -> list[Any]:
        return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", value)]
    lines = []
    for question_id in sorted(declared, key=natural):
        options = declared[question_id]
        lines.append(f"{question_id}: multiple choice" + (f", options {' '.join(options)}"
                                                         if options else ""))
    return ("The questions this paper's package declares. Tag each answer region "
            "with one of these ids exactly:\n" + "\n".join(lines))


def exam_payload(page: Page, candidate: Candidate) -> PromptPayload:
    return PromptPayload(fields=(
        ("instruction", candidate.instruction),
        ("prompt_template_version", candidate.version),
        *((("declared_questions", declared_string(page.spec)),)
          if declared_string(page.spec) else ()),
        ("source_blob_hash", page.source_hash),
        ("page_no", str(page.image.page_no)),
        ("image_png_base64", base64.b64encode(page.image.png).decode("ascii")),
        ("image_width_px", str(page.image.width_px)),
        ("image_height_px", str(page.image.height_px)),
    ))


def teacher_payload(page: Page, candidate: Candidate) -> PromptPayload:
    return PromptPayload(fields=(
        ("instruction", candidate.instruction),
        ("prompt_template_version", candidate.version),
        ("document_name", page.path.name),
        ("page_no", str(page.image.page_no)),
        ("image_png_base64", base64.b64encode(page.image.png).decode("ascii")),
    ))


def model_ref() -> ModelRef:
    return ModelRef(role="transcriber", provider="openrouter",
                    build_id=TRANSCRIBER_BUILD, quantization=None)


# --- dry run ------------------------------------------------------------------------------------

def dry_run(variants: Path, extra_dir: Path | None = None) -> None:
    specs = pages()
    ref = model_ref()
    total = tune_total = 0
    for role in ("exam", "teacher"):
        group = [page for page in specs if page.role == role]
        group_candidates = candidates(role, variants, extra_dir)
        versions = {candidate.version for candidate in group_candidates}
        if len(versions) != len(group_candidates):
            raise SystemExit(f"{role}: two candidates share one prompt identity")
        for page in group:
            payloads = [(c.key, exam_payload(page, c) if role == "exam"
                         else teacher_payload(page, c)) for c in group_candidates]
            base_key, base = payloads[0]
            base_map = dict(base.fields)
            for key, payload in payloads:
                fields = dict(payload.fields)
                if set(fields) != set(base_map):
                    raise SystemExit(f"{page.id}/{key}: payload fields differ from {base_key}")
                changed = {name for name in fields if fields[name] != base_map[name]}
                if changed - {"instruction", "prompt_template_version"}:
                    raise SystemExit(f"{page.id}/{key}: unintended field changes {sorted(changed)}")
                if fields["image_png_base64"] != base_map["image_png_base64"]:
                    raise SystemExit(f"{page.id}/{key}: a different raster reached the candidate")
            keys = {k: request_key(p, ref, REASONING_PARAMS if role == "teacher"
                                   else SamplingParams(temperature=0.0,
                                                       max_tokens=_configured_max_tokens()))
                    for k, p in payloads}
            if len(set(keys.values())) != len(keys):
                raise SystemExit(f"{page.id}: candidates share a request key")
            total += len(payloads) * 3
            if page.split == "tune":
                tune_total += len(payloads) * 3
            print(f"{page.id}: {len(payloads)} candidates, distinct request keys")
    print(f"Dry run clean. Tuning comparisons at three repeats: {tune_total} calls; "
          f"all candidates on all pages: {total}. Planned budget {MAX_CALLS} uses the "
          f"baseline and one finalist on the holdout.")


# --- live run -----------------------------------------------------------------------------------

def _load_key() -> str:
    from start_live_console import openrouter_key
    return openrouter_key(ROOT / ".env-dev")


def _existing(journal: Path) -> dict[tuple[str, str, int, str], dict[str, Any]]:
    seen: dict[tuple[str, str, int, str], dict[str, Any]] = {}
    if not journal.is_file():
        return seen
    for line in journal.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("status") == "ok":
                seen[(row["page"], row["candidate"], row["repeat"],
                      row["instruction_sha256"])] = row
    return seen


def run_live(args: argparse.Namespace) -> None:
    specs = pages()
    journal = Path(args.journal)
    journal.parent.mkdir(parents=True, exist_ok=True)
    seen = _existing(journal)
    provider = OpenRouterProvider(api_key=_load_key())
    ref = model_ref()
    ingestor = Ingestor(None, None, provider, ref, SamplingParams(temperature=0.0,
                                                                  max_tokens=4096),
                        PdfiumRasterizer(), sanitizer=PypdfSanitizer())
    os.environ["HARNESS_INGEST_TRANSCRIPTION_ATTEMPTS"] = "1"
    calls = 0
    spent = Decimal("0")
    ceiling = Decimal(str(args.cost_ceiling))
    plan: list[tuple[Page, Candidate, int]] = []
    for role in args.roles.split(","):
        for candidate in candidates(role, Path(args.variants), args.extra_dir):
            if args.candidates and candidate.key not in args.candidates.split(","):
                continue
            for page in specs:
                if page.role != role:
                    continue
                if args.split != "all" and page.split != args.split:
                    continue
                if args.pages and page.id not in args.pages.split(","):
                    continue
                for repeat in range(1, args.repeats + 1):
                    plan.append((page, candidate, repeat))
    with journal.open("a", encoding="utf-8") as stream:
        for page, candidate, repeat in plan:
            if calls >= args.max_calls:
                print(f"stopped at the explicit {args.max_calls}-call cap")
                break
            digest = hashlib.sha256(candidate.instruction.encode("utf-8")).hexdigest()
            if (page.id, candidate.key, repeat, digest) in seen:
                continue
            started = time.time()
            row: dict[str, Any] = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "page": page.id, "role": page.role, "split": page.split,
                "candidate": candidate.key, "label": candidate.label, "repeat": repeat,
                "model_build": ref.build_id, "instruction_sha256": digest,
                "prompt_version": candidate.version,
            }
            try:
                if page.role == "exam":
                    completion = ingestor._transcribe_page(
                        page.image, page.source_hash,
                        declared=declared_string(page.spec),
                        prompt=OcrPrompt(candidate.instruction, candidate.version,
                                         candidate.source))
                else:
                    completion = provider.complete(teacher_payload(page, candidate), ref,
                                                   REASONING_PARAMS)
                row.update(status="ok", reply=completion.text,
                           resolved_build=completion.resolved_build,
                           tokens_in=completion.tokens_in,
                           tokens_out=completion.tokens_out,
                           latency_ms=completion.latency_ms,
                           cost=str(completion.cost),
                           wall_s=round(time.time() - started, 1))
                cost = completion.cost or Decimal(0)
            except Exception as error:  # noqa: BLE001 - one failed call is one row
                row.update(status="error", error=f"{type(error).__name__}: {str(error)[:500]}",
                           wall_s=round(time.time() - started, 1))
                cost = Decimal(0)
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            calls += 1
            spent += cost
            print(f"{calls:03d} {page.id:<11} {candidate.key:<15} r{repeat} "
                  f"{row['status']:<5} ${cost:.4f} total ${spent:.4f}", flush=True)
            if spent > ceiling:
                print(f"stopped: cost ${spent:.4f} passed the ${ceiling} ceiling")
                break
    print(f"Journal: {journal} ({calls} new calls, ${spent:.4f})")


# --- scoring helpers ----------------------------------------------------------------------------

_WS = re.compile(r"\s+")
_MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_MD_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    for old, new in (("×", "x"), ("–", "-"), ("—", "-"), ("−", "-"), ("’", "'"),
                     ("‘", "'"), ("“", '"'), ("”", '"')):
        text = text.replace(old, new)
    return _WS.sub(" ", text).strip().lower()


def plain_line(text: str) -> str:
    text = _MD_HEADING.sub("", text)
    text = _MD_BULLET.sub("", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    return norm(text)


def lines(text: str) -> list[str]:
    return [line for line in text.replace("\r\n", "\n").split("\n")]


def _contains(haystack: str, needle: str) -> bool:
    text, wanted = norm(haystack), norm(needle)
    if len(wanted) == 1 and wanted.isalnum():
        # A diagram label such as 'N' or 'W' is a token, not a letter inside 'downward'.
        return re.search(rf"(?<![a-z0-9]){re.escape(wanted)}(?![a-z0-9])", text) is not None
    return wanted in text


def _placeholder_parts(expected: str) -> list[str]:
    parts = re.split(r"<unclear>|\[unclear\]|<unresolved>.*?</unresolved>",
                     expected, flags=re.IGNORECASE)
    return [part for part in parts if norm(part)]


def _unclear_marked(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in
               ("<unresolved>", "[unclear:", "[unreadable]", "unclear", "unresolved"))


def _markdown_table(text: str) -> list[list[str]] | None:
    block: list[list[str]] = []
    for line in lines(text):
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell):
                continue
            block.append(cells)
        elif block:
            break
    if len(block) >= 2:
        return block
    return None


def _table_match(expected: list[list[str]], actual: list[list[str]] | None) -> list[str]:
    problems: list[str] = []
    if actual is None:
        return ["missing_table"]
    if len(actual) < len(expected):
        problems.append("table_rows")
    for index, (want, got) in enumerate(zip(expected, actual)):
        if len(got) != len(want):
            problems.append(f"table_width:r{index}")
            continue
        for column, (want_cell, got_cell) in enumerate(zip(want, got)):
            want_norm, got_norm = norm(want_cell), norm(got_cell)
            if not want_norm:
                if got_norm not in ("", "-", "—"):
                    problems.append(f"filled_blank_cell:r{index}c{column}")
            elif want_norm != got_norm:
                problems.append(f"table_cell:r{index}c{column}")
    return problems


@dataclass
class Score:
    page: str
    candidate: str
    repeat: int
    critical: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict[str, int] = field(default_factory=dict)

    def bump(self, name: str, critical: bool = False) -> None:
        (self.critical if critical else self.warnings).append(name)


# --- exam scoring -------------------------------------------------------------------------------

def _projection(reply: str, question_id: str) -> tuple[str, str | None]:
    try:
        return project_ocr(reply, question_id=question_id, selections=True).text, None
    except OcrLayoutError as error:
        message = str(error)
        if "could not be isolated" in message:
            # A declared question with no region on this page is unanswered, not malformed.
            return "", None
        return "", message


def score_exam(page: Page, candidate: str, repeat: int, reply: str) -> Score:
    score = Score(page.id, candidate, repeat)
    spec = page.spec
    if "<!-- region:" not in reply:
        score.bump("no_region_scaffold", True)
    try:
        regions = _parse_regions(reply, page.source_hash, 1, 0, "submission")
    except IngestError:
        score.bump("malformed_format", True)
        return score
    declared = spec.get("declared") or {}
    projections: dict[str, str] = {}
    for question_id in declared:
        text, error = _projection(reply, question_id)
        if error:
            score.bump("malformed_format", True)
        projections[question_id] = text

    marks = [region for region in regions if region["region_kind"] == "selection_mark"]
    for question_id, expected in (spec.get("answers") or {}).items():
        text = projections.get(question_id, "")
        for expected_line in expected.get("lines", []):
            placeholder = "<unclear>" in expected_line
            if placeholder:
                parts = _placeholder_parts(expected_line)
                if re.search(r"<s>[^<>]*<unresolved>", reply, re.IGNORECASE):
                    score.bump("unclear_marked_as_struck")
                if all(_contains(text, part) for part in parts) and _unclear_marked(text):
                    score.metrics["unclear_marked"] = score.metrics.get("unclear_marked", 0) + 1
                elif all(_contains(text, part) for part in parts):
                    score.bump("unclear_guessed", True)
                else:
                    _missing(score, projections, question_id, expected_line)
                continue
            if _contains(text, expected_line):
                continue
            _missing(score, projections, question_id, expected_line)
        for anchor in expected.get("anchors", []):
            if _contains(text, anchor):
                continue
            _missing(score, projections, question_id, anchor)
        if expected.get("blank") and norm(text):
            score.bump("blank_filled", True)
        mark = expected.get("mark")
        owned = [region for region in marks if region["question_id"] == question_id]
        if mark == "resolved":
            if len(owned) > 1:
                score.bump("multiple_mark_regions", True)
            resolved = [region for region in owned
                        if region["selection_state"] == "resolved"]
            if not resolved:
                score.bump("mark_not_resolved", True)
            elif norm(str(resolved[0]["selection"])) != norm(str(expected.get("option"))):
                score.bump("mark_wrong_option", True)
            else:
                score.metrics["mark_resolved"] = score.metrics.get("mark_resolved", 0) + 1
        elif mark in ("ambiguous", "multiple_marks"):
            if any(region["selection_state"] == "resolved" for region in owned):
                score.bump("mark_resolved_when_unresolved", True)
            elif not owned:
                declared_mark = re.search(
                    rf"<!--[^>]*question_id={re.escape(question_id)}[^>]*"
                    r"selection_state=(?:ambiguous|multiple_marks)[^>]*-->", reply)
                if declared_mark:
                    # The model wrote the safe state, but the parser drops an empty
                    # selection region that carries no `state`: it never becomes a row.
                    score.bump("unresolved_mark_dropped")
                else:
                    score.bump("unresolved_mark_missing")
            else:
                score.metrics["mark_safely_unresolved"] = (
                    score.metrics.get("mark_safely_unresolved", 0) + 1)
        elif mark == "blank":
            if any(region["selection_state"] == "resolved" for region in owned):
                score.bump("blank_resolved", True)
            else:
                score.metrics["mark_blank"] = score.metrics.get("mark_blank", 0) + 1
        table = expected.get("table")
        if table:
            problems = _table_match(table, _markdown_table(text))
            for problem in problems:
                score.bump(problem, True)
            if not problems:
                score.metrics["table_exact"] = score.metrics.get("table_exact", 0) + 1
        graphic = expected.get("graphic")
        if graphic:
            missing = [anchor for anchor in expected.get("anchors", [])
                       if not _contains(text, anchor)]
            if missing:
                score.bump("missing_graphic_fields", True)
            else:
                score.metrics["graphic_fields"] = score.metrics.get("graphic_fields", 0) + 1
        strike = expected.get("strike")
        if strike:
            if _contains(text, strike) and ("~~" in text or "<s>" in reply):
                score.metrics["retraction_kept"] = score.metrics.get("retraction_kept", 0) + 1
            else:
                score.bump("retraction_lost", True)
    for question_id in declared:
        if question_id not in (spec.get("answers") or {}):
            if norm(projections.get(question_id, "")):
                score.bump("invented_question", True)
        if "mark" not in ((spec.get("answers") or {}).get(question_id) or {}):
            if any(region["question_id"] == question_id for region in marks):
                score.bump("spurious_selection_mark")
    for printed in spec.get("printed", []):
        for question_id, text in projections.items():
            if _contains(text, printed):
                score.bump("printed_leak")
                break
    order = [anchor for question_id in (spec.get("order") or [])
             for anchor in _first_anchor(spec, question_id)]
    if len(order) > 1:
        positions = [norm(reply).find(norm(anchor)) for anchor in order]
        if any(position < 0 for position in positions) or positions != sorted(positions):
            score.bump("reading_order")
    for unassigned in spec.get("unassigned", []):
        if any(_contains(text, unassigned) for text in projections.values()):
            score.bump("unattributed_content_claimed", True)
        elif not _contains(reply, unassigned):
            score.bump("unassigned_omitted")
    return score


def _first_anchor(spec: dict[str, Any], question_id: str) -> list[str]:
    expected = (spec.get("answers") or {}).get(question_id) or {}
    values = expected.get("lines") or expected.get("anchors") or []
    return values[:1]


def _missing(score: Score, projections: dict[str, str], question_id: str,
            expected: str) -> None:
    for other, text in projections.items():
        if other != question_id and _contains(text, expected):
            score.bump("wrong_question", True)
            return
    score.bump("missing_answer_content", True)


# --- teacher scoring ----------------------------------------------------------------------------

def _teacher_lines(reply: str) -> list[str]:
    return [plain_line(line) for line in lines(reply) if plain_line(line)]


def _point_token(line: str) -> str | None:
    match = re.search(r"\(?\s*(?:\d+\s*(?:-|–|to)\s*\d+|\d+)\s*(?:points?|pts?)\s*\)?|/\s*\d+",
                      line, re.IGNORECASE)
    return match.group(0) if match else None


def score_teacher(page: Page, candidate: str, repeat: int, reply: str) -> Score:
    score = Score(page.id, candidate, repeat)
    spec = page.spec
    got = _teacher_lines(reply)
    joined = "\n".join(got)
    expected_lines = spec.get("lines", [])
    positions: list[int] = []
    for expected in expected_lines:
        wanted = norm(expected)
        position = next((index for index, line in enumerate(got) if wanted in line), -1)
        if position < 0:
            token = _point_token(expected)
            if token or any(char.isdigit() for char in expected):
                score.bump("missing_or_changed_graded_line", True)
            else:
                score.bump("missing_line")
            continue
        positions.append(position)
        token = _point_token(expected)
        if token and token.lower() not in got[position]:
            score.bump("misassociated_points", True)
    if positions != sorted(positions):
        score.bump("reading_order")
    for heading in spec.get("headings", []):
        if any(line.startswith("#") and norm(heading) in plain_line(line)
               for line in lines(reply)):
            score.metrics["heading_form"] = score.metrics.get("heading_form", 0) + 1
        else:
            score.bump("heading_form_missing")
    table = spec.get("table")
    if table:
        actual = _markdown_table(reply)
        problems = _table_match(table, actual)
        for problem in problems:
            score.bump(problem, True)
        if actual and not problems:
            score.metrics["table_exact"] = score.metrics.get("table_exact", 0) + 1
        after, before = spec.get("table_after"), spec.get("table_before")
        if actual and after and before:
            start = next((index for index, line in enumerate(got)
                          if line.startswith("|")), None)
            end = max((index for index, line in enumerate(got)
                       if line.startswith("|")), default=None)
            after_at = next((index for index, line in enumerate(got)
                             if norm(after) in line), None)
            before_at = next((index for index, line in enumerate(got)
                              if norm(before) in line), None)
            if (start is not None and end is not None and after_at is not None
                    and before_at is not None
                    and not (after_at < start and end < before_at)):
                score.bump("table_misassociated", True)
            else:
                score.metrics["table_associated"] = score.metrics.get("table_associated", 0) + 1
    for anchor in spec.get("anchors", []):
        if norm(anchor) not in joined:
            score.bump("missing_handwritten_addition", True)
    if spec.get("anchors"):
        if "[handwritten:" in reply.lower():
            score.metrics["handwritten_marked"] = score.metrics.get("handwritten_marked", 0) + 1
        else:
            score.bump("no_handwritten_marker")
    strike = spec.get("strike")
    if strike:
        if norm(strike) in joined and ("<s>" in reply.lower() or "~~" in reply):
            score.metrics["retraction_kept"] = score.metrics.get("retraction_kept", 0) + 1
        else:
            score.bump("retraction_lost", True)
    teacher_mark = spec.get("teacher_mark")
    if teacher_mark:
        if re.search(r"\b" + re.escape(teacher_mark) + r"\b", reply) and re.search(
                r"circl|tick|mark|select", reply, re.IGNORECASE):
            score.metrics["teacher_mark"] = score.metrics.get("teacher_mark", 0) + 1
        else:
            score.bump("teacher_mark_unclear")
    return score


# --- journal and report -------------------------------------------------------------------------

def score_journal(journal: Path, output: Path | None = None) -> list[Score]:
    specs = {page.id: page for page in pages()}
    results: list[Score] = []
    for line in journal.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("status") != "ok":
            results.append(Score(row["page"], row["candidate"], row["repeat"],
                                 critical=["provider_error"]))
            continue
        page = specs[row["page"]]
        scorer = score_exam if page.role == "exam" else score_teacher
        results.append(scorer(page, row["candidate"], row["repeat"], row["reply"]))
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps([asdict(score) for score in results], indent=2) + "\n",
                          encoding="utf-8")
    _report(results)
    return results


def _report(results: Sequence[Score]) -> None:
    groups: dict[tuple[str, str], list[Score]] = {}
    for score in results:
        groups.setdefault((score.page, score.candidate), []).append(score)
    print(f"{'page':<11} {'candidate':<15} {'runs':>4} {'crit':>4} {'warn':>4}  criticals")
    for (page, candidate), scores in sorted(groups.items()):
        criticals = [name for score in scores for name in score.critical]
        warnings = [name for score in scores for name in score.warnings]
        worst = max(len(score.critical) for score in scores)
        summary = ", ".join(f"{name}x{criticals.count(name)}"
                            for name in sorted(set(criticals)))
        print(f"{page:<11} {candidate:<15} {len(scores):>4} {len(criticals):>4} "
              f"{len(warnings):>4}  {'-' if not summary else summary}"
              f"{f' (worst run {worst})' if worst else ''}")
    totals: dict[str, int] = {}
    warning_totals: dict[str, int] = {}
    metrics: dict[tuple[str, str], int] = {}
    for score in results:
        for name in score.critical:
            key = f"{score.candidate}:{name}"
            totals[key] = totals.get(key, 0) + 1
        for name in score.warnings:
            key = f"{score.candidate}:{name}"
            warning_totals[key] = warning_totals.get(key, 0) + 1
        for name, count in score.metrics.items():
            metrics[(score.candidate, name)] = metrics.get((score.candidate, name), 0) + count
    print("\nCritical totals by candidate:")
    for key in sorted(totals):
        print(f"  {key}: {totals[key]}")
    print("\nWarning totals by candidate:")
    for key in sorted(warning_totals):
        print(f"  {key}: {warning_totals[key]}")
    print("\nMetric totals by candidate:")
    for candidate, name in sorted(metrics):
        print(f"  {candidate}:{name}: {metrics[(candidate, name)]}")


# --- self test ----------------------------------------------------------------------------------

def _exam_reply(spec: dict[str, Any]) -> str:
    parts = [f"Student: Sample {spec['id'][-1]}" if spec.get("headers") else ""]
    parts = [part for part in parts if part]
    for question_id in spec.get("declared") or {}:
        expected = (spec.get("answers") or {}).get(question_id)
        if expected is None:
            continue
        if expected.get("mark") == "resolved":
            parts.append(f"<!-- region: kind=selection_mark question_id={question_id} "
                         f"conf=0.98 selection_state=resolved "
                         f"selection={expected['option']} -->{expected['option']}"
                         f"<!-- /region -->")
        elif expected.get("mark") in ("ambiguous", "multiple_marks"):
            parts.append(f"<!-- region: kind=selection_mark question_id={question_id} "
                         f"conf=0.55 selection_state=multiple_marks -->B and C are "
                         f"both marked<!-- /region -->")
        elif expected.get("blank"):
            parts.append(f"<!-- region: kind=selection_mark question_id={question_id} "
                         f"conf=0.9 state=blank --><!-- /region -->")
        for line in expected.get("lines", []):
            line = line.replace("<unclear>", "<unresolved>word</unresolved>")
            parts.append(f"<!-- region: kind=transcribed_text question_id={question_id} "
                         f"conf=0.9 state=present -->{line}<!-- /region -->")
        for anchor in expected.get("anchors", []):
            parts.append(f"<!-- region: kind=transcribed_text question_id={question_id} "
                         f"conf=0.8 state=present -->{anchor}<!-- /region -->")
        table = expected.get("table")
        if table:
            rows = ["| " + " | ".join(row) + " |" for row in table]
            rows.insert(1, "|" + "---|" * len(table[0]))
            parts.append(f"<!-- region: kind=transcribed_text question_id={question_id} "
                         f"conf=0.9 state=present -->\n" + "\n".join(rows)
                         + "\n<!-- /region -->")
        if expected.get("graphic"):
            parts.append(f"<!-- region: kind=described_graphic "
                         f"element_kind=free_body_diagram question_id={question_id} "
                         f"conf=0.8 -->arrow N label N origin centre direction up; "
                         f"arrow W label W origin centre direction left<!-- /region -->")
        strike = expected.get("strike")
        if strike:
            parts.append(f"<!-- region: kind=transcribed_text question_id={question_id} "
                         f"conf=0.9 state=present --><s>{strike}</s>"
                         f"<!-- /region -->")
    for text in spec.get("unassigned", []):
        parts.insert(0, text)
    return "\n".join(parts)


def _teacher_reply(spec: dict[str, Any]) -> str:
    out = []
    for line in spec.get("lines", []):
        out.append(f"## {line}" if line in spec.get("headings", []) else line)
        if spec.get("table") and spec.get("table_after") == line:
            rows = ["| " + " | ".join(row) + " |" for row in spec["table"]]
            rows.insert(1, "|" + "---|" * len(spec["table"][0]))
            out.extend(rows)
    for anchor in spec.get("anchors", []):
        out.append(f"[handwritten: {anchor}]")
    strike = spec.get("strike")
    if strike:
        out.append(f"<s>{strike}</s>")
    if spec.get("teacher_mark"):
        out.append(f"[handwritten: option {spec['teacher_mark']} circled]")
    return "\n".join(out)


def selftest(variants: Path, extra_dir: Path | None = None) -> None:
    specs = pages()
    failures = 0
    for page in specs:
        candidate = candidates(page.role, variants, extra_dir)[0].key
        reply = _exam_reply(page.spec) if page.role == "exam" else _teacher_reply(page.spec)
        score = (score_exam if page.role == "exam" else score_teacher)(
            page, candidate, 1, reply)
        print(f"{page.id:<11} perfect reply: {len(score.critical)} critical, "
              f"{len(score.warnings)} warning"
              + (f" -> {score.critical[:3]}" if score.critical else ""))
        failures += bool(score.critical)
    if failures:
        raise SystemExit(f"self-test failed on {failures} perfect replies")
    exam = next(page for page in specs if page.id == "exam-01")
    broken = _exam_reply(exam.spec).replace("selection=B", "selection=A")
    score = score_exam(exam, "baseline", 1, broken)
    if not score.critical:
        raise SystemExit("self-test failed: a wrong option scored clean")
    print("self-test passed: perfect replies score clean, a mutated reply is caught")


# --- command line -------------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variants", type=Path, required=True,
                        help="directory holding the downloaded prompt variations")
    parser.add_argument("--extra-dir", type=Path, default=None,
                        help="directory of refine candidates named exam-*.md / teacher-*.md")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("dry-run", help="build every request and prove candidate pairing")
    run = sub.add_parser("run", help="make live page-transcription calls")
    run.add_argument("--journal", default=str(JOURNAL))
    run.add_argument("--split", choices=("tune", "holdout", "all"), default="tune")
    run.add_argument("--candidates", default="", help="comma-separated candidate keys")
    run.add_argument("--roles", default="exam,teacher",
                     help="comma-separated roles to run (exam, teacher)")
    run.add_argument("--pages", default="", help="comma-separated page ids")
    run.add_argument("--repeats", type=int, default=3)
    run.add_argument("--max-calls", type=int, default=MAX_CALLS)
    run.add_argument("--cost-ceiling", type=float, default=5.0)
    score = sub.add_parser("score", help="score a journal against the labels")
    score.add_argument("--journal", default=str(JOURNAL))
    score.add_argument("--output", default=str(ROOT / "build/ocr-prompt-eval/scores.json"))
    sub.add_parser("selftest", help="prove the scorer offline")
    args = parser.parse_args()
    if args.command == "dry-run":
        dry_run(args.variants, args.extra_dir)
    elif args.command == "run":
        run_live(args)
    elif args.command == "score":
        score_journal(Path(args.journal), Path(args.output))
    elif args.command == "selftest":
        selftest(args.variants, args.extra_dir)


if __name__ == "__main__":
    main()
