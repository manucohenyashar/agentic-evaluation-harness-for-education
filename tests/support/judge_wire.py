"""Reading a judge request off the wire, in either prompt contract, for stand-in transports.

The shipped live configs run `judge-prompt/7` (prompts from `docs/grading`), while recorded and
fixture worlds keep their earlier versions. Stand-in OpenRouter transports answer both:

- before `/7`: the judge request carries `criterion` (`criterion_id: ...`), `bands`
  (`- name: descriptor` lines), `evidence_rules` and `submission`;
- `/7`: it carries `system`, `grading_request` (with a `Bands` section of `name: descriptor`
  lines) and `student_answer`. The criterion's id is not in the prompt, so it is resolved from
  the band lines against a package spec's declared bands.

Both reply formats carry `band` and `self_confidence`, so a wrapper that sets those two keys on
a stand-in's reply works for either.
"""

from __future__ import annotations

import json
import re
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
ENG7_SPEC = REPO_ROOT / "docs" / "live-tests" / "config" / "eng7-read-01.package.toml"


def is_judge_request(fields: dict) -> bool:
    return "evidence_rules" in fields or "grading_request" in fields


def is_docs_request(fields: dict) -> bool:
    return "grading_request" in fields


def band_lines(fields: dict) -> list[str]:
    """The request's band lines, `name: descriptor` (or `name`), lowest first."""
    if is_docs_request(fields):
        match = re.search(r"(?:^|\n)Bands\n(.*?)(?:\n\n|$)", fields["grading_request"], re.S)
        return match.group(1).splitlines() if match else []
    return [line[2:] for line in fields.get("bands", "").splitlines() if line.startswith("- ")]


def band_names(fields: dict) -> tuple[str, ...]:
    return tuple(line.split(":", 1)[0].strip() for line in band_lines(fields))


def bands_text(fields: dict) -> str:
    """The band block as text, for rules that look for a clause in a descriptor."""
    return fields.get("bands", "") if not is_docs_request(fields) else "\n".join(band_lines(fields))


def submission_text(fields: dict) -> str:
    """The fenced student block."""
    return fields.get("student_answer", "") if is_docs_request(fields) else fields.get("submission", "")


@lru_cache(maxsize=None)
def _spec_bands(spec: str) -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    data = tomllib.loads(Path(spec).read_text(encoding="utf-8"))
    out = []
    for criterion in data.get("criterion", ()):
        bands = tuple((str(b["name"]), str(b.get("descriptor", "") or ""))
                      for b in criterion.get("bands", ()) or ())
        if bands:
            out.append((str(criterion["id"]), bands))
    return tuple(out)


def criterion_id(fields: dict, spec: Path = ENG7_SPEC) -> str | None:
    """The criterion a judge request is about: read from the prompt before `/7`, resolved from
    its band lines against `spec` on `/7` (a criterion matches when its band names are the
    request's, in order, and each declared descriptor starts the request's descriptor — a
    descriptor may have been broadened since). None when no single criterion matches."""
    if not is_docs_request(fields):
        match = re.search(r"criterion_id: (\S+)", fields.get("criterion", ""))
        return match.group(1) if match else None
    lines = band_lines(fields)
    parsed = [(line.split(":", 1)[0].strip(), line.split(":", 1)[1].strip() if ":" in line else "")
              for line in lines]
    matches = []
    for cid, bands in _spec_bands(str(spec)):
        if len(bands) != len(parsed):
            continue
        if all(name == got_name and got_desc.startswith(desc)
               for (name, desc), (got_name, got_desc) in zip(bands, parsed)):
            matches.append(cid)
    return matches[0] if len(matches) == 1 else None


def lowest_band_reply(fields: dict, confidence: float = 0.1) -> str:
    """A reply placing the work at the lowest band with low confidence and no evidence, in the
    request's own contract."""
    names = band_names(fields) or ("none",)
    if is_docs_request(fields):
        return json.dumps({"conditions": [], "band": names[0], "runner_up_band": None,
                           "review_reasons": [], "self_confidence": confidence})
    return json.dumps({  # the pinned field order (FR-JUDGE-09)
        "cited_spans": [],
        "evidence_assessment": "No evidence span was extracted for this criterion.",
        "evidence_sufficient": False, "band": names[0], "self_confidence": confidence})


def set_band(content_text: str, band: str, confidence: Any = None) -> str:
    """A reply with its band (and optionally its confidence) replaced, in either contract."""
    content = json.loads(content_text)
    content["band"] = band
    if confidence is not None:
        content["self_confidence"] = confidence
    return json.dumps(content)
