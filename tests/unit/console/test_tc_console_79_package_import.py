"""`TC-CONSOLE-79` — a test is imported from the console.

*Inline regression.* Design delta §3.2.3 names the `.aehpkg` backup as one import path, and the
console's "export/import package" control carried only the export half: a teacher who
downloaded a test's backup from the results screen had no way to bring it into another console.
The backup goes through M-PKG's own all-or-nothing `import_file` (FR-PKG-10/13); the console adds
only the transport (the file's bytes in the action's body, never a URL, `CT-CONSOLE-34`).

FR-CONSOLE-105 adds the file teachers actually exchange: the `.package.toml` spec
(`aeh package export`'s output), built and published through M-PKG's own build door — the same
`read_package_spec`/`build_package` pair `aeh package build` runs — so an exchanged test needs no
terminal.

Arms: (a) a published package's backup imports into an EMPTY data folder — no package yet, so
nothing may be opened just to find the packages directory — and the imported version is the one
exported; (b) importing it again is refused (a package is never overwritten); (c) bytes that are
not an archive, or an archive whose content was altered, are refused and write no package file;
(d) the shipped `.aehpkg` backup imports; (e) the shipped `.package.toml` test file imports as a
published test with its rubrics, and importing it again is refused as already present;
(f) a binary blob that is neither kind is refused naming both accepted file kinds.
"""

from __future__ import annotations

import base64
import io
import zipfile
from pathlib import Path

from aeh.console import build_console
from aeh.pipeline.packages import build_package, read_package_spec
from aeh.pkg import PackageCatalog
from aeh.store import open_store

REPO = Path(__file__).resolve().parents[3]
SAMPLE_SPEC = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.package.toml"
SAMPLE_BACKUP = REPO / "docs" / "live-tests" / "config" / "eng7-read-01.aehpkg"


def _backup(tmp_path: Path) -> tuple[bytes, str, str]:
    """The sample English package, published in one store and exported to a backup file."""
    source = open_store(tmp_path / "source")
    try:
        built = build_package(source, read_package_spec(SAMPLE_SPEC))
        dest = tmp_path / "backup.aehpkg"
        PackageCatalog(source.package(built.package_id), package_id=built.package_id,
                       blobs=source.blobs()).export(built.package_version, dest)
        return dest.read_bytes(), built.package_id, built.package_version
    finally:
        source.close()


def _import(store, data: bytes, *, name: str = "backup.aehpkg"):
    return build_console(store=store).perform(
        "export/import package", content_base64=base64.b64encode(data).decode("ascii"),
        name=name)


def test_tc_console_79_a_backup_imports_into_an_empty_folder_and_never_overwrites(tmp_path):
    data, package_id, version = _backup(tmp_path)
    target = open_store(tmp_path / "target")
    try:
        packages = Path(target.data_dir, "packages")
        assert not list(packages.glob("*.pkg.sqlite"))
        outcome = _import(target, data)
        assert outcome.dispatched, outcome.detail
        assert version in outcome.detail
        # Exactly the imported package landed: no helper file was opened to find the folder.
        assert [p.name for p in packages.glob("*.pkg.sqlite")] == [f"{package_id}.pkg.sqlite"]
        catalog = PackageCatalog(target.package(package_id), package_id=package_id)
        assert catalog.criteria(version), "the imported version holds no criteria"

        again = _import(target, data)
        assert not again.dispatched
        assert "already exists" in again.detail, again.detail
    finally:
        target.close()


def test_tc_console_79_a_damaged_backup_is_refused_and_writes_nothing(tmp_path):
    data, _package_id, _version = _backup(tmp_path)
    # The same archive with its database's bytes altered: the content hash no longer holds.
    altered = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as original, \
            zipfile.ZipFile(altered, "w") as copy:
        for item in original.infolist():
            body = original.read(item.filename)
            if item.filename == "package.pkg.sqlite":
                body = body[:-1] + bytes([body[-1] ^ 0xFF])
            copy.writestr(item, body)
    target = open_store(tmp_path / "target")
    try:
        for bad in (b"not a zip archive at all", altered.getvalue()):
            outcome = _import(target, bad)
            assert not outcome.dispatched, outcome.detail
            assert "not imported" in outcome.detail, outcome.detail
        assert not list(Path(target.data_dir, "packages").glob("*.pkg.sqlite"))
    finally:
        target.close()


def test_tc_console_79_e_the_shipped_backup_imports_as_a_published_test(tmp_path):
    target = open_store(tmp_path / "shipped")
    try:
        outcome = _import(target, SAMPLE_BACKUP.read_bytes())
        assert outcome.dispatched, outcome.detail
        assert "ENG7-READ-01" in outcome.detail
    finally:
        target.close()


def test_tc_console_79_e_a_package_spec_imports_as_a_published_test(tmp_path):
    target = open_store(tmp_path / "spec")
    try:
        data = SAMPLE_SPEC.read_bytes()
        outcome = _import(target, data, name="eng7-read-01.package.toml")
        assert outcome.dispatched, outcome.detail
        assert "ENG7-READ-01" in outcome.detail
        assert "imported as version" in outcome.detail, outcome.detail
        packages = Path(target.data_dir, "packages")
        assert [p.name for p in packages.glob("*.pkg.sqlite")] == ["ENG7-READ-01.pkg.sqlite"]
        catalog = PackageCatalog(target.package("ENG7-READ-01"), package_id="ENG7-READ-01")
        version = catalog.latest_version()
        assert version is not None and catalog.is_locked(version), (
            "a test file imports as a published version, the state a run needs")
        assert len(catalog.criteria(version)) == 5

        again = _import(target, data, name="eng7-read-01.package.toml")
        assert not again.dispatched
        assert "already exists" in again.detail, again.detail
    finally:
        target.close()


def test_tc_console_79_f_a_file_of_neither_kind_names_both_accepted_kinds(tmp_path):
    target = open_store(tmp_path / "binary")
    try:
        outcome = _import(target, b"\x00\x01\x02\xff\xfe binary", name="mystery.bin")
        assert not outcome.dispatched, outcome.detail
        assert ".aehpkg" in outcome.detail and ".package.toml" in outcome.detail, outcome.detail
        assert not list(Path(target.data_dir, "packages").glob("*.pkg.sqlite")), (
            "a file of neither kind wrote a package")
    finally:
        target.close()
