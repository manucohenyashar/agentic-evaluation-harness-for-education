"""The markers the transcript uses (regions, struck text, untrusted content)."""

from __future__ import annotations


#: The region-marker protocol the pinned prompt asks the model to emit: page content
#: wrapped in HTML comments the parser owns. Declared here, version-pinned with the
#: prompt — the parser and the prompt move together or not at all.
REGION_OPEN = "<!-- region:"


REGION_CLOSE = "<!-- /region -->"


STRUCK_OPEN = "<s>"


STRUCK_CLOSE = "</s>"


#: The escalation fence (`FR-INGEST-35` at `_v4_escalate`'s prompt-assembly site):
#: the markers the instruction names as the untrusted block's boundary, byte-exact —
#: the template that extracts the block splits on this exact string, so the fence
#: writer (`_fence_untrusted_content`) guarantees it: the content can never carry
#: the closing marker (issue #224).
UNTRUSTED_OPEN = "<untrusted_student_content>"


UNTRUSTED_CLOSE = "</untrusted_student_content>"


#: The supersession note the pinned prompt asks the model to write before the
#: correcting content: the region it names (or the immediately preceding one) is
#: the earlier version, and BOTH stay (`FR-INGEST-12`).
SUPERSEDED_PREFIX = "~~superseded-by"


#: The marker between pages in the canonical Markdown: assembly joins page transcripts with
#: it, blank lines either side, so page N of a document is the Nth piece between markers.
#: A reader that names a page (M-SETUP's clean-copy check, FR-SETUP-21) splits on it.
PAGE_BREAK = "<!-- page break -->"


#: The transcription instruction now lives in `docs/prompts/ocr-grading-prompt.md` and is read
#: through `aeh.ocr_prompts` at the start of each logical operation (`FR-INGEST-45`). The
#: region-marker protocol above is its parser side and moves only with it.
