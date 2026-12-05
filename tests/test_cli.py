from __future__ import annotations

import pytest

from margin_sentinel import __version__
from margin_sentinel.cli import main


def test_cli_version_matches_package_metadata(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert capsys.readouterr().out.strip() == f"margin-sentinel {__version__}"


def test_cli_rejects_bad_rail_value(capsys):
    code = main(["scan", "--project", "x.eprj3", "--rail", "VCC=abc"])
    assert code == 2
    assert "not a number" in capsys.readouterr().err


def test_cli_rejects_non_finite_rail_value(capsys):
    code = main(["scan", "--project", "x.eprj3", "--rail", "VCC=nan"])
    assert code == 2
    assert "must be finite" in capsys.readouterr().err


def test_cli_reports_structured_error_for_missing_project(capsys):
    code = main(["scan", "--project", "/nonexistent/x.eprj3"])
    assert code == 2
    err = capsys.readouterr().err
    assert '"ok": false' in err
    assert "not an .eprj3 folder project" in err
