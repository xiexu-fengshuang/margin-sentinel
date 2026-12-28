"""Thin wrapper around the lceda-pro desktop CLI (headless)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class EdaError(RuntimeError):
    """Raised when the lceda-pro CLI fails or returns ok:false."""


# The mainland edition installs ``lceda-pro``; the international edition ships
# ``easyeda-pro``. Both expose the same CLI surface.
DEFAULT_BINARIES = ("lceda-pro", "easyeda-pro")


def resolve_binary(binary: str | None = None) -> str:
    """Pick the editor CLI: explicit flag, then ``MARGIN_EDA_BINARY``, then PATH.

    The mainland edition wins when both are installed so an existing setup keeps
    behaving exactly as before; pass ``--eda-binary`` to override.
    """
    if binary:
        return binary
    configured = os.environ.get("MARGIN_EDA_BINARY", "").strip()
    if configured:
        return configured
    for candidate in DEFAULT_BINARIES:
        if shutil.which(candidate):
            return candidate
    return DEFAULT_BINARIES[0]


@dataclass
class ExportResult:
    project: dict[str, Any]
    pages: list[dict[str, Any]]
    out_dir: Path
    warnings: list[str] = field(default_factory=list)


def _chown_tree(path: Path, uid: int, gid: int) -> None:
    for root, dirs, files in os.walk(path):
        os.chown(root, uid, gid)
        for name in dirs:
            os.chown(os.path.join(root, name), uid, gid)
        for name in files:
            os.chown(os.path.join(root, name), uid, gid)


def _is_root() -> bool:
    """True only when the POSIX effective user id is 0.

    ``os.geteuid`` does not exist on Windows; there the headless editor is
    independent of X11, so the result is always False and no ``runuser``/``chown``
    path is taken.
    """
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid is not None and geteuid() == 0)


def _user_home(user: str | None) -> str:
    if user:
        try:
            import pwd

            return pwd.getpwnam(user).pw_dir
        except (ImportError, KeyError):
            return f"/home/{user}"
    return os.path.expanduser("~")


class EdaClient:
    def __init__(
        self,
        binary: str | None = None,
        user: str | None = "user",
        display: str = ":1",
        home: str | None = None,
        timeout_s: int = 300,
    ):
        self.binary = resolve_binary(binary)
        self.user = user
        self.display = display
        self.home = home or _user_home(user)
        self.timeout_s = timeout_s
        self._version: str | None = None

    # -- process helpers ---------------------------------------------------
    def _command(self, args: list[str]) -> list[str]:
        if _is_root() and self.user:
            return [
                "runuser",
                "-u",
                self.user,
                "--",
                "env",
                f"DISPLAY={self.display}",
                f"HOME={self.home}",
                "PATH=/usr/local/bin:/usr/bin:/bin",
                self.binary,
                *args,
            ]
        return [self.binary, *args]

    def _run(self, args: list[str], timeout: int | None = None) -> subprocess.CompletedProcess:
        cmd = self._command(args)
        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout_s,
            )
        except FileNotFoundError as exc:
            raise EdaError(f"{self.binary} not found: {exc}. 请指定支持 CLI 的专业版路径 (--eda-binary 或 MARGIN_EDA_BINARY)。") from exc
        except subprocess.TimeoutExpired as exc:
            raise EdaError(f"{self.binary} timed out after {timeout or self.timeout_s}s: {' '.join(args)}") from exc

    @staticmethod
    def _parse_json(stdout: str) -> dict[str, Any]:
        last = None
        for line in stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                last = json.loads(line)
            except json.JSONDecodeError:
                continue
        if last is None:
            raise EdaError(f"no JSON envelope in stdout: {stdout[-500:]}")
        return last

    def _call(self, args: list[str], timeout: int | None = None) -> dict[str, Any]:
        proc = self._run(args, timeout)
        if not proc.stdout.strip():
            raise EdaError(f"empty stdout (exit {proc.returncode}): {proc.stderr[-800:]}")
        envelope = self._parse_json(proc.stdout)
        if not envelope.get("ok"):
            raise EdaError(f"lceda-pro {args[0]} failed: {envelope.get('error')}")
        return envelope.get("value")

    # -- commands ----------------------------------------------------------
    def doctor(self) -> dict[str, Any]:
        return self._call(["doctor"], timeout=90)

    def probe(self) -> dict[str, Any]:
        """Start a private blank editor and check the bridge, even on cold start."""
        session_id = self.open_editor()
        try:
            status = self.doctor()
            if not isinstance(status, dict) or status.get("connected") is not True:
                raise EdaError("editor opened but the bridge is not connected")
            if status.get("versionMatch") is not True:
                raise EdaError("editor and CLI versions do not match")
        finally:
            close_error = self.close_session(session_id)
        if close_error:
            raise EdaError(f"failed to close the probe session: {close_error}")
        return status

    def project_root(self) -> Path:
        """Read the client's first local project root using our own blank session."""
        session_id = self.open_editor()
        try:
            roots = self._call(
                ["invoke", "--session", session_id, "--code",
                 "return await eda.sys_FileSystem.getProjectsPaths();", "--timeout", "60000"],
                timeout=90,
            )
        finally:
            error = self.close_session(session_id)
            if error:
                raise EdaError(f"could not close the project-path session: {error}")
        if isinstance(roots, list) and roots and isinstance(roots[0], str):
            root = Path(roots[0])
            if root.is_absolute() and root.is_dir():
                return root.resolve()
        raise EdaError("无法从编辑器获取本地工程目录，请通过 --work-root 指定已授权的目录")

    def version(self) -> str:
        if self._version is not None:
            return self._version
        proc = self._run(["--help"], timeout=90)
        text = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
        match = re.search(r"\b\d+\.\d+\.\d+(?:[.\w-]+\w)?\b", text)
        if match:
            self._version = match.group(0)
        else:
            for line in text.splitlines():
                line = line.strip()
                if line:
                    self._version = line
                    break
        if not self._version:
            raise EdaError("could not read version from --help")
        return self._version

    def open_editor(self) -> str:
        value = self._call(["open", "--headless", "true"], timeout=180)
        return str(value["sessionId"])

    def open_project(self, project_path: Path) -> str:
        value = self._call(
            ["open", "--path", str(project_path.resolve()), "--headless", "true"],
            timeout=180,
        )
        return str(value["sessionId"])

    def close_session(self, session_id: str) -> str | None:
        """Close an editor session; return an error string instead of hiding it."""
        try:
            self._call(["session", "close", "--session", session_id, "--destroy"], timeout=60)
        except EdaError as exc:
            return str(exc)
        return None

    def invoke(self, session_id: str, code_file: Path, args: dict[str, Any], timeout_s: int = 300) -> Any:
        return self._call(
            [
                "invoke",
                "--session",
                session_id,
                "--code-file",
                str(code_file.resolve()),
                "--args",
                json.dumps(args, ensure_ascii=False),
                "--timeout",
                str(timeout_s * 1000),
            ],
            timeout=timeout_s + 60,
        )

    # -- high level --------------------------------------------------------
    def export_project(self, project_path: Path, out_dir: Path, *, schematic: bool = False,
                       board: str | None = None) -> ExportResult:
        warnings: list[str] = []
        session_id = self.open_project(project_path)
        try:
            js = Path(__file__).parent / "js" / "export.js"
            value = self.invoke(session_id, js, {
                "outDir": out_dir.resolve().as_posix(), "schematic": schematic, "board": board,
            }, timeout_s=900 if schematic else 300)
        finally:
            close_error = self.close_session(session_id)
            if close_error:
                warnings.append(f"editor session {session_id} close failed: {close_error}")

        pages = []
        for page in value.get("boards", []):
            if page.get("skipped"):
                pages.append(page)
                continue
            if not page.get("netlist") or not page["netlist"].get("saved"):
                page["skipped"] = "netlist export failed"
                pages.append(page)
                continue
            if not Path(page["netlist"]["file"]).exists():
                page["skipped"] = "netlist file missing on disk"
                pages.append(page)
                continue
            pages.append(page)
        return ExportResult(project=value.get("project", {}), pages=pages, out_dir=out_dir, warnings=warnings)


def prepare_workdir(
    project: Path,
    work_root: Path | None = None,
    eda_user: str | None = "user",
    eda_home: str | None = None,
) -> tuple[Path, Path]:
    """Copy a project to a user-writable working directory.

    Returns (copied_project, exports_dir). The editor may write lock/index files,
    so the source project in the repo is never opened directly.
    """
    project = project.resolve()
    root = work_root or os.environ.get("MARGIN_EDA_WORK_ROOT")
    if root is None:
        if _is_root() and eda_user:
            root = Path(eda_home or _user_home(eda_user)) / "margin-work"
        else:
            root = Path(tempfile.gettempdir())
    # The EDA bridge can run in a different working directory from the caller.
    root = Path(root).resolve()
    if root == project or project in root.parents:
        raise ValueError("EDA work root must not be inside the source project")
    root.mkdir(parents=True, exist_ok=True)

    run_dir = root / f"{project.stem}-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(mode=0o700)
    target = run_dir / project.name
    shutil.copytree(project, target)

    exports = run_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)

    if _is_root() and eda_user:
        import pwd

        try:
            pw = pwd.getpwnam(eda_user)
        except KeyError:
            pass
        else:
            _chown_tree(run_dir, pw.pw_uid, pw.pw_gid)
    return target, exports
