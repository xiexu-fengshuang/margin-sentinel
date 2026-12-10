#!/usr/bin/env python3
"""Render the MarginSentinel demo video from real command output.

Every command in the script is executed on the machine that renders the video
and its output is captured; the terminal is then replayed line by line in the
look of the earlier screen recording (dark terminal, burned-in subtitles).

This is a replay of real output, not a screen capture. ``demo/record.sh`` is the
screen-capture path and needs Linux, Xvfb and ``lceda-pro``; this script is the
path for machines without an EDA command line, where the live export cannot be
shown and the archived real-project reports are displayed instead.

Usage:
    python demo/render_demo.py [--out demo/margin-sentinel-demo-v0.6.0.mp4]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = ROOT / "demo" / "out"

W, H = 1280, 720
FPS = 25
TERM_H = 640
ROWS = 27
BG = (11, 15, 20)
FG = (216, 222, 233)
GREEN = (126, 231, 135)
CYAN = (57, 210, 224)
GRAY = (139, 148, 158)
DIM = (110, 118, 129)
FONT_PX = 22
LINE_H = 29
MARGIN = 14

PY = "py -3.12" if os.name == "nt" else "python3"
REPO_URL = "github.com/xiexu-fengshuang/margin-sentinel"
# The contest requires this exact string in the video's title or description;
# it is burned into the closing card as well so the recording carries it too.
CONTEST_TAG = "#嘉立创EDA AI生态热身赛"

MONO_FILES = [r"C:\Windows\Fonts\consola.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
MONO_BOLD_FILES = [r"C:\Windows\Fonts\consolab.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]
CJK_FILES = [r"C:\Windows\Fonts\msyh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]
CJK_BOLD_FILES = [r"C:\Windows\Fonts\msyhbd.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]


def _font(files: list[str], size: int) -> ImageFont.FreeTypeFont:
    for name in files:
        if os.path.exists(name):
            return ImageFont.truetype(name, size)
    raise SystemExit(f"no font found; tried {files}")


MONO = _font(MONO_FILES, FONT_PX)
MONO_BOLD = _font(MONO_BOLD_FILES, FONT_PX)
CJK = _font(CJK_FILES, FONT_PX)
CJK_BOLD = _font(CJK_BOLD_FILES, FONT_PX)
CELL = MONO.getlength("M")
COLS = int((W - 2 * MARGIN) / CELL)


def is_wide(ch: str) -> bool:
    """CJK characters take two cells in the terminal grid."""
    return ord(ch) >= 0x2E80 and not (0xFF61 <= ord(ch) <= 0xFF9F)


def text_cols(text: str) -> int:
    return sum(2 if is_wide(ch) else 1 for ch in text)


# ---- commands are really executed -------------------------------------------------


def run_cmd(command: str) -> tuple[int, str]:
    """Run ``command`` from the repository root and return (exit code, output)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    bash = shutil.which("bash")
    if bash:
        args = [bash, "-c", command]
    else:  # the script only uses commands that a plain shell can run
        args = command
    done = subprocess.run(
        args, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
        shell=not bash,
    )
    return done.returncode, (done.stdout or "") + (done.stderr or "")


# ---- terminal model ---------------------------------------------------------------


@dataclass
class Run:
    text: str
    color: tuple[int, int, int]
    bold: bool = False


def wrap_runs(runs: list[Run], width: int) -> list[list[Run]]:
    """Split runs into lines of at most ``width`` columns."""
    lines: list[list[Run]] = [[]]
    col = 0
    for run in runs:
        buf = ""
        for ch in run.text:
            size = 2 if is_wide(ch) else 1
            if ch == "\n" or col + size > width:
                if buf:
                    lines[-1].append(Run(buf, run.color, run.bold))
                    buf = ""
                lines.append([])
                col = 0
                if ch == "\n":
                    continue
            buf += ch
            col += size
        if buf:
            lines[-1].append(Run(buf, run.color, run.bold))
    return lines


