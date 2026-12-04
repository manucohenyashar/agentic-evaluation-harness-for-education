"""TS-172 — the intake blank-proof provider clause suite (CT-INGEST-24/25/26).

Cases `TC-LIVE-INGEST-C-24`, `-C-25` and `-C-26` of test plan §4.8.1.4 (issue #970),
written from the detailed-design §4.8.3 interface:

* `answer_facts(submission_id, source_revision, package_version_id) -> ordered AnswerFact[]`
  carries question and optional subpart, source digest/region references, one of
  `answered | confirmed_blank | indeterminate`, the evidence-rule version and a reason
  for indeterminate (CT-INGEST-24);
* a matched, complete, readable proved-empty MCQ satisfies V2 without choosing an
  option, and never skips V3/V4 (CT-INGEST-25);
* missing, failed, uncertain or revision-mismatched evidence never authorizes a blank
  score (CT-INGEST-26, NFR-INGEST-09).

**Fixture B, instantiated here** (test plan §4.8.1.2): the clauses are about the
*facts* and the gates over a form, not pagination, so this suite builds the smallest
identified form that exercises them rather than the full versioned two-page recipe:
a synthetic class roster, a clean test paper registered as an assessment whose located
answer areas are the package's questions, and student sheets whose answer-area OCR is
identical between the "truly empty" and "physically written" variants. The physical
ground truth lives in the images, never in the parser's transcript: the clean sheet
raster is byte-identical to the form's, while the written sheet adds ink inside one
answer area and says exactly the same empty words. That is the pairing the plan calls
for, and it makes an empty OCR string demonstrably insufficient on its own. (The
multi-page, continuation, retracted-mark and checklist variants belong to the
functional families TC-LIVE-INGEST-01/02, not to this provider clause suite.)

**Isolation.** Rung 2–3 (the plan's rows): real Tier C SQLite, a real blob directory, a real registered
form and a real local pixel check (`aeh.ingest.area_check`). The sanitiser, rasteriser
and model are the same scripted seams every `M-INGEST` contract suite uses — the
clauses under test read stored rows and page pictures, not a provider.

**Markers.** The issue body says `Written ahead of implementation: yes`, but the
interface it names has landed (#988 `answer_facts`, #989 verified-empty V2 admission,
#994 the frozen manifest). Per the repo's stale-flag precedent (`tests/contract/ingest/
_doubles.py`, `tests/integration/ingest/test_ingest_validation_ladder.py`) these cases
run green against the shipped surface and carry no `writtenahead` marker: a marker
keyed on a landed symbol would violate the registry invariant in
`tests/unit/harness/test_harness.py` and sit a P0 case outside the gate forever.
"""

from __future__ import annotations

import io

import pytest

from aeh.conf import ModelRef
from aeh.ingest import (
    Ingestor,
    PageImage,
    PdfSanitizer,
    ResidencySlot,
    SanitizeResult,
    answer_facts,
)
from aeh.pkg import PackageCatalog, PackageDraft
from aeh.prov import Completion, SamplingParams
from aeh.store import open_store

pytestmark = pytest.mark.contract

PACKAGE_ID = "pkg-blank-proof"
COHORT = "c-blank-proof"
STUDENT = "amara-o"
#: A second listed student, so the C-26 bad arm differs only in the raster, not identity.
SECOND_STUDENT = "bao-w"
PAGE = (1000, 1400)

#: The located answer areas of the one-page identified form, in page pixels,
#: `(x, y, width, height)` — the form's printed furniture and the student's crop
#: agree on these, which is what "positively located on the pinned revision" means.
AREAS = {
    "Q1": (80, 180, 320, 120),
    "Q2": (80, 380, 640, 240),
    "Q3": (80, 700, 640, 240),
}

#: The plan's `B` fixture: Q1 a two-choice MCQ, Q2/Q3 explicit open areas.
BLANK_KINDS = ("mcq", "open", "open")

