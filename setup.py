"""Build hook: bundle the editable prompt documents into the installed package.

The authoritative copies live in `docs/prompts`; an installed wheel must still read them
offline when no checkout is beside it. Copying at build time keeps one editable source and
avoids a second hand-maintained copy in `src/`.
"""

from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildPyWithPromptDocuments(build_py):
    """Copy the prompt documents into `aeh/prompts` (and the OCR pair into `aeh/ocr_prompts`)."""

    #: The two documents the existing OCR loader reads from its own package directory.
    _OCR = ("ocr-grading-prompt.md", "ocr-authoring-prompt.md")

    def run(self):
        super().run()
        source = Path(__file__).resolve().parent / "docs" / "prompts"
        ocr_destination = Path(self.build_lib) / "aeh" / "ocr_prompts"
        general_destination = Path(self.build_lib) / "aeh" / "prompts"
        ocr_destination.mkdir(parents=True, exist_ok=True)
        general_destination.mkdir(parents=True, exist_ok=True)
        documents = sorted(source.glob("*.md"))
        if not documents:
            raise FileNotFoundError(
                f"{source} holds no prompt documents: the installed package must ship the "
                "editable prompt files."
            )
        for path in documents:
            if path.name in self._OCR:
                self.copy_file(str(path), str(ocr_destination / path.name))
            self.copy_file(str(path), str(general_destination / path.name))


setup(cmdclass={"build_py": BuildPyWithPromptDocuments})
