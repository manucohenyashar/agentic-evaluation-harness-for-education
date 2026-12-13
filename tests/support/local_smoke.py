"""The local smoke's stand-in world: an OpenAI-compatible local server, and the sample pages.

`TC-CONFORM-21` and `TC-E2E-22` both drive `aeh.conform.local_check.run_local_check` on
`edge-local` with a programmed transport (TC-PROV-18's seam) so the report and the capture can
be checked without a model server. `TC-E2E-22`'s rung-4 arm then drives the same tool against
the real `LOCAL_INFERENCE_BASE_URL`; everything here is the rung-1 world it skips to.

The stand-in answers the `served_as` probe itself, then delegates every other request to
`tests.support.eng7_sample.FakeOpenRouter`, which already answers pages from the sample
transcripts and judges at the lowest band with low confidence (the TC-CONFORM-20 precedent).
Both speak the same chat-completions shape, so the real `LocalServerProvider` cannot tell the
difference.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aeh.prov import HttpResponse
from aeh.prov.live import _fields_from_wire

REPO = Path(__file__).resolve().parents[2]
SAMPLES = REPO / "docs" / "live-tests" / "sample-materials"
ROSTER = REPO / "docs" / "live-tests" / "config" / "eng7-roster.txt"

#: The two model blocks the stub answers to. `served_as` is what a local provider puts on the
#: wire (FR-PROV-47), so these are the exact names the probes must be accepted under.
READER_SERVED = "qwen3-vl:8b-smoke"
JUDGE_SERVED = "qwen3:4b-smoke"


def config(tmp_path: Path) -> Path:
    """An `edge-local` file with the template's placeholders filled in: one vision reader and
    one judge, decision engine off, no escalation — the shape the shipped file documents."""
    text = f"""\
HARNESS_PROFILE = "edge-local"
prompt_template_v = "judge-prompt/7"

[profiles.edge-local]
HARNESS_HARDWARE_PROFILE = "unified-large"
HARNESS_DECISION_ENGINE = "off"
orch_escalation_budget = 0
orch_random_arm_rate = 0

[profiles.edge-local.transcriber]
role = "transcriber"
provider = "local"
build_id = "/models/qwen3-vl-8b-instruct-q4.gguf@sha256:{'2' * 64}"
quantization = "q4_K_M"
served_as = "{READER_SERVED}"