class Terminal:
    def __init__(self) -> None:
        self.lines: list[list[Run]] = []
        self.col = 0

    def new_line(self) -> None:
        self.lines.append([])
        self.col = 0

    def ensure_line(self) -> None:
        """Start a fresh line unless the current one is still empty.

        ``output`` and ``exit`` leave their last row unterminated, so a
        following ``text`` or prompt would otherwise be appended to it.
        """
        if not self.lines or self.lines[-1]:
            self.new_line()

    def emit(self, text: str, color: tuple[int, int, int], bold: bool = False) -> None:
        if not self.lines:
            self.new_line()
        start = len(self.lines)
        self.lines[-1].append(Run(text, color, bold))
        wrapped = wrap_runs(self.lines[-1], COLS)
        self.lines[start - 1 :] = wrapped
        self.col = text_cols("".join(r.text for r in self.lines[-1]))

    def visible(self) -> list[list[Run]]:
        return self.lines[-ROWS:]


@dataclass
class Action:
    kind: str
    data: dict = field(default_factory=dict)
    left: float = 0.0
    done: float = 0.0
    started: bool = False


class Playback:
    TYPE_CPS = 22.0
    LINE_CPS_MAX = 7.0
    LINE_CPS_MIN = 3.0
    MIN_OUTPUT_HOLD = 2.5
    SCENE_HOLD = 1.2

    def __init__(self) -> None:
        self.term = Terminal()
        self.queue: deque[Action] = deque()
        self.subtitle = ""
        self.mode = "terminal"  # or "title" / "end"

    # -- script building
    def scene(self, heading: str, sub: str, subtitle: str) -> None:
        self.queue.append(Action("clear", {"heading": heading, "sub": sub, "subtitle": subtitle}))

    def text(self, text: str, color=FG, bold: bool = False, gap: float = 0.0) -> None:
        self.queue.append(Action("text", {"text": text, "color": color, "bold": bold, "gap": gap}))

    def command(
        self, command: str, hold: float = 1.5, lines: int | None = None, expect_exit: int = 0
    ) -> None:
        """Run ``command`` for real, then replay exactly what was run and printed.

        ``expect_exit`` names the exit code the step is meant to produce; the
        two differ for gate checks such as ``diff_reports --fail-on-new``,
        where a non-zero code is the demonstrated result rather than a fault.
        """
        code, output = run_cmd(command)
        rows = output.replace("\r\n", "\n").rstrip("\n").split("\n") if output.strip() else []
        if lines is not None:
            rows = rows[:lines] if lines >= 0 else rows[lines:]
        self.queue.append(Action("type", {"text": command}))
        self.queue.append(Action("output", {"lines": rows}))
        self.queue.append(
            Action("exit", {"code": code, "hold": hold, "expected": expect_exit})
        )

    def card(
        self,
        kind: str,
        lines: list[tuple[str, int, tuple[int, int, int]]],
        seconds: float,
        gaps: list[float] | None = None,
    ) -> None:
        self.queue.append(Action(kind, {"lines": lines, "gaps": gaps or []}, left=seconds))

    def total_seconds(self) -> float:
        """Estimate the length of the script for the progress display."""
        total = 0.0
        for a in self.queue:
            if a.kind in ("title", "end"):
                total += a.left
            elif a.kind == "type":
                total += text_cols(a.data["text"]) / self.TYPE_CPS + 0.8
            elif a.kind == "output":
                n = len(a.data["lines"])
                total += n / max(self.LINE_CPS_MIN, min(self.LINE_CPS_MAX, n / 2.5)) if n else 0.3
            elif a.kind == "exit":
                total += a.data["hold"]
            elif a.kind == "text":
                total += a.data["gap"] or 0.2
            elif a.kind == "clear":
                total += 0.3
        return total

    # -- playback
    def step(self, dt: float) -> bool:
        """Advance the script; return False once it has finished.

        Every branch either finishes its action or advances it by a measured
        amount, then returns. None of them recurse into the same call: at 25 fps
        one frame is worth less than one character or one output line, so a
        branch that rounds per frame must accumulate across frames or it will
        sit on its first unit forever.
        """
        if not self.queue:
            return False
        a = self.queue[0]

        if a.kind in ("title", "end"):
            self.mode = a.kind
            a.left -= dt
            if a.left <= 0:
                self.queue.popleft()
                self.mode = "terminal"
            return True

        if a.kind == "clear":
            self.term = Terminal()
            d = a.data
            self.term.emit(d["heading"], CYAN, bold=True)
            self.term.new_line()
            self.term.emit(d["sub"], DIM)
            self.term.new_line()
            self.subtitle = d["subtitle"]
            self.queue.popleft()
            return True

        if a.kind == "text":
            d = a.data
            self.term.ensure_line()
            self.term.emit(d["text"], d["color"], d["bold"])
            self.term.new_line()
            gap = float(d.get("gap") or 0.0)
            if gap > 0:
                # Turn the trailing pause into its own wait action instead of
                # rewriting this one into an ``exit`` mid-flight.
                a.kind = "wait"
                a.data = {"hold": gap}
                a.done = 0.0
                a.started = False
            else:
                self.queue.popleft()
            return True

        if a.kind == "type":
            d = a.data
            text = d["text"]
            if not a.started:
                self.term.ensure_line()
                self.term.emit("$ ", GREEN, bold=True)
                a.started = True
            emitted = int(a.done)
            a.done = min(float(len(text)), a.done + self.TYPE_CPS * dt)
            target = int(a.done)
            if target > emitted:
                self.term.emit(text[emitted:target], FG)
            if target >= len(text):
                self.queue.popleft()
            return True

        if a.kind == "output":
            rows = a.data["lines"]
            n = len(rows)
            if not n:
                self.queue.popleft()
                return True
            cps = max(self.LINE_CPS_MIN, min(self.LINE_CPS_MAX, n / 2.5))
            emitted = int(a.done)
            a.done = min(float(n), a.done + cps * dt)
            target = int(a.done)
            for row in rows[emitted:target]:
                self.term.new_line()
                self.term.emit(row, FG)
            if target >= n:
                self.queue.popleft()
            return True

        if a.kind in ("exit", "wait"):
            d = a.data
            if not a.started:
                if a.kind == "exit" and d.get("code") is not None:
                    self.term.new_line()
                    self.term.emit(f"[exit {d['code']}]", DIM)
                a.started = True
            a.done += dt
            if a.done >= float(d.get("hold") or 0.0):
                self.queue.popleft()
            return True

        self.queue.popleft()
        return True


