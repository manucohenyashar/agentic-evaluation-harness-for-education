"""TC-CONF-51: the backup page readers are configured like every other model (`FR-CONF-43`).

The config file names them as `[[profiles.<name>.escalation_transcriber]]` tables, in the order
they are tried; the run freezes them; the settings form can set, change, add and remove them.
"""

from __future__ import annotations

import json

import pytest

from aeh.conf import (
    configuration_projection, ConfigurationError, parse_config_document, rehydrate_run_config,
    resolve_run_config, RunConfigError, select_profile_config, update_profile_edits)
from tests.support.conf_builders import SYNTHETIC_COHORT
from tests.unit.conf.test_tc_conf_24_25_write_path import TOML_TEXT

READER = "openrouter/qwen/qwen3-vl-8b-instruct@2026-06-01"
A, B, C = (f"openrouter/vendor/{name}@2026-12-18" for name in ("reader-a", "reader-b", "reader-c"))


def table(build, profile="dev-ci"):
    return (f'\n[[profiles.{profile}.escalation_transcriber]]\nrole = "transcriber"\n'
            f'provider = "openrouter"\nbuild_id = "{build}"\n')


def section(text, fmt="toml", profile="dev-ci"):
    return select_profile_config(parse_config_document(text, fmt), profile)


def readers(text, **kw):
    return [ref.build_id for ref in resolve_run_config(section(text, **kw), SYNTHETIC_COHORT)
            .page_readers()]


def test_tc_conf_51_the_file_names_them_in_the_order_they_are_tried():
    assert readers(TOML_TEXT) == [READER]
    assert readers(TOML_TEXT + table(A) + table(B)) == [READER, A, B]


def test_tc_conf_51_the_run_keeps_the_readers_it_started_with():
    started = resolve_run_config(section(TOML_TEXT + table(A) + table(B)), SYNTHETIC_COHORT)
    row = json.loads(json.dumps(started.to_persisted_dict()))
    assert rehydrate_run_config(row) == started
    plain = resolve_run_config(section(TOML_TEXT), SYNTHETIC_COHORT).to_persisted_dict()
    assert "escalation_transcriber" not in plain["panel_config"]


@pytest.mark.parametrize("text, names", [
    (table(READER), "already in the list"),
    (table(A) + table(A), "already in the list"),
    (table("openrouter/vendor/no-date"), "escalation_transcriber"),
    (table(A).replace('"transcriber"', '"judge"'), "transcriber"),
], ids=["the-reader-itself", "twice", "no-pin", "wrong-role"])
def test_tc_conf_51_a_bad_entry_is_refused_at_the_start(text, names):
    with pytest.raises(RunConfigError, match=names):
        readers(TOML_TEXT + text)


def test_tc_conf_51_the_settings_list_shows_them():
    def rows(text):
        return [(view.label, view.value, view.editable)
                for view in configuration_projection(section(text))
                if view.setting.startswith("page_reader_backup_")]

    assert rows(TOML_TEXT) == [("First backup page reader", "", True),
                               ("Second backup page reader", "", True)]
    assert rows(TOML_TEXT + table(A) + table(B) + table(C)) == [
        ("First backup page reader", f"openrouter|{A}", True),
        ("Second backup page reader", f"openrouter|{B}", True),
        ("Third backup page reader", f"openrouter|{C}", False)]


ONE, TWO = "page_reader_backup_1", "page_reader_backup_2"


@pytest.mark.parametrize("start, edits, after", [
    ([], {ONE: A}, [A]),
    ([], {ONE: A, TWO: B}, [A, B]),
    ([], {TWO: B}, [B]),
    ([A], {TWO: B}, [A, B]),
    ([A], {ONE: B}, [B]),
    ([A], {ONE: C, TWO: B}, [C, B]),
    ([A, B], {ONE: ""}, [B]),
    ([A, B], {ONE: "", TWO: ""}, []),
    ([A, B], {ONE: "", TWO: C}, [C]),
    ([A, B, C], {TWO: ""}, [A, C]),
], ids=str)
@pytest.mark.parametrize("fmt", ["toml", "json"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_tc_conf_51_the_settings_form_changes_the_list(tmp_path, start, edits, after, fmt,
                                                       newline):
    text = TOML_TEXT + "".join(
        f"\n# why reader {n}" + table(build) for n, build in enumerate(start, start=1))
    if fmt == "json":
        import tomllib
        text = json.dumps(tomllib.loads(text), indent=2)
    path = tmp_path / f"harness.{fmt}"
    path.write_bytes(text.replace("\n", newline).encode())

    update_profile_edits(path, {name: build and f"openrouter|{build}"
                                for name, build in edits.items()}, profile="dev-ci")

    written = path.read_bytes().decode()
    assert readers(written, fmt=fmt) == [READER, *after]
    if fmt == "toml":
        # Nothing else in the file moves: every earlier line is still there, in order.
        rest = iter(written.split(newline))
        assert all(line in rest for line in TOML_TEXT.rstrip().split("\n")), written
        for n in range(1, len(start) + 1):
            assert f"# why reader {n}" in written
        assert newline == "\r\n" or "\r" not in written
    assert readers(written, fmt=fmt, profile="cloud-hosted") == [READER]


def test_tc_conf_51_a_refused_edit_leaves_the_file_alone(tmp_path):
    path = tmp_path / "harness.toml"
    path.write_text(TOML_TEXT, encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ConfigurationError):
        update_profile_edits(path, {ONE: f"openrouter|{READER}"}, profile="dev-ci")
    assert path.read_bytes() == before