[[profiles.edge-local.panel]]
role = "judge"
provider = "local"
build_id = "/models/qwen3-4b-instruct-q4.gguf@sha256:{'1' * 64}"
quantization = "q4_K_M"
served_as = "{JUDGE_SERVED}"
"""
    path = tmp_path / "live-test.edge-local.toml"
    path.write_text(text, encoding="utf-8")
    return path


def environment(monkeypatch: Any) -> None:
    """The clean terminal the smoke expects: no profile override, no fixture replay, no
    server address unless the case passes one."""
    for name in ("HARNESS_PROFILE", "HARNESS_FIXTURE_DIR", "HARNESS_HARDWARE_PROFILE",
                 "HARNESS_LOCAL_MAX_CONCURRENCY", "LOCAL_INFERENCE_BASE_URL",
                 "CONSOLE_BIND", "CONSOLE_PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HARNESS_DECISION_ENGINE", "off")


def sample_pages(scratch: Path, monkeypatch: Any) -> dict[tuple[str, int], str]:
    """The sample transcripts keyed the way the pipeline addresses a page: `(blob hash, 1)`."""
    from aeh.store import open_store
    from tests.support.eng7_sample import forget_sample_modules

    monkeypatch.syspath_prepend(str(SAMPLES))
    try:
        import build_sample_materials as sm
        import verify_sample_materials as v

        store = open_store(scratch)
        try:
            blobs = store.blobs()
            pages: dict[tuple[str, int], str] = {}
            paper = (SAMPLES / "pdf" / sm.ENGLISH_ID / "01-test-paper.pdf").read_bytes()
            pages[(blobs.put(paper), 1)] = v.assessment_transcript(sm.ENGLISH_ID)
            for sheet in sm.ENGLISH_SHEETS:
                data = (SAMPLES / "pdf" / sm.ENGLISH_ID / "answer-sheets"
                        / f"{sheet['stem']}.pdf").read_bytes()
                pages[(blobs.put(data), 1)] = v.sheet_transcript(sheet)
            return pages
        finally:
            store.close()
    finally:
        forget_sample_modules()


class LocalServerStub:
    """An OpenAI-compatible local server: answers the `served_as` probe, and delegates every
    other request to the sample stand-in (`FakeOpenRouter`)."""

    def __init__(self, pages, models: set[str]) -> None:
        from tests.support.eng7_sample import FakeOpenRouter

        self.fake = FakeOpenRouter(models)
        self.fake.pages.update(pages)
        self.probes: list[dict] = []
        #: Every request in arrival order, `(kind, model)`, so a caller can assert the probes
        #: all ran before the run's first page or judge request (FR-CONFORM-21's "before the
        #: run"). `kind` is `"probe"` or `"run"`.
        self.calls: list[tuple[str, str]] = []

    def send(self, request):  # noqa: ANN001
        body = json.loads(request.body)
        fields = dict(_fields_from_wire(body))
        if "probe" in fields:
            self.probes.append({"model": body["model"], "fields": fields})
            self.calls.append(("probe", body["model"]))
            return self._reply(body["model"], "ready")
        self.calls.append(("run", body["model"]))
        return self.fake.send(request)

    @staticmethod
    def _reply(model: str, content: str) -> HttpResponse:
        return HttpResponse(200, {}, json.dumps({
            "model": model,
            "choices": [{"finish_reason": "stop", "message": {"content": content}}],
            "usage": {"prompt_tokens": 4, "completion_tokens": 1},
        }).encode("utf-8"))


def panel_bands() -> dict[str, dict[str, str]]:
    """A recorded panel run's bands, keyed by the roster's internal refs, varied across the
    declared bands. The local run answers the lowest band for every line, so the panel's
    spread is what makes κ and ordinal α measurable rather than degenerate."""
    return {
        "E7-001": {"C_Q1_aspect1": "present", "C_Q1_aspect2": "present",
                   "C_Q2": "Full", "C_Q3": "Evidenced"},
        "E7-002": {"C_Q1_aspect1": "present", "C_Q1_aspect2": "absent",
                   "C_Q2": "Adequate", "C_Q3": "Change"},
        "E7-003": {"C_Q1_aspect1": "absent", "C_Q1_aspect2": "present",
                   "C_Q2": "Limited", "C_Q3": "Retell"},
        "E7-004": {"C_Q1_aspect1": "absent", "C_Q1_aspect2": "absent",
                   "C_Q2": "None", "C_Q3": "None"},
    }


def roster_rows() -> list[tuple[str, str]]:
    """`(full_name, student_ref)` for the sample class, in roster order."""
    lines = ROSTER.read_text(encoding="utf-8").splitlines()[1:]
    return [tuple(line.split(",", 1)) for line in lines if line.strip()]  # type: ignore[misc]


def roster_name(student_ref: str) -> str:
    return next(name for name, ref in roster_rows() if ref == student_ref)


def run(tmp_path: Path, monkeypatch: Any, **kwargs: Any):
    """Drive the whole smoke against the stand-in. Returns `(result, report, stub)`."""
    from aeh.conform.local_check import format_report, run_local_check

    environment(monkeypatch)
    stub = LocalServerStub(sample_pages(tmp_path / "hashes", monkeypatch),
                           {READER_SERVED, JUDGE_SERVED})
    result = run_local_check(
        data_dir=tmp_path / "check", config_path=config(tmp_path),
        base_url="http://127.0.0.1:8080/v1", transport=stub, **kwargs)
    return result, format_report(result), stub