# ---- drawing ----------------------------------------------------------------------


def draw_runs(draw: ImageDraw.ImageDraw, runs: list[Run], x: float, y: float) -> None:
    for run in runs:
        buf = ""
        mono = MONO_BOLD if run.bold else MONO
        cjk = CJK_BOLD if run.bold else CJK
        for ch in run.text:
            if is_wide(ch):
                if buf:
                    draw.text((x, y), buf, font=mono, fill=run.color, anchor="ls")
                    x += len(buf) * CELL
                    buf = ""
                draw.text((x, y), ch, font=cjk, fill=run.color, anchor="ls")
                x += 2 * CELL
            else:
                buf += ch
        if buf:
            draw.text((x, y), buf, font=mono, fill=run.color, anchor="ls")
            # Advance past the trailing buffer, or the next run would be drawn
            # on top of it and only the last run of the line would survive.
            x += len(buf) * CELL


def render_terminal(term: Terminal, subtitle: str, cursor_on: bool) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    y = MARGIN + FONT_PX
    # No row may be drawn below TERM_H or it would collide with the subtitle
    # band that starts there.
    max_rows = (TERM_H - MARGIN - FONT_PX) // LINE_H
    rows = term.visible()[-max_rows:]
    for runs in rows:
        draw_runs(draw, runs, MARGIN, y)
        y += LINE_H
    if cursor_on:
        # Draw the caret on the line being typed, not below the whole screen:
        # ``y`` has already advanced past every row.
        caret_y = y - LINE_H
        draw.rectangle(
            [MARGIN + term.col * CELL, caret_y - FONT_PX + 4, MARGIN + (term.col + 1) * CELL - 1, caret_y + 5],
            fill=GREEN,
        )
    if subtitle:
        font = CJK_BOLD
        width = font.getlength(subtitle)
        draw.text(((W - width) / 2, TERM_H + 52), subtitle, font=font, fill=(255, 255, 255), anchor="ls")
    return img


