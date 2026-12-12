"""Build hook: bundle the editable OCR prompt documents into the installed package.

The authoritative copies live in `docs/grading`; an installed wheel must still read them
offline when no checkout is beside it. Copying at build time keeps one editable source and
avoids a second hand-maintained copy in `src/`.
"""

from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildPyWithOcrPrompts(build_py):
    """Copy the two OCR prompt documents into `aeh/ocr_prompts` in the built package."""

    def run(self):
        super().run()
        source = Path(__file__).resolve().parent / "docs" / "grading"
        destination = Path(self.build_lib) / "aeh" / "ocr_prompts"
        destination.mkdir(parents=True, exist_ok=True)
        for name in ("ocr-prompt.md", "ocr-authoring-prompt.md"):
            path = source / name
            if not path.is_file():
                raise FileNotFoundError(
                    f"{path} is missing: the installed package must ship the editable "
                    "OCR prompt documents."
                )
            self.copy_file(str(path), str(destination / name))


setup(cmdclass={"build_py": BuildPyWithOcrPrompts})
