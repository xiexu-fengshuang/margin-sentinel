#!/usr/bin/env python3
"""Build legacy-subtitles.srt from the section timestamps written by run_demo.sh."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKS = Path("/tmp/margin-demo-sections.log")
VIDEO_START = Path("/tmp/margin-demo-video-start")
TERMINAL = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "demo" / "out" / "terminal.mp4"
OUT = TERMINAL.parent / "legacy-subtitles.srt"

TITLE_SECONDS = 11.0
END_SECONDS = 12.0

# Offsets are relative to the start of each terminal section.
SECTIONS: list[tuple[str, list[str]]] = [
    (
        "intro",
        [
            "本视频在独立 Xvfb :21 中真实录制",
            "命令实际执行，终端输出未经剪辑",
        ],
    ),
    (
        "doctor",
        [
            "第一步：确认 JLCEDA Pro CLI 连接",
            "doctor 返回 connected=true，版本匹配",
        ],
    ),
    (
        "cases",
        [
            "三个可复现案例：normal / marginal / violation",
            "normal 全部通过；marginal 触发 80% 临界",
            "violation 应产生违规项与待确认项",
            "脚本实际运行三次 headless 审查",
            "violation：R1 功率 2304%，C1 耐压 96%",
            "所有数字直接取自 JSON 报告",
        ],
    ),
    (
        "real",
        [
            "真实公开工程：EDA-Pager",
            "64 个元件、50 个网络；上游源文件不展示",
            "IP5306：5 V / 6 V = 83.3%，判为临界",
            "另有 51 项待确认，未被静默判为通过",
        ],
    ),
    (
        "host",
        [
            "宿主模式：模型在 Agent 侧，CLI 不调外部 API",
            "从真实 IP5306 手册 PDF 提取文本",
            "宿主返回结构化 JSON：6 V，附原文证据",
            "CLI 校验并应用，source=llm-host",
            "报告记录限额来源与证据，可追溯",
            "power_w 与 current_rating_a 无依据则保持 null",
        ],
    ),
    (
        "end",
        [
            "输出 JSON + Markdown 报告",
            "公开仓库：github.com/xiexu-fengshuang/margin-sentinel",
            "119 项测试通过；真实工程结论可复核",
        ],
    ),
]


def srt_time(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def read_marks() -> dict[str, float]:
    marks: dict[str, float] = {}
    for line in MARKS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        stamp, name = line.split(maxsplit=1)
        marks[name.strip()] = float(stamp)
    return marks


def terminal_duration() -> float:
    if not TERMINAL.exists():
        return 0.0
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(TERMINAL),
            ],
            text=True,
        )
        return float(out.strip())
    except (OSError, subprocess.CalledProcessError, ValueError):
        return 0.0


def main() -> int:
    if not MARKS.exists() or not VIDEO_START.exists():
        print("missing section timestamps; run demo/record.sh first", file=sys.stderr)
        return 1
    marks = read_marks()
    start = float(VIDEO_START.read_text(encoding="utf-8").strip())
    order = ["intro", "doctor", "cases", "real", "host", "end", "done"]
    missing = [name for name in order if name not in marks]
    if missing:
        print(f"missing marks: {', '.join(missing)}", file=sys.stderr)
        return 1

    entries: list[tuple[float, float, str]] = [
        (0.4, 5.2, "裕量哨兵 MarginSentinel"),
        (5.2, 10.7, "原理图电气安全裕量审查 Agent"),
    ]

    for name, items in SECTIONS:
        start_sec = TITLE_SECONDS + (marks[name] - start)
        next_name = order[order.index(name) + 1]
        end_sec = TITLE_SECONDS + (marks[next_name] - start)
        print(f"{name:8s} {start_sec:7.2f}s - {end_sec:7.2f}s ({end_sec - start_sec:5.1f}s)")
        slot = (end_sec - start_sec) / max(1, len(items))
        for index, text in enumerate(items):
            begin = start_sec + index * slot + 0.08
            finish = start_sec + (index + 1) * slot - 0.15
            if finish > begin + 0.4:
                entries.append((begin, finish, text))

    term_duration = terminal_duration()
    end_start = TITLE_SECONDS + term_duration + 0.4
    entries.extend(
        [
            (end_start, end_start + 4.8, "用真实数据，做可复核的裕量审查"),
            (end_start + 4.8, end_start + END_SECONDS - 0.4, "GitHub: github.com/xiexu-fengshuang/margin-sentinel"),
        ]
    )

    entries.sort(key=lambda item: item[0])
    non_overlapping: list[tuple[float, float, str]] = []
    for begin, finish, text in entries:
        if non_overlapping and begin < non_overlapping[-1][1] + 0.08:
            begin = non_overlapping[-1][1] + 0.08
        if finish <= begin + 0.4:
            continue
        non_overlapping.append((begin, finish, text))
    entries = non_overlapping
    lines = []
    for index, (begin, finish, text) in enumerate(entries, start=1):
        lines.append(str(index))
        lines.append(f"{srt_time(begin)} --> {srt_time(finish)}")
        lines.append(text)
        lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({len(entries)} subtitles, terminal {term_duration:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
