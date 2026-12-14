#!/usr/bin/env python3
"""Start the live-test console from this checkout, not an installed snapshot."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
CONFIG = ROOT / "docs/live-tests/config/live-test.dev-ci.toml"


def openrouter_key(path: Path) -> str:
    """Load only the named credential from a local file; never execute or print it."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as error:
        raise ValueError("The local OpenRouter credential file could not be read.") from error
    entries = [match.group(1) for line in lines if (match := re.fullmatch(
        r"\s*(?:export\s+)?OPENROUTER_API_KEY\s*=\s*(.*?)\s*", line))]
    if len(entries) != 1:
        raise ValueError("The credential file needs one OPENROUTER_API_KEY entry.")
    value = entries[0]
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    if not value or any(char.isspace() for char in value):
        raise ValueError("The OpenRouter credential entry is not usable.")
    return value


def source_preflight() -> None:
    # The interpreter may have a non-editable installation. The launcher, not a
    # terminal variable or pytest's import path, selects the source that will serve.
    sys.path.insert(0, str(SRC))
    import aeh

    if Path(aeh.__file__).resolve() != SRC / "aeh/__init__.py":
        raise ValueError("Refusing to start: Python loaded a different installation of aeh.")
    from aeh.console import SPA_BUNDLE_DIR
    from aeh.ingest.layout_text import GRADING_PROMPT_VERSION, project_ocr

    if GRADING_PROMPT_VERSION != "judge-prompt/7" or not callable(project_ocr):
        raise ValueError(
            "Refusing to start: the judge-prompt/7 question-scoped grading contract "
            "is not available.")
    expected = SRC / "aeh/console_assets/spa"
    if SPA_BUNDLE_DIR.resolve() != expected or not (expected / "index.html").is_file():
        raise ValueError("Refusing to start: the checkout's browser bundle is missing.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    try:
        source_preflight()
        if os.environ.get("HARNESS_FIXTURE_DIR"):
            raise ValueError("Refusing to start the live console with fixture replay enabled.")
        if args.env_file is not None:
            os.environ["OPENROUTER_API_KEY"] = openrouter_key(args.env_file)
        if not os.environ.get("OPENROUTER_API_KEY"):
            raise ValueError("Set the OpenRouter key or pass a local credential file.")
    except (ImportError, ValueError) as error:
        print(f"Live console not started: {error}", file=sys.stderr)
        return 2
    from aeh.pipeline.cli import main as console_main

    os.environ["CONSOLE_BIND"] = "127.0.0.1"
    print("Live console source: " + json.dumps({"pid": os.getpid(), "source": str(SRC)}), flush=True)
    cmd = ["console", "--data-dir", str(args.data_dir.resolve()), "--config", str(args.config.resolve())]
    return console_main(cmd + (["--no-open"] if args.no_open else []))


if __name__ == "__main__":
    raise SystemExit(main())
