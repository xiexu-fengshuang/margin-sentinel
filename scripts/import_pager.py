"""Import the pinned OSHWHub EDA-Pager attachment into a fresh local project."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import io
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel.eda import EdaClient, EdaError, _chown_tree, _is_root

SHA256 = "05aa4c54600f99ffe4b257c8b66545d6b06ec5393e3f8ae71b4f3f86101fb93e"
SOURCE_NAME = "ProPrj_EDA-Pager_2026-01-29.epro2"
DEFAULT_ARCHIVE = ROOT / "real-cases/downloads/eda-pager.zip"
DEFAULT_OUTPUT = ROOT / "real-cases/eda-pager/EDA-Pager.eprj3"


def read_attachment(archive: Path) -> bytes:
    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("EDA-Pager archive SHA-256 mismatch, check the pinned upstream attachment")
    # The ZIP contains other materials. Never extract the original file paths.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        info, = [f for f in z.infolist() if f.filename.casefold().endswith(".epro2")]
        if info.filename.rsplit("/", 1)[-1] != SOURCE_NAME:
            raise ValueError("unexpected project name in EDA-Pager archive")
        return z.read(info)


def _allow_editor(staging: Path, client: EdaClient) -> None:
    if _is_root() and client.user:
        import pwd

        user = pwd.getpwnam(client.user)
        _chown_tree(staging, user.pw_uid, user.pw_gid)


@contextmanager
def workspace(root: Path, prefix: str, client: EdaClient):
    """Keep all temporary sources and outputs under the chosen EDA work root."""
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("expected an existing EDA work directory")
    with TemporaryDirectory(dir=root, prefix=prefix) as tmp:
        staging = Path(tmp)
        _allow_editor(staging, client)
        yield staging


def import_pager(archive: Path, output: Path, root: Path, client: EdaClient) -> Path:
    if output.suffix != ".eprj3" or output.exists() or output.is_symlink():
        raise ValueError("output must be a new .eprj3 folder, refusing to replace existing data")
    project = read_attachment(archive)
    with workspace(root, "margin-pager-", client) as staging:
        source = staging / SOURCE_NAME
        source.write_bytes(project)
        folder = staging / "import"
        folder.mkdir()
        _allow_editor(staging, client)
        sid = client.open_editor()
        try:
            result = client.invoke(
                sid, ROOT / "scripts/import_project.js",
                {"path": source.as_posix(), "folderPath": folder.as_posix(), "fileType": "EasyEDA Pro"},
                timeout_s=180,
            )
            if not result or not result.get("imported") or result.get("fileSize") != len(project):
                raise EdaError("editor did not confirm the imported project and file size")
        finally:
            close_error = client.close_session(sid)
            if close_error:
                raise EdaError(f"could not close the temporary import session: {close_error}")
        projects = [p.parent for p in folder.rglob("*.eprj3") if p.is_file()]
        if len(projects) != 1 or not any(projects[0].rglob("*.esch2")):
            raise EdaError("expected a single imported project containing a schematic")
        shutil.copytree(projects[0], output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--work-root", type=Path, required=True, help="existing EDA projects root")
    parser.add_argument("--eda-binary")
    args = parser.parse_args()
    try:
        client = EdaClient(binary=args.eda_binary)
        path = import_pager(args.archive, args.output, args.work_root, client)
    except (OSError, ValueError, EdaError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(f"Imported EDA-Pager: {path}")


if __name__ == "__main__":
    main()
