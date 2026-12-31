"""Startup-only paths for the workbench. HTTP requests cannot start an editor."""
from __future__ import annotations

from base64 import b64encode
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import DEFAULT_CONFIG
from .eda import EdaClient, EdaError, _is_root
from .netlist import read_netlist
from .pipeline import scan_project
from .rail_drafts import infer_rails
from .workbench import MAX_FILE, Review, Snapshot, encode, settings, sha


def _read(path: Path) -> bytes:
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_FILE:
        raise ValueError(f"文件不存在、为空或超过 16 MiB，无法载入 {path.name}")
    return path.read_bytes()


def project_review(project: Path, *, config_path: Path | None = None, board: str | None = None,
                   work_root: Path | None = None, binary: str | None = None) -> Review:
    if not project.is_dir() or project.suffix != ".eprj3":
        raise ValueError("请选择完整 .eprj3 文件夹，须保留工程的 sch、pcb 等子目录")
    config_raw = _read(config_path) if config_path else None
    config = settings(config_raw)
    client = EdaClient(binary=binary)
    directory = work_root or os.environ.get("MARGIN_EDA_WORK_ROOT") or client.project_root()
    root = Path(directory).resolve(strict=True)
    if not root.is_dir() or root == project.resolve() or project.resolve() in root.parents:
        raise ValueError("临时工作目录必须是工程以外的已有目录")
    # The outer private directory owns exactly one copy and its exports.
    # Read the raw attributes once before cleanup for evidence-based hints.
    with TemporaryDirectory(dir=root, prefix="margin-workbench-") as tmp:
        out = Path(tmp)
        if _is_root() and client.user:
            import pwd
            user = pwd.getpwnam(client.user)
            os.chown(out, user.pw_uid, user.pw_gid)
        cfg = out / "settings.json"
        cfg.write_bytes(encode(config))
        result = scan_project(project, cfg, out, board=board, work_root=out,
                              eda_binary=binary, keep_work=True, schematic=True, report_name="base")
        files = list(out.glob("*/exports/*_netlist.enet"))
        if len(files) != 1:
            raise EdaError("未收到唯一的整板网表，请检查工程和板名")
        netlist = files[0]
        draft = infer_rails(read_netlist(netlist), DEFAULT_CONFIG, domain_hints=True)
        hashes = {"netlist": sha(netlist.read_bytes())}
        if config_raw is not None:
            hashes["config"] = sha(config_raw)
        bom = next(netlist.parent.glob("*_bom.csv"), None)
        if bom is not None:
            hashes["bom"] = sha(bom.read_bytes())
        base = Snapshot.read(Path(result["study"]["json"]), draft["rails"], draft["conflicts"])
        source = {"name": result["report"]["project"]["name"], "eda": result["report"]["eda"]["version"],
                  **result["study"]["schematic"]}
        return Review.start(base, config, draft, hashes, project=source)


def preload(args) -> Review | None:
    source = args.source
    if source is None:
        if any([args.config, args.board, args.work_root, args.eda_binary, args.bom]):
            raise ValueError("请同时提供 .enet 网表或 .eprj3 工程目录")
        return None
    if source.suffix.lower() == ".enet":
        if args.board or args.work_root or args.eda_binary:
            raise ValueError("网表模式无需板名、编辑器或工作目录参数")
        paths = {"netlist": source, "config": args.config, "bom": args.bom}
        return Review.load({key: b64encode(_read(p)).decode() for key, p in paths.items() if p})
    if args.bom:
        raise ValueError("BOM 参数只用于 .enet 网表")
    if source.is_file() and source.suffix == ".eprj3" and source.parent.suffix == ".eprj3":
        source = source.parent
    print("正在从嘉立创 EDA 工程副本导出网表和原理图。多页工程可能需要几分钟。", flush=True)
    return project_review(source, config_path=args.config, board=args.board, work_root=args.work_root,
                          binary=args.eda_binary)
