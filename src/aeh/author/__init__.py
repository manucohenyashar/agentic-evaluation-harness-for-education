"""M-AUTHOR: the package-authoring workflow (design delta §3.1, `docs/design/package_authoring_design_delta.md`).

A teacher's PDFs in; a draft package spec (`<package>.package.draft.toml`) and an authoring
report (`<package>.authoring-report.md`) out — best-effort, with every field the documents
do not determine left as a named `<<PLACEHOLDER: ...>>` sentinel for the review walk. No
store, no published version: the draft's lifecycle is files only (ADR-43), and `aeh package
build --spec` is the downstream consumer.

The workflow runs headless from code (seam 1), makes every model call through `M-PROV`
(seam 2), reads its environment knobs per invocation (seam 3:
`HARNESS_AUTHOR_ATTEMPTS`, `HARNESS_AUTHOR_TIMEOUT_S`, `HARNESS_AUTHOR_TRANSCRIBE`,
`HARNESS_AUTHOR_DOC_MAX_BYTES`), and surfaces what each step did next to the status — in
the report and in `DraftResult` (seam 4).

Story: #690 (TS-155). Review is #696's; the CLI registration is #695's; the console census
is #700's; retry/recreate/answer carry-over landed with #697 (`carryover.py`); document
intake — the one normalization step into `NormalizedDocument` — landed with #754
(`intake.py`).
"""

from __future__ import annotations

from aeh.conf import ConfigurationError, ModelRef  # re-exports the chain vocabulary
from aeh.prov import InferenceProvider

from .descriptors import AUTHOR_EVALUATIVE_TERMS, descriptor_note, \
    descriptor_item_id, is_placeholder, open_descriptors
from .errors import AuthoringCancelled, AuthoringInputError, DocumentRefusedError, \
    OverwriteRefusedError, RubricGenerationError
from .edit import EDIT_OPERATIONS, EditChange, EditOutcome, apply_structured_edit, \
    approval_of, content_digest, with_approval_marker
from .extraction import AUTHOR_TRANSCRIBE_TEMPLATE_V, AuthoringDocument, PageText, \
    TRANSCRIBE_MIN_TEXT_LAYER_CHARS
from .grades import AUTHOR_GRADES_TEMPLATE_V
from .intake import check_document, document_text, log_intake, normalize_document, \
    normalize_documents, normalized_from_authoring
from .preview import inspect_source
from .preview_types import (
    PreviewBlock,
    PreviewBlockKind,
    PreviewCell,
    PreviewPage,
    PreviewStats,
    PreviewWarning,
    PreviewWarningCode,
    RasterCause,
    RasterError,
    RasterLimitClass,
    RasterPage,
    RasterRepresentation,
    SourceDisposition,
    SourceLimitClass,
    SourcePreview,
    SourceReasonCode,
    UnsupportedConstruct,
)
from .progress import commit_artifacts, remove_artifacts
from .rendition import render_source_page
from .inventory import AUTHOR_INVENTORY_TEMPLATE_V, slugify_package_id
from .rubric import AUTHOR_RUBRIC_TEMPLATE_V
from .rubric_generation import AUTHOR_RUBRIC_GENERATION_TEMPLATE_V, \
    GENERATED_RUBRIC_NAME, generated_rubric_filename
from .rubric_types import question_rubric_type
from .questions import GapQuestion, check_gap_answer, gap_question, missing_points
from .review import run_review
from .service import PROMPT_VERSIONS, AuthoringService, authoring_service
from .settings import (
    ATTEMPTS_ENV,
    DEFAULT_ATTEMPTS,
    DEFAULT_DOC_MAX_BYTES,
    DEFAULT_TIMEOUT_S,
    DEFAULT_TRANSCRIBE,
    DOC_MAX_BYTES_ENV,
    DOCX_RENDERER_ENV,
    EVALUATIVE_TERMS_ENV,
    PREVIEW_MAX_DECOMPRESSED_BYTES_ENV,
    PREVIEW_MAX_ELEMENTS_ENV,
    PREVIEW_MAX_PAGES_ENV,
    PREVIEW_MAX_SECONDS_ENV,
    RENDITION_DPI_ENV,
    RENDITION_MAX_CONCURRENT_ENV,
    RENDITION_MAX_IMAGE_PIXELS_ENV,
    RENDITION_MAX_MEMORY_BYTES_ENV,
    RENDITION_MAX_RASTER_PIXELS_ENV,
    RENDITION_START_SECONDS_ENV,
    TIMEOUT_ENV,
    TRANSCRIBE_ENV,
    AuthoringSettings,
    SourceLimits,
)
from .types import (
    AuthoringCancel,
    AuthoringObserver,
    AuthoringProgress,
    AuthoringStage,
    Block,
    BlockKind,
    DraftResult,
    IntakeStats,
    IntakeWarning,
    IntakeWarningCode,
    ItemStatus,
    NormalizedDocument,
    ReviewAnswer,
    ReviewResult,
    SourceFormat,
    StepId,
    StepOutcome,
)
from .validation import DraftIssue, validate_draft

