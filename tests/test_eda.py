from __future__ import annotations

import os
import shutil
import subprocess

from margin_sentinel.eda import (
    EdaClient,
    ExportResult,
    _is_root,
    prepare_workdir,
    resolve_binary,
)


def test_version_reads_a_version_number_from_help_output(monkeypatch):
    client = EdaClient(user=None, display=":99")

    def fake_run(args, timeout=None):
        return subprocess.CompletedProcess(
            args, 0, stdout="Usage: lceda-pro [options]\nJLCEDA Pro CLI 4.1.126.e878aa07\n", stderr=""
        )

    monkeypatch.setattr(client, "_run", fake_run)
    assert client.version() == "4.1.126.e878aa07"


def test_export_result_has_independent_warning_lists():
    a = ExportResult(project={}, pages=[], out_dir=None)
    b = ExportResult(project={}, pages=[], out_dir=None)
    a.warnings.append("x")
    assert b.warnings == []


def test_is_root_is_false_when_geteuid_is_unavailable(monkeypatch):
    # Windows has no os.geteuid; the helper must degrade instead of raising.
    monkeypatch.delattr(os, "geteuid", raising=False)
    assert _is_root() is False


def test_command_does_not_require_geteuid(monkeypatch):
    monkeypatch.delattr(os, "geteuid", raising=False)
    monkeypatch.delenv("MARGIN_EDA_BINARY", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    client = EdaClient(user="user", display=":1")
    assert client._command(["doctor"]) == ["lceda-pro", "doctor"]


def test_prepare_workdir_copies_project_and_creates_exports(tmp_path):
    project = tmp_path / "Demo.eprj3"
    (project / "sch").mkdir(parents=True)
    (project / "sch" / "page.json").write_text("{}", encoding="utf-8")

    copied, exports = prepare_workdir(project, work_root=tmp_path / "work")

    assert copied.is_dir() and copied.name == "Demo.eprj3"
    assert (copied / "sch" / "page.json").read_text(encoding="utf-8") == "{}"
    assert exports.is_dir() and exports.parent == copied.parent
    assert project.is_dir()


def test_resolve_binary_prefers_flag_then_env_then_path(monkeypatch):
    monkeypatch.setenv("MARGIN_EDA_BINARY", "env-binary")
    assert resolve_binary("flag-binary") == "flag-binary"
    assert resolve_binary() == "env-binary"

    monkeypatch.delenv("MARGIN_EDA_BINARY", raising=False)
    monkeypatch.setattr(
        shutil, "which", lambda name: "/usr/bin/easyeda-pro" if name == "easyeda-pro" else None
    )
    assert resolve_binary() == "easyeda-pro"

    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/lceda-pro" if name == "lceda-pro" else None)
    assert resolve_binary() == "lceda-pro"

    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert resolve_binary() == "lceda-pro"


def test_client_uses_resolved_binary_in_commands(monkeypatch):
    monkeypatch.delenv("MARGIN_EDA_BINARY", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert EdaClient()._command(["doctor"]) == ["lceda-pro", "doctor"]
    assert EdaClient(binary="easyeda-pro")._command(["doctor"]) == ["easyeda-pro", "doctor"]
