"""Build a portable, offline review kit from curated samples and a tested wheel."""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory
from venv import EnvBuilder
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from scripts.benchmark_supply import EXCERPTS

BASE = f"margin-sentinel-{__version__}"
KIT = BASE + "-offline"
PROJECT = "MarginMarginal1205033104"
WHEEL = f"margin_sentinel-{__version__}-py3-none-any.whl"
# Never take all of demo/, reports/, or the user's local cache.
ASSETS = [
    "index.html", "workbench.cmd", "LICENSE", "scripts/quickcheck.py", "scripts/bridge_example.py",
    "demo/lab-notes.html", "scripts/lab_notes.py", "scripts/lab_notes.html", "scripts/closed_loop.py",
    "docs/bank-review.json", "docs/closed-loop.json", "docs/CLOSED_LOOP.md", "examples/banks/bench.enet",
    "docs/BANKS.md", "docs/WORKBENCH.md", "docs/BOARD_BENCHMARK.md", "configs/eda-pager.json",
    "scripts/benchmark_banks.py", "scripts/benchmark_boards.py", "scripts/import_pager.py",
    "tests/test_banks.py", "tests/test_rail_pins.py", "tests/test_closed_loop.py",
    "scripts/divider_lab.py", "scripts/divider_lab.html", "scripts/divider_cases.py", "scripts/divider_agent.py",
    "docs/divider-boards.json", "docs/divider-spice.json", "docs/divider-agent.json", "docs/DIVIDERS.md",
    "demo/divider-preview.png", "demo/divider-lab.html", "demo/dividers.cir", "examples/divider/bench.enet",
    "scripts/codex_trial.py", "docs/codex-trial.json", "demo/options.html", "demo/options-corners.html",
    "scripts/agent_case.py", "scripts/agent_case.html", "scripts/mcp_client.py", "docs/agent-session.json",
    "scripts/agent_matrix.py", "scripts/agent_matrix.html", "demo/agents.html", "docs/agent-runs/README.md",
    *(f"docs/agent-runs/{phase}/{key}.json" for phase in ("baseline", "retry")
      for key in ("lfm", "ibm", "qwen", "smol")),
    *("scripts/" + f for f in ("model_lab.py", "model_lab.html", "benchmark_supply.py", "local_supply.py")),
    *("examples/supply/" + f for f in ("bench.enet", "config.json", "models.json", "expected.json", *EXCERPTS)),
    *(f"docs/local-runs/{sub}{key}.json" for sub in ("", "paired/", "retry/") for key in ("lfm", "ibm", "qwen", "smol")),
    "fixtures/datasheets/C181692.txt", "docs/host-run/ip5306-bound.json",
    "docs/board-benchmark.json", "docs/pin-benchmark.json", "docs/workbench-benchmark.json",
    "demo/workbench-c1.png", "docs/JUDGE_CASES.md", "scripts/verify_codex.py", "docs/codex-run.json",
    "scripts/paired_example.py", "examples/paired/bench.enet", "examples/paired/config.json", "demo/paired.html",
    *("examples/bridge/" + file for file in ("bench.enet", "config.json", "plan.json")),
    *("examples/operating/" + file for file in ("bench.enet", "config.json", "plan.json")),
    *("examples/pins/" + file for file in ("bench.enet", "config.json", "plan.json")),
    *("examples/study/" + file for file in ("bus.enet", "config.json", "missing.json", "plan.json", "corners.json")),
    *("demo/" + file for file in (
        "margin-sentinel-contest.mp4", "contest-cover.png", "contest.srt", "contest-evidence.json",
        "margin-sentinel-agent.mp4", "agent-cover.png", "agent.srt",
        "margin-sentinel-v0.9.mp4", "walkthrough-cover.png", "walkthrough.srt", "walkthrough-evidence.json",
        "conditions.json", "rails.json", "checklist.html", "thresholds.html", "marginal.study.json",
        "agent.html", "bridge.html", "bridge.study.html", "operating.study.html", "model-lab.html", "pins.study.html", "bus.study.html", "corners.study.html", "marginal.study.html", "review.study.html", "rechecked.study.html",
    )),
    *(f"cases/marginal/{PROJECT}.eprj3/" + file for file in (
        f"{PROJECT}.eprj3", "eprj3-intro.md", "panel/Panel1.epan2", "pcb/PCB1.epcb2",
        "sch/Schematic1/P1.esch2", "sch/Schematic1/Schematic1.ecfg",
    )),
]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        for key, path in attrs:
            if key in ("src", "href", "poster", "data-poster") and path and not path.startswith("#"):
                self.paths.add(path)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def collect(wheel: Path) -> dict[str, bytes]:
    if wheel.name != WHEEL:
        raise ValueError("expected a local wheel named " + WHEEL)
    data = {}
    for name in ASSETS:
        p = ROOT / name
        if p.resolve() != p or not p.is_file():
            raise ValueError(f"missing or linked asset: {name}")
        data[name] = p.read_bytes()
    links = Links()
    links.feed(data["index.html"].decode("utf-8"))
    if missing := links.paths - data.keys():
        raise ValueError(f"missing offline links: {sorted(missing)}")
    # The unpacked package works directly in a directory with no pip/network.
    # The original wheel is included for users who prefer a separate install.
    data[WHEEL] = wheel.read_bytes()
    with ZipFile(wheel) as z:
        for info in z.infolist():
            name = info.filename
            if not name.startswith("margin_sentinel/") or info.is_dir():
                continue
            if (PurePosixPath(name).as_posix() != name or ".." in name.split("/")
                    or ":" in name or "\\" in name or name in data):
                raise ValueError("unexpected package path")
            source = ROOT / name.replace("margin_sentinel/resources/", "")
            if (not source.is_file() or source.resolve() != source
                    or z.read(info) != source.read_bytes()):
                raise ValueError(f"wheel does not match the working tree: {name}")
            data[name] = z.read(info)
    data["使用说明.txt"] = (
        f"裕量哨兵 {__version__} · 离线演示\n\n"
        "请先完整解压，然后双击 index.html。默认选中两分钟参赛版，有操作音效，无旁白。工程演示（110 秒）和 Agent 实测（54 秒）为无声版。三部均有中文字幕。\n"
        "播放器下方的「动手复验」随进度切换。打开报告后可以返回视频继续播放。首页也能直接拖动 BUS 滑块试算。\n"
        "审查自己的网表需 Python 3.10+。Windows 双击 workbench.cmd，或运行 python -m margin_sentinel.cli workbench 。\n"
        "离线复验需要 Python 3.10 或更高版本。请在本目录运行 python scripts/quickcheck.py 。\n"
        "四个案例的独立命令、预期值和异常处理请用文本编辑器打开 docs/JUDGE_CASES.md 查看。\n"
        "打开 demo/lab-notes.html 核对四板接地电容及 Codex 驱动 ngspice 的八次实际仿真。\n"
        "分组试算与选档的实验条件见 docs/BANKS.md 和 docs/CLOSED_LOOP.md。重放选档可运行 python scripts/closed_loop.py 。\n"
        "如已安装 pytest，可选运行 python -m pytest tests 。仅包含引脚、接地电容和仿真选档的专项测试。\n"
        "打开 demo/divider-lab.html 切换四个公开工程的分压支路，核对 Codex 选档和 260 个 ngspice 工况。\n"
        "打开 demo/options.html 或 demo/options-corners.html 勾选位号，比较哪些改动可以消除违规。\n"
        "Codex 手册与选型实测可分别用 python scripts/verify_codex.py 和 python scripts/codex_trial.py 离线重放。\n"
        "示例使用已有导出与宿主回答，不访问模型服务。报告会写入 demo/out/check。\n"
        "打开 demo/model-lab.html 查看本地模型的实测回答、手册原文和核验结果。\n"
        "打开 demo/agents.html 查看四个本机模型的八次 MCP 实测，切换轮次检查弃答前后的差异。\n"
        "打开 demo/agent.html 看 Qwen 实际回答、MCP 工具调用和三条网络的补录对照。\n"
        "打开 demo/paired.html 选择两条电压输入，查看七只电容的 8 组独立复算。\n"
        "打开 demo/bridge.html 试调串联电容的中点电位，对照四组约束推导。\n"
        "打开 demo/operating.study.html 比较充电输入的工作范围和耐压上限。\n"
        "补充实验可打开 demo/pins.study.html 对比不同工况下的引脚间压差。\n"
        "查看命令帮助可运行 python -m margin_sentinel.cli --help 。可选安装包位于根目录。\n"
        "请只运行可信来源的代码与 HTML。SHA256SUMS.txt 用于核对解压后的文件内容。\n"
        "本包只含自建工程和公开工程汇总。详细源码、测试和复现文档见项目仓库。\n"
        "https://github.com/xiexu-fengshuang/margin-sentinel\n"
    ).encode("utf-8-sig")
    data["SHA256SUMS.txt"] = "".join(f"{sha(data[k])}  {k}\n" for k in sorted(data)).encode("utf-8")
    return data


