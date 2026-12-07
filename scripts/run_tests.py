#!/usr/bin/env python3
"""Run the test suite on Linux or Windows.

On Linux this keeps the behaviour of ``scripts/run_all.sh``: it starts Xvfb on
``$DISPLAY`` (default ``:1``) when the display socket is missing, then runs
pytest. The end-to-end tests that drive the headless ``lceda-pro`` editor need it.

On Windows the headless editor is not supported, so Xvfb is skipped and pytest
runs directly. The e2e tests skip themselves (no ``lceda-pro`` on PATH) and
everything else, including the offline ``--netlist`` path, runs unchanged.

Usage:
    python scripts/run_tests.py                 # whole suite
    python scripts/run_tests.py -m "not e2e"    # unit tests only
    python scripts/run_tests.py tests/test_rules.py -k voltage
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
XVFB_LOG = "/tmp/margin-sentinel-xvfb.log"


def _ensure_xvfb(display: str) -> str | None:
    """Start Xvfb on ``display`` if its socket does not exist yet.

    Returns a warning string when Xvfb is unavailable; the caller still runs the
    tests because e2e tests skip themselves in that case.
    """
    if os.name != "posix":
        return None
    socket_path = f"/tmp/.X11-unix/X{display.lstrip(':')}"
    if os.path.exists(socket_path):
        return None
    if shutil.which("Xvfb") is None:
        return "Xvfb is not installed; headless lceda-pro tests will be skipped"
    log = open(XVFB_LOG, "ab")
    try:
        subprocess.Popen(
            [
                "Xvfb",
                display,
                "-screen",
                "0",
                "1920x1080x24",
                "-ac",
                "+extension",
                "GLX",
                "+render",
                "-noreset",
                "-nolisten",
                "tcp",
            ],
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        return f"could not start Xvfb on {display}: {exc}"
    finally:
        log.close()
    for _ in range(25):
        if os.path.exists(socket_path):
            return None
        time.sleep(0.2)
    return f"Xvfb on {display} did not create {socket_path} within 5 s"


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    display = os.environ.get("DISPLAY", ":1")
    os.environ["DISPLAY"] = display
    warning = _ensure_xvfb(display)
    if warning:
        print(warning, file=sys.stderr)
    command = [sys.executable, "-m", "pytest", *argv]
    return subprocess.call(command, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