def render_card(
    lines: list[tuple[str, int, tuple[int, int, int]]],
    gaps: list[float] | None = None,
) -> Image.Image:
    """Draw a title or end card centred vertically.

    ``gaps`` optionally adds extra leading before each line, so a small tag
    line can stand apart from the line above it instead of crowding it.
    """
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    pads = list(gaps or [])
    sizes = [size for _, size, _ in lines]
    heights = [int(size * 1.45) for size in sizes]
    extra = [pads[i] if i < len(pads) else 0.0 for i in range(len(lines))]
    y = (H - sum(heights) - sum(extra)) / 2
    for (text, size, color), h, pad in zip(lines, heights, extra):
        y += pad
        font = _font(CJK_BOLD_FILES if size >= 30 else CJK_FILES, size)
        draw.text((W / 2, y + h / 2), text, font=font, fill=color, anchor="mm")
        y += h
    return img


def build_script() -> Playback:
    p = Playback()
    # The same string is shown in the video and executed.
    cli = "margin-sentinel" if shutil.which("margin-sentinel") else f"{PY} -m margin_sentinel.cli"
    # --netlist takes one path; the BOM is a separate flag. Concatenating the
    # two make the CLI read one long filename and fail with exit code 2.
    netlist = "examples/offline/demo.enet"
    bom = "examples/offline/demo_bom.csv"
    offline = f"--netlist {netlist} --bom {bom}"
    baseline = "demo/out/baseline"
    current = "demo/out/current"
    labels = "real-cases/eda-pager/labels/eda-pager.csv"
    reports = "real-cases/eda-pager/reports"
    shutil.rmtree(OUT_ROOT / "baseline", ignore_errors=True)
    shutil.rmtree(OUT_ROOT / "current", ignore_errors=True)

    p.card(
        "title",
        [
            ("裕量哨兵 MarginSentinel", 56, (255, 255, 255)),
            ("原理图电气安全裕量审查 Agent", 30, (201, 209, 217)),
            ("v0.6.0 · 真实命令演示 · 可复核的规则与报告", 20, (139, 148, 158)),
        ],
        10.0,
    )

    p.scene("裕量哨兵 MarginSentinel v0.6.0", "原理图电气安全裕量审查 Agent", "裕量哨兵 MarginSentinel：原理图电气安全裕量审查 Agent")
    p.text("目标用户", CYAN, bold=True)
    p.text("  JLCEDA Pro 硬件工程师 / 方案评审人 / 嵌入式团队")
    p.text("使用场景", CYAN, bold=True)
    p.text("  投板前：对 .eprj3 工程做耐压 / 功率 / 电流降额复核")
    p.text("  无 EDA 环境：用导出的 .enet + BOM 离线复核")
    p.text("已实现", CYAN, bold=True)
    p.text("  headless 导出 · 离线审查 · rail 映射 · 多电源域守卫 · 料号额定值缓存")
    p.text("  电源轨草稿推断 · 串联拓扑电流估算 · 报告对比门禁 · 电容分种类降额")
    p.text("  误报率统计 · 19 个厂商适配器 · MCP 服务器 · 脱敏 · CI")
    p.text("限制", CYAN, bold=True)
    p.text("  不替代器件手册、热设计、EMC、安规与工程签核")
    p.text("  缺额定值 / 未映射网络判 unknown，不静默通过")
    p.text("录制：命令在本机真实执行，终端画面由真实输出逐行回放渲染（非屏幕抓取）", DIM)
    p.text("", gap=4.0)

    p.scene("[1/8] 环境自检", "版本号与 doctor 的结构化错误", "第一步：版本号为 0.6.0；本机没有 EDA 命令行，doctor 返回结构化错误")
    p.command(f"{cli} --version", 2.0)
    p.text("本机的嘉立创 EDA 专业版不带命令行，doctor 给出结构化错误，不会崩溃。", DIM)
    p.text("Linux + lceda-pro 下 doctor 返回 connected=true，见 docs/ACCEPTANCE.md A20。", DIM)
    # No lceda-pro on the render machine: doctor is *supposed* to exit 2 here,
    # and the structured error it prints is the point of this scene.
    p.command(f"{cli} doctor", 5.0, expect_exit=2)

    p.scene("[2/8] 测试", "跨平台一键测试", "388 项测试通过；4 项需要 EDA 的端到端测试自动跳过，不会伪造通过")
    p.command(f"{PY} scripts/run_tests.py", 7.0, lines=-6)

    p.scene("[3/8] 离线审查示例", "无需 lceda-pro：.enet 网表 + BOM", "离线模式：2 项违规、1 项临界、3 项通过、2 项待确认；数字直接取自 JSON")
    p.command(f"{cli} scan {offline} --out {baseline} --report-name baseline", 1.0, lines=11)
    p.command(f"{PY} demo/show_report.py {baseline}/baseline.json --unknown 2", 7.0)

    p.scene(
        "[4/8] Agent 接入",
        "MCP stdio 服务器：宿主直接调工具，结论与 CLI 一致",
        "MCP：握手、4 个工具、一次真实离线审查，结论与 CLI 完全一致（fail · 8 项）",
    )
    p.command(f"{PY} demo/show_mcp.py", 8.0)
    p.text("不支持 MCP 的宿主可改用 SKILL.md，按其中的命令调用同一个 CLI。", DIM)

    p.scene("[5/8] 报告对比门禁", "电源轨电压调高后重新审查，只报新增或恶化", "把 40 V 电源轨调到 52 V 后重新审查：C1 由临界恶化为违规，门禁退出码 1")
    p.command(
        f"{cli} scan {offline} --out {current} --report-name current --rail VIN_40V=52",
        0.8,
        lines=4,
    )
    p.command(f"{PY} scripts/diff_reports.py {baseline}/baseline.json {current}/current.json", 2.5)
    p.command(
        f"{PY} scripts/diff_reports.py {baseline}/baseline.json {current}/current.json --fail-on-new",
        5.0,
        lines=4,
        expect_exit=1,
    )

    p.scene("[6/8] 电源轨电压草稿推断", "只读脚本：给出候选电源轨，由工程师确认后写入配置", "从网表推断电源轨：VCC_5V、VIN_40V、VIN_48V，置信度 0.9")
    # The full report is ~42 lines and would scroll past. Show that the script
    # ran, then print the snippet it wrote — that is what lists all three rails.
    p.command(
        f"{PY} scripts/infer_rails.py --netlist {netlist} --config-snippet demo/out/rails-snippet.json",
        0.6,
        lines=1,
    )
    p.command(
        f'{PY} -c "import pathlib;print(pathlib.Path(\'demo/out/rails-snippet.json\').read_text(encoding=\'utf-8\'))"',
        8.0,
        lines=9,
    )

    p.scene(
        "[7/8] 真实公开工程 EDA-Pager",
        "报告由 Linux + lceda-pro（JLCEDA Pro 4.1.126）生成并存入仓库；本机不能重新导出网表",
        "真实公开工程 EDA-Pager：95 项结论，42 通过、1 临界、52 待确认；IP5306 5 V / 6 V = 83.3% 判临界",
    )
    p.command(f"{PY} demo/show_report.py {reports}/eda-pager-mapped.json", 5.0)
    p.text("误报率统计：标注表已填 95 行，但 reviewer 为 self，未经独立复核。", DIM)
    p.command(
        f"{PY} scripts/false_positive_report.py summarize --labels {labels}"
        f" --report {reports}/eda-pager-default.json --report {reports}/eda-pager-mapped.json"
        f" --report {reports}/eda-pager-host.json --require-complete",
        7.0,
        lines=12,
    )

    p.scene("[8/8] 输出与仓库", "JSON + Markdown 报告；公开仓库可复现", "输出 JSON + Markdown 报告；公开仓库可复现；版本 0.6.0")
    p.command("git ls-files reports real-cases/eda-pager/reports", 1.5)
    p.command("git log --oneline -3", 1.5)
    p.command("git remote get-url origin", 1.0)
    p.text(f"GitHub: https://{REPO_URL}", GREEN, bold=True, gap=5.0)

    p.card(
        "end",
        [
            ("用真实数据，做可复核的裕量审查", 38, (255, 255, 255)),
            (f"GitHub: {REPO_URL}", 26, (126, 231, 135)),
            (CONTEST_TAG, 26, (255, 196, 87)),
        ],
        12.0,
        gaps=[0.0, 0.0, 46.0],
    )
    return p