def build(wheel: Path, out: Path):
    files = collect(wheel)
    out = out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    target = out / (KIT + ".zip")
    with TemporaryDirectory(dir=out, prefix="kit-test-") as raw:
        work = Path(raw)
        candidate = work / target.name
        with ZipFile(candidate, "w", compression=ZIP_DEFLATED) as z:
            for name in sorted(files):
                info = ZipInfo(KIT + "/" + name)
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                z.writestr(info, files[name])
        with ZipFile(candidate) as z:
            if z.testzip() is not None:
                raise ValueError("archive CRC failure")
            z.extractall(work)
        unpacked = work / KIT
        for path, expected in files.items():
            if (unpacked / path).read_bytes() != expected:
                raise ValueError("archive changed " + path)
        sandbox = work / "offline-env"
        EnvBuilder(with_pip=False).create(sandbox)
        python = sandbox / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "MARGIN_"))}
        env.update(PYTHONUTF8="1", PYTHONNOUSERSITE="1")
        subprocess.run([str(python), "scripts/quickcheck.py"], cwd=unpacked, env=env, check=True)
        evidence = json.loads((unpacked/"demo/out/check/evidence.json").read_text(encoding="utf-8"))
        live = json.loads(files["demo/walkthrough-evidence.json"])
        for field in ("version", "host", "corner", "threshold", "recheck", "negative_control"):
            if evidence[field] != live[field]:
                raise ValueError(f"offline result differs from recorded evidence: {field}")
        candidate.replace(target)
    print(f"Verified {len(files)} files in {target}\nSHA-256  {sha(target.read_bytes())}")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "demo/out/dist")
    args = parser.parse_args()
    build(args.wheel.resolve(strict=True), args.out)