#: The clipped-area variant: Q2's right edge is 10 px inside the page, so a sheet whose
#: print is shifted 10 px right carries the whole area past the sheet's right edge while
#: the form itself stays entirely in frame. This reaches `area_check`'s AREA_CLIPPED
#: branch — a page-size crop would only reach PAGE_SIZE_MISMATCH.
CLIPPED_AREAS = {"Q1": AREAS["Q1"], "Q2": (700, 380, 290, 240)}


# --- the physical fixture --------------------------------------------------------------------


def page_png(*, ink: tuple[int, int, int, int] | None = None,
             size: tuple[int, int] = PAGE,
             areas: dict[str, tuple[int, int, int, int]] | None = None) -> bytes:
    """A clean identified form page: white paper, a printed border and quarter ticks inside
    each answer area (so the local check can place every area on the sheet), plus optional
    physical writing in one box. The empty sheet is byte-identical to the form — the
    "identical empty OCR, one truly empty" half of fixture B."""
    from PIL import Image, ImageDraw

    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)
    for left, top, width, height in (areas or AREAS).values():
        draw.rectangle((left, top, left + width - 1, top + height - 1), outline=0, width=2)
        for qx in (left + width // 4, left + 3 * width // 4):
            for qy in (top + height // 4, top + 3 * height // 4):
                draw.rectangle((qx - 6, qy - 6, qx + 6, qy + 6), fill=0)
    if ink is not None:
        draw.line((ink[0], ink[1], ink[0] + ink[2], ink[1] + ink[3]), fill=0, width=6)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def shifted_png(dx: int = 10,
                areas: dict[str, tuple[int, int, int, int]] | None = None) -> bytes:
    """The same sheet page with its print shifted `dx` px right — a scan registered off the
    form. The right edge loses only blank paper, so the shift is findable (within the
    configured `max_shift_px`) while the near-edge answer area leaves the frame."""
    from PIL import Image

    with Image.open(io.BytesIO(page_png(areas=areas))) as source:
        shifted = Image.new("L", source.size, 255)
        shifted.paste(source, (dx, 0))
    buffer = io.BytesIO()
    shifted.save(buffer, format="PNG")
    return buffer.getvalue()


# --- transcript builders ----------------------------------------------------------------------


def blank_region(question: str, area: tuple[int, int, int, int] | None,
                 *, kind: str = "transcribed_text", conf: str = "0.97") -> str:
    attributes = f"kind={kind} question_id={question} state=blank conf={conf}"
    if area is not None:
        attributes += " crop={},{},{},{}".format(*area)
    return f"<!-- region: {attributes} -->\n<!-- /region -->"


def answered_region(question: str, body: str, *, conf: str = "0.97") -> str:
    return (f"<!-- region: kind=transcribed_text question_id={question} "
            f"state=present conf={conf} -->\n{body}\n<!-- /region -->")


def sheet_transcript(*regions: str, name: str | None = STUDENT,
                     printed: str = PACKAGE_ID) -> str:
    head = f"Assessment: {printed}\n"
    if name is not None:
        head += f"Student: {name}\n"
    return head + "\n".join(regions)


#: The printed prompt the answered fixture repeats. Printed words are the assessment's
#: vocabulary; repeating them in Q1 is what makes the whole-paper lexical signal a real
#: `match` rather than an artifact of the region markup's shared tokens.
FORM_PROMPT = "the water cycle moves by evaporation then rainfall"


def form_transcript(questions: tuple[str, ...] = tuple(AREAS),
                    areas: dict[str, tuple[int, int, int, int]] | None = None) -> str:
    """The clean test paper's transcript: the identified assessment, its printed prompt and
    one located, empty area per declared question — the form the student sheets are compared
    with."""
    boxes = areas or AREAS
    regions = [blank_region(question, boxes[question]) for question in questions]
    return f"Assessment: {PACKAGE_ID}\n{FORM_PROMPT}\n" + "\n".join(regions)


# --- the seams --------------------------------------------------------------------------------


def _model() -> ModelRef:
    return ModelRef(role="transcriber", provider="local",
                    build_id="vlm@sha256:cccc", quantization="q4", served_as="served-model")


class ThroughSanitizer(PdfSanitizer):
    def sanitize(self, pdf_bytes, *, strip=True, **kwargs):
        return SanitizeResult(pdf_bytes=pdf_bytes)


class ScriptedRasterizer:
    """One page per source blob, keyed by the blob's raw bytes; every call recorded."""

    def __init__(self) -> None:
        self.pages: dict[bytes, bytes] = {}
        self.calls: list[bytes] = []

    def rasterize(self, pdf_bytes: bytes, dpi: int) -> list[PageImage]:
        from PIL import Image  # noqa: PLC0415 -- the real decoder, so the reported size is true

        self.calls.append(bytes(pdf_bytes))
        png = self.pages[bytes(pdf_bytes)]
        with Image.open(io.BytesIO(png)) as image:
            width, height = image.size
        return [PageImage(page_no=1, png=png, width_px=width, height_px=height)]

    def crop(self, pdf_bytes: bytes, page_no: int, box, dpi: int) -> bytes:
        return b"crop"

    def text_layer(self, pdf_bytes: bytes, page_no: int) -> str:
        return ""


class ScriptedProvider:
    """Page transcripts keyed by (source blob hash, page); V4 escalations answered `match`
    (and never expected on these fixtures) while being recorded separately."""

    def __init__(self) -> None:
        self.texts: dict[tuple[str, int], str] = {}
        self.escalations: list[dict] = []

    def complete(self, prompt, model_ref, params) -> Completion:
        fields = dict(prompt.fields)
        if "page_no" in fields:
            key = (fields["source_blob_hash"], int(fields["page_no"]))
            text = self.texts[key]
        else:
            self.escalations.append(fields)
            text = "match"
        return Completion(text=text, tokens_in=1, tokens_out=1, latency_ms=1,
                          resolved_build=model_ref.build_id,
                          cached_prefix_tokens=0, cost=None)


class _World:
    """One store, cohort, roster, package and ingestor over them — the rung-2 world."""

    def __init__(self, tmp_data_dir, name: str, kinds: tuple[str, ...] = BLANK_KINDS) -> None:
        self.root = tmp_data_dir / f"ts172-{name}"
        self.store = open_store(self.root)
        self.blobs = self.store.blobs()
        self.handle = self.store.cohort(COHORT)
        with self.handle.transaction() as tx:
            tx.execute("INSERT OR IGNORE INTO cohort (cohort_id, consent_class, created_at) "
                       "VALUES (:c, 'synthetic', 'x')", c=COHORT)
            for student in (STUDENT, SECOND_STUDENT):
                tx.execute("INSERT INTO roster (cohort_id, student_ref) VALUES (:c, :r)",
                           c=COHORT, r=student)
        seed = self.store.package("pkg-ts172")
        with seed.transaction() as tx:
            tx.execute("INSERT INTO package (package_id, created_at) VALUES (:p, 'x')",
                       p=PACKAGE_ID)
        self.catalog = PackageCatalog(seed, package_id=PACKAGE_ID)
        self.version = self.catalog.create_version(None, PackageDraft(title="blank-proof"))
        for index, kind in enumerate(kinds, start=1):
            self.catalog.add_criterion(self.version, f"C{index}", question_id=f"Q{index}",
                                       kind=kind, max_points=4.0)
        self.catalog.set_mcq_options(self.version, "C1", [("A", "A"), ("B", "B")])
        self.rasterizer = ScriptedRasterizer()
        self.provider = ScriptedProvider()
        self.ingestor = Ingestor(
            self.handle, self.blobs, self.provider, _model(),
            SamplingParams(temperature=0.0), self.rasterizer,
            residency=ResidencySlot.for_policy(("transcriber",)),
            sanitizer=ThroughSanitizer(),
        )

    def put(self, png: bytes, transcript: str) -> str:
        content = f"ts172-blob-{len(self.rasterizer.pages)}-{transcript}".encode()
        source = self.blobs.put(content)
        self.rasterizer.pages[content] = png
        self.provider.texts[(source, 1)] = transcript
        return source

    def register_form(self, questions: tuple[str, ...] = tuple(AREAS),
                      areas: dict[str, tuple[int, int, int, int]] | None = None) -> str:
        source = self.put(page_png(areas=areas), form_transcript(questions, areas))
        return self.ingestor.ingest_document(
            [source], kind="assessment", package_version=self.version,
            package_catalog=self.catalog, filenames={source: "test-paper.png"})

    def submit(self, source: str, name: str = "scan-01.png"):
        return self.ingestor.ingest_submission(
            [source], cohort_id=COHORT, package_version=self.version,
            package_catalog=self.catalog, filenames={source: name})

    def facts(self, submission_id: str, revision: str, version: str | None = None,
              catalog: PackageCatalog | None = None):
        return answer_facts(self.handle, submission_id, revision,
                            version or self.version, package_catalog=catalog)

    def close(self) -> None:
        self.store.close()


# --- TC-LIVE-INGEST-C-24 ----------------------------------------------------------------------


def test_tc_live_ingest_c24_answer_facts_scope_state_and_pinned_revision(
        tmp_data_dir, monkeypatch):
    """`TC-LIVE-INGEST-C-24` (CT-INGEST-24, data, P0) — `answer_facts` distinguishes the three
    outcomes on one pinned revision and names the scope of each fact.

    Fixture B in one admitted paper: Q1 carries present answer text (`answered`), Q2 is a
    located, readable area proved empty (`confirmed_blank`), and Q3 is an area the reader did
    not locate (`indeterminate`, `area_not_located`). The three must not collapse — an empty
    OCR string alone makes Q2 and Q3 look alike, which is exactly the failure this clause
    exists to prevent. Every fact carries the asked submission, the immutable revision it was
    read from, and the package version, so a consumer can pin the fact it acted on.
    """
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = _World(tmp_data_dir, "c24", kinds=("open", "open", "open"))
    form_document = world.register_form()
    source = world.put(
        page_png(),
        sheet_transcript(
            answered_region("Q1", FORM_PROMPT + " and it repeats"),
            blank_region("Q2", AREAS["Q2"]),
            blank_region("Q3", None),
        ),
    )
    report = world.submit(source)

    assert report.gates == {"v0": "pass", "v1": "pass", "v2": "pass",
                            "v3": "pass", "v4": "match"}, (
        f"TC-LIVE-INGEST-C-24: the evidence fixture must be an admitted paper, got "
        f"{report.gates} / {report.ingest_status!r}.")
    assert report.ingest_status == "ok", (
        f"TC-LIVE-INGEST-C-24: the evidence fixture must be admitted, got "
        f"{report.ingest_status!r}.")

    facts = world.facts(report.submission_id, report.document_id)
    assert [fact.question_id for fact in facts] == ["Q1", "Q2", "Q3"], (
        "TC-LIVE-INGEST-C-24: `answer_facts` returns ordered facts in question order; a "
        f"consumer that indexes them must not get a reordered list — got "
        f"{[fact.question_id for fact in facts]!r}.")
    outcomes = {fact.question_id: (fact.state, fact.reason) for fact in facts}
    assert outcomes == {
        "Q1": ("answered", None),
        "Q2": ("confirmed_blank", None),
        "Q3": ("indeterminate", "area_not_located"),
    }, (
        "TC-LIVE-INGEST-C-24: `answer_facts` must distinguish answered, confirmed_blank "
        f"and indeterminate per question — got {outcomes!r}. An empty OCR string is not "
        "enough to call an answer blank, and a blank is not an indeterminate.")

    for fact in facts:
        assert fact.submission_id == report.submission_id, (
            "TC-LIVE-INGEST-C-24: a fact must name the submission it is about.")
        assert fact.source_revision == report.document_id, (
            "TC-LIVE-INGEST-C-24: a fact must carry the immutable source revision it was "
            f"read from, got {fact.source_revision!r} for {fact.question_id!r}.")
        assert fact.package_version_id == world.version, (
            "TC-LIVE-INGEST-C-24: a fact must carry the package version it was established "
            "under.")
        # The package declares no explicitly mapped subparts today: a fact covers the whole
        # question, and `subpart` is the field a later mapping uses — never silently the
        # question id.
        assert fact.subpart is None, (
            "TC-LIVE-INGEST-C-24: an unmapped answer covers the whole question; its subpart "
            f"is None, got {fact.subpart!r}.")
        assert fact.source_digest, (
            "TC-LIVE-INGEST-C-24: each fact pins the digest of the source evidence.")
        assert fact.evidence_rule_version.startswith("blank-evidence/"), (
            "TC-LIVE-INGEST-C-24: each fact carries the evidence-rule version it was "
            f"established under, got {fact.evidence_rule_version!r}.")
    assert len({fact.evidence_rule_version for fact in facts}) == 1, (
        "TC-LIVE-INGEST-C-24: one intake reads every answer under one evidence rule; the "
        "facts must not mix rule versions.")

    confirmed = next(fact for fact in facts if fact.question_id == "Q2")
    assert confirmed.region_ids and confirmed.areas, (
        "TC-LIVE-INGEST-C-24: a confirmed blank must name the located regions and areas "
        "that proved it — evidence, not an empty string.")
    assert all(area.box and area.raster_hash for area in confirmed.areas), (
        "TC-LIVE-INGEST-C-24: the confirmed blank's area evidence must pin its box and the "
        "page picture compared.")

    # The same question read under a different package version is not the recorded fact:
    # the pinned one still answers as recorded, the new read is indeterminate. This is the
    # revision/version half of the clause — never substitute a fact recorded for another.
    under_another_version = world.facts(report.submission_id, report.document_id,
                                        version="pkg-blank-proof-v9")
    assert {fact.state for fact in under_another_version} == {"indeterminate"}, (
        "TC-LIVE-INGEST-C-24: a fact recorded under one package version must not be "
        "returned as evidence for another — the read answers indeterminate.")
    assert {fact.reason for fact in under_another_version} == {"package_version_mismatch"}, (
        "TC-LIVE-INGEST-C-24: the substitute refused must name its reason, got "
        f"{[(fact.state, fact.reason) for fact in under_another_version]!r}.")

    # The form the sheet was compared with is not mistaken for the sheet's revision. The
    # gateway door binds the package at construction, so the questions are named.
    other_paper = world.ingestor.answer_facts(
        report.submission_id, form_document, world.version)
    assert {fact.reason for fact in other_paper} == {"revision_mismatch"}, (
        "TC-LIVE-INGEST-C-24: a fact is pinned to the paper it describes; asking for "
        "another paper's revision must not return this paper's evidence.")
    world.close()


# --- TC-LIVE-INGEST-C-25 ----------------------------------------------------------------------


def test_tc_live_ingest_c25_blank_mcq_passes_v2_without_skipping_v3_v4(
        tmp_data_dir, monkeypatch):
    """`TC-LIVE-INGEST-C-25` (CT-INGEST-25, behaviour, P0) — a clean proved-empty MCQ is
    admitted through V2 with no chosen option, while the same blank under a wrong test or an
    unmatched roster still halts.

    The control sheet answers nothing: Q1 is an empty choice area (no `selection=`), Q2 an
    empty open area, and both are proved empty by the form comparison. V2 must not demand a
    resolved tick, but the blank must not be a master key either: wrong assessment identity
    still fails V4 and a name absent from the roster still fails V3, with the blank present
    in both arms.
    """
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    world = _World(tmp_data_dir, "c25", kinds=("mcq", "open"))
    world.register_form(("Q1", "Q2"))
    clean_regions = (
        blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
        blank_region("Q2", AREAS["Q2"]),
    )

    # Control: the matched, complete, readable blank.
    clean = world.put(page_png(), sheet_transcript(*clean_regions))
    admitted = world.submit(clean)
    assert admitted.gates == {"v0": "pass", "v1": "pass", "v2": "pass",
                              "v3": "pass", "v4": "match"}, (
        "TC-LIVE-INGEST-C-25: a clean proved-empty MCQ must pass V2 (and every other gate) "
        f"without a chosen option — got {admitted.gates} / {admitted.ingest_status!r}.")
    assert admitted.detail.get("blank_marks_admitted") == 1, (
        "TC-LIVE-INGEST-C-25: V2 admitted the empty choice area on the strength of the "
        "proof; the report must say so, got "
        f"{admitted.detail.get('blank_marks_admitted')!r}.")
    clean_facts = world.facts(admitted.submission_id, admitted.document_id)
    assert {fact.state for fact in clean_facts} == {"confirmed_blank"}, (
        "TC-LIVE-INGEST-C-25: an admitted blank records confirmed_blank facts, got "
        f"{[(f.question_id, f.state, f.reason) for f in clean_facts]!r}.")

    # Wrong test: identical blank and images, a different printed assessment name.
    wrong_test = world.put(
        page_png(), sheet_transcript(*clean_regions, printed="A different examination"))
    wrong_report = world.submit(wrong_test)
    assert wrong_report.gates["v4"] != "match" and wrong_report.ingest_status != "ok", (
        "TC-LIVE-INGEST-C-25: a blank paper that names another assessment must still halt "
        f"at V4 — got {wrong_report.gates} / {wrong_report.ingest_status!r}.")
    wrong_facts = world.facts(wrong_report.submission_id, wrong_report.document_id)
    assert {fact.state for fact in wrong_facts} == {"indeterminate"}, (
        "TC-LIVE-INGEST-C-25: a paper that failed a gate records no confirmed blank — "
        f"got {[(f.question_id, f.state, f.reason) for f in wrong_facts]!r}.")

    # Unmatched roster: identical blank and images, a name the class does not hold.
    # (The file name differs only so the store never sees the same sheet twice.)
    unknown = world.put(
        page_png(), sheet_transcript(*clean_regions, name="unlisted-student"))
    unmatched = world.submit(unknown, name="scan-02.png")
    assert unmatched.gates["v3"] != "pass" and unmatched.ingest_status != "ok", (
        "TC-LIVE-INGEST-C-25: a blank must not bypass the identity gate — got "
        f"{unmatched.gates} / {unmatched.ingest_status!r}.")
    unmatched_facts = world.facts(unmatched.submission_id, unmatched.document_id)
    assert {fact.state for fact in unmatched_facts} == {"indeterminate"}, (
        "TC-LIVE-INGEST-C-25: an unmatched paper records no confirmed blank, got "
        f"{[(f.question_id, f.state, f.reason) for f in unmatched_facts]!r}.")
    world.close()


# --- TC-LIVE-INGEST-C-26 ----------------------------------------------------------------------


@pytest.mark.parametrize("arm", ["written", "clipped", "replaced"])
def test_tc_live_ingest_c26_stale_or_unreadable_evidence_never_authorizes_blank(
        tmp_data_dir, monkeypatch, arm):
    """`TC-LIVE-INGEST-C-26` (CT-INGEST-26, security, P0) — the same empty OCR must not
    authorize a blank when the evidence is physically written, unreadable (clipped) or
    replaced.

    The `written` and `clipped` arms each establish a clean control with the same
    answer-area OCR in the same world, then submit the damaged raster — ink inside an
    answer area, and a page registered 10 px off the form so a near-edge answer area
    leaves the sheet (`area_check`'s AREA_CLIPPED branch) — under a different listed
    student, so the only variable is the evidence the local check can vouch for. The
    `replaced` arm first establishes a confirmed blank on revision A, then writes revision
    B; reading B must answer indeterminate, and reading A must still return the pinned fact
    unchanged (NFR-INGEST-09).
    """
    monkeypatch.setenv("HARNESS_INGEST_BLANK_RULE", "1")
    areas = CLIPPED_AREAS if arm == "clipped" else AREAS
    world = _World(tmp_data_dir, f"c26-{arm}", kinds=("mcq", "open"))
    world.register_form(("Q1", "Q2"), areas=areas)

    if arm == "replaced":
        source = world.put(
            page_png(),
            sheet_transcript(
                blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
                blank_region("Q2", AREAS["Q2"]),
            ),
        )
        report = world.submit(source)
        assert report.gates["v4"] == "match", (
            "TC-LIVE-INGEST-C-26 (replaced): the control revision must first be admitted.")
        pinned = world.facts(report.submission_id, report.document_id)
        assert {fact.state for fact in pinned} == {"confirmed_blank"}

        replacement_source = world.put(page_png(), sheet_transcript(
            blank_region("Q1", AREAS["Q1"], kind="selection_mark"),
            blank_region("Q2", AREAS["Q2"])))
        from aeh.ingest import PageReplacement

        revision = world.ingestor.revise_document(
            report.document_id,
            [PageReplacement(page_no=1, blob_hash=replacement_source)],
        )
        assert revision != report.document_id, (
            "TC-LIVE-INGEST-C-26 (replaced): a correction is a new immutable revision.")
        replacement_facts = world.facts(report.submission_id, revision)
        assert {fact.state for fact in replacement_facts} == {"indeterminate"}, (
            "TC-LIVE-INGEST-C-26 (replaced): a revision written without a new gate run "
            "records no evidence — reading it must answer indeterminate, got "
            f"{[(f.question_id, f.state, f.reason) for f in replacement_facts]!r}.")
        unchanged = world.facts(report.submission_id, report.document_id)
        assert unchanged == pinned, (
            "TC-LIVE-INGEST-C-26 (replaced): replacing the paper must not change an already "
            "pinned fact in place (NFR-INGEST-09).")
        rows = world.handle.query(
            "SELECT state FROM answer_fact WHERE document_id = :d", d=report.document_id)
        assert {row["state"] for row in rows} == {"confirmed_blank"}, (
            "TC-LIVE-INGEST-C-26 (replaced): the original revision's stored facts are "
            "untouched by the replacement.")
        world.close()
        return

    # The answer-area OCR is one constant for both submissions: the clean control and the
    # damaged sheet carry exactly the same empty words, so only the page picture differs.
    empty_regions = (
        blank_region("Q1", areas["Q1"], kind="selection_mark"),
        blank_region("Q2", areas["Q2"]),
    )
    control_source = world.put(page_png(areas=areas), sheet_transcript(*empty_regions))
    control = world.submit(control_source, name="control.png")
    control_facts = world.facts(control.submission_id, control.document_id)
    assert {fact.state for fact in control_facts} == {"confirmed_blank"}, (
        f"TC-LIVE-INGEST-C-26 ({arm}): the control with the same empty OCR and an unmarked "
        "page must be a confirmed blank — without it the arm proves nothing about evidence.")

    png = (page_png(ink=(120, 430, 300, 120), areas=areas) if arm == "written"
           else shifted_png(areas=areas))
    source = world.put(png, sheet_transcript(*empty_regions, name=SECOND_STUDENT))
    report = world.submit(source, name="scan-02.png")
    assert report.ingest_status != "ok", (
        f"TC-LIVE-INGEST-C-26 ({arm}): a blank-looking sheet whose evidence proves nothing "
        f"must not be admitted — got {report.ingest_status!r} / {report.gates}.")
    facts = world.facts(report.submission_id, report.document_id)
    assert {fact.state for fact in facts} == {"indeterminate"}, (
        f"TC-LIVE-INGEST-C-26 ({arm}): empty OCR over {arm} evidence must not authorize a "
        f"blank, got {[(f.question_id, f.state, f.reason) for f in facts]!r}.")
    assert all(fact.reason for fact in facts), (
        f"TC-LIVE-INGEST-C-26 ({arm}): every refused zero names why it was refused.")
    stored = world.handle.query(
        "SELECT state FROM answer_fact WHERE document_id = :d", d=report.document_id)
    assert "confirmed_blank" not in {row["state"] for row in stored}, (
        f"TC-LIVE-INGEST-C-26 ({arm}): no stored fact for the paper may claim blank.")
    world.close()