def _check_commands(playback: Playback) -> list[str]:
    """Fail loudly when a scripted command did not produce its expected exit code.

    ``command()`` already ran each command for real and captured its exit code.
    A mismatch means the video would show a failure while its subtitle claims a
    result, which is what happened when ``--bom`` was missing: the scan exited 2
    and the report the next step needed never existed.
    """
    failures: list[str] = []
    for action in playback.queue:
        if action.kind != "exit":
            continue
        code = action.data.get("code")
        if code is None:
            continue  # a plain pause, not a command result
        expected = action.data.get("expected", 0)
        if code != expected:
            failures.append(f"exit {code} (expected {expected})")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the MarginSentinel demo video.")
    parser.add_argument("--out", type=Path, default=ROOT / "demo" / "margin-sentinel-demo-v0.6.0.mp4")
    parser.add_argument("--check", action="store_true", help="run the commands and print the timing, no video")
    args = parser.parse_args(argv)

    playback = build_script()
    total = playback.total_seconds()
    print(f"script length: about {total:.0f} s, {len(playback.queue)} actions")

    failures = _check_commands(playback)
    if failures:
        print(f"{len(failures)} scripted command(s) failed: {', '.join(failures)}", file=sys.stderr)
        print("the video would show a failure while its subtitle claims a result", file=sys.stderr)
        return 2

    if args.check:
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    # Write to a sibling partial file and rename only on success. ffmpeg emits
    # the ``moov`` atom at the very end, so an interrupted run leaves a file
    # that plays nowhere; the partial name keeps that debris from being
    # mistaken for a finished video.
    partial = args.out.with_name(args.out.name + ".part")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    writer = subprocess.Popen(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-c:v", "libx264", "-preset", "slow", "-crf", "18",
            "-tune", "stillimage", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            # The output name ends in ".part", so the container cannot be
            # inferred from the extension; name it explicitly.
            "-f", "mp4", str(partial),
        ],
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert writer.stdin is not None
    assert writer.stderr is not None
    frames = 0
    last = b""
    step = 1.0 / FPS
    try:
        while playback.step(step):
            if playback.mode in ("title", "end"):
                img = render_card(
                    playback.queue[0].data["lines"],
                    playback.queue[0].data.get("gaps"),
                )
            elif playback.queue:
                img = render_terminal(playback.term, playback.subtitle, cursor_on=(frames // 12) % 2 == 0)
            else:
                break  # the end card has just finished; keep its last frame
            writer.stdin.write(img.tobytes())
            last = img.tobytes()
            frames += 1
            if frames % 500 == 0:
                print(f"  {frames} frames, {frames / FPS:.0f} s", flush=True)
        # hold the end card for one more second so it can be read
        for _ in range(FPS):
            writer.stdin.write(last)
    finally:
        # Closing stdin is what tells ffmpeg to finalise the container. Even a
        # failed run must do it, or the process never exits and the moov atom
        # is never written.
        try:
            writer.stdin.close()
        except (BrokenPipeError, OSError):
            pass
    code = writer.wait()
    stderr = writer.stderr.read().decode("utf-8", "replace").strip()
    if code != 0:
        print(f"ffmpeg failed with exit code {code}", file=sys.stderr)
        if stderr:
            print(stderr, file=sys.stderr)
        partial.unlink(missing_ok=True)
        return 1
    if partial.stat().st_size == 0:
        print("ffmpeg produced an empty file", file=sys.stderr)
        partial.unlink(missing_ok=True)
        return 1
    partial.replace(args.out)
    print(f"wrote {args.out} ({frames} frames, {frames / FPS:.1f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
