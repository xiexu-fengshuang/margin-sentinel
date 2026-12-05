from __future__ import annotations

import subprocess

from margin_sentinel.eda import EdaClient, ExportResult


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