__all__ = [
    # the §3.1 surface (the names the tests construct through)
    "AuthoringService",
    "authoring_service",
    "validate_draft",
    "DraftResult",
    "ReviewResult",
    "ReviewAnswer",
    "DraftIssue",
    "StepOutcome",
    "ItemStatus",
    "AuthoringSettings",
    # the console-drivable run surface (FR-AUTHOR-29/30): the progress record the
    # observer receives, the observer/cancel callables, and the boundary error
    "AuthoringProgress",
    "AuthoringStage",
    "AuthoringObserver",
    "AuthoringCancel",
    "AuthoringCancelled",
    # the §3.1 data-structure aliases
    "StepId",
    # the module's own errors
    "AuthoringInputError",
    "OverwriteRefusedError",
    "RubricGenerationError",
    # the intake tier (FR-AUTHOR-24…28, #754): the representation and the step that
    # produces it
    "NormalizedDocument",
    "Block",
    "IntakeWarning",
    "IntakeStats",
    "SourceFormat",
    "BlockKind",
    "IntakeWarningCode",
    "DocumentRefusedError",
    "normalize_document",
    "normalize_documents",
    "check_document",
    "document_text",
    "normalized_from_authoring",
    "log_intake",
    # the structured source preview (FR-AUTHOR-35/36/39): the read that says what a source
    # holds and whether it can be used, and the typed data it answers in
    "inspect_source",
    "SourceLimits",
    "SourcePreview",
    "SourceDisposition",
    "SourceReasonCode",
    "SourceLimitClass",
    "PreviewBlock",
    "PreviewBlockKind",
    "PreviewCell",
    "PreviewPage",
    "PreviewStats",
    "PreviewWarning",
    "PreviewWarningCode",
    "UnsupportedConstruct",
    # one page of a source as a picture, on request (FR-AUTHOR-37/38)
    "render_source_page",
    "RasterCause",
    "RasterError",
    "RasterLimitClass",
    "RasterPage",
    "RasterRepresentation",
    # the knob vocabulary (seam 3)
    "DOCX_RENDERER_ENV",
    "RENDITION_MAX_RASTER_PIXELS_ENV",
    "RENDITION_MAX_IMAGE_PIXELS_ENV",
    "RENDITION_MAX_MEMORY_BYTES_ENV",
    "RENDITION_MAX_CONCURRENT_ENV",
    "RENDITION_DPI_ENV",
    "RENDITION_START_SECONDS_ENV",
    "PREVIEW_MAX_DECOMPRESSED_BYTES_ENV",
    "PREVIEW_MAX_PAGES_ENV",
    "PREVIEW_MAX_ELEMENTS_ENV",
    "PREVIEW_MAX_SECONDS_ENV",
    "ATTEMPTS_ENV",
    "TIMEOUT_ENV",
    "TRANSCRIBE_ENV",
    "DOC_MAX_BYTES_ENV",
    "DEFAULT_ATTEMPTS",
    "DEFAULT_TIMEOUT_S",
    "DEFAULT_TRANSCRIBE",
    "DEFAULT_DOC_MAX_BYTES",
    # the versioned prompts (FR-AUTHOR-20) — a bump invalidates the affected recordings
    "AUTHOR_INVENTORY_TEMPLATE_V",
    "AUTHOR_RUBRIC_TEMPLATE_V",
    "AUTHOR_GRADES_TEMPLATE_V",
    "AUTHOR_RUBRIC_GENERATION_TEMPLATE_V",
    "GENERATED_RUBRIC_NAME",
    "generated_rubric_filename",
    # the rubric type a built question is marked with, by its one name (FR-AUTHOR-43)
    "question_rubric_type",
    "AUTHOR_TRANSCRIBE_TEMPLATE_V",
    "TRANSCRIBE_MIN_TEXT_LAYER_CHARS",
    "PROMPT_VERSIONS",
    # the draft's structured edit path (FR-CONSOLE-56, #760): the editor's operation
    # vocabulary, the validate-and-persist entry point, and the approval marker's read
    # and write sides (the approve gate's idempotency record rides the draft file)
    "EDIT_OPERATIONS",
    "EditChange",
    "EditOutcome",
    "apply_structured_edit",
    "approval_of",
    "content_digest",
    "with_approval_marker",
    # the review walk and the atomic artifact committer the console's synchronous draft
    # actions drive (`FR-CONSOLE-55/62`, #760): re-exported here so a caller drives the
    # library through its one public surface
    "run_review",
    "commit_artifacts",
    "remove_artifacts",
    # the missing pieces as plain questions (FR-AUTHOR-31/32): the teacher fields derived
    # from a gap's item id and the draft, and the server's answer check (CT-AUTHOR-27)
    "GapQuestion",
    "gap_question",
    "check_gap_answer",
    "missing_points",
    # every judged band says what earns it (FR-AUTHOR-33/34): the approval gate's list of
    # bands still lacking a descriptor, and the review screen's descriptor lint
    "AUTHOR_EVALUATIVE_TERMS",
    "EVALUATIVE_TERMS_ENV",
    "descriptor_note",
    "is_placeholder",
    "open_descriptors",
    "descriptor_item_id",
    # the package-id slug rule (FR-AUTHOR-29): the from-scratch start names a draft with
    # the same rule the fallback id uses, re-exported so the console drives it through
    # this one surface
    "slugify_package_id",
    # the extraction records (the report's Documents section speaks in these)
    "AuthoringDocument",
    "PageText",
    # the chain vocabulary, re-exported for callers assembling a service
    "ModelRef",
    "InferenceProvider",
    "ConfigurationError",
]