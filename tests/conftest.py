import shutil

import pytest


@pytest.fixture
def no_editor(monkeypatch):
    """Keep missing-CLI tests offline, even with JLCEDA installed on PATH."""
    def missing_executable(*args, **kwargs):
        raise FileNotFoundError("no editor in this test")

    monkeypatch.delenv("MARGIN_EDA_BINARY", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: None)
    # On Windows CreateProcess searches PATH independently of shutil.which.
    monkeypatch.setattr("margin_sentinel.eda.subprocess.run", missing_executable)
