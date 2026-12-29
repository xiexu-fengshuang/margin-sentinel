"""Keep the public description, timed demonstration and copyable CLI examples aligned."""
import json
from pathlib import Path
import re
import subprocess
import sys

from margin_sentinel.recheck import read_review

ROOT = Path(__file__).resolve().parents[1]


def test_contest_description_and_chapters():
    topic = "#嘉立创EDA AI生态热身赛"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    description = (ROOT / "demo/contest-description.txt").read_text(encoding="utf-8")
    assert f"`{topic}`" in readme and topic in description.splitlines()
    for path in ("docs/ACCEPTANCE.md", "docs/JUDGE_CASES.md", "demo/contest-description.txt"):
        assert f"]({path})" in readme and (ROOT / path).is_file()
    # The public timestamps should land on the start of actual captions.
    cues = (ROOT / "demo/contest.srt").read_text(encoding="utf-8")
    starts = set(re.findall(r"^00:(\d\d:\d\d),000 -->", cues, re.M))
    chapters = re.findall(r"^(\d\d:\d\d) ", description, re.M)
    assert chapters == sorted(set(chapters)) and {"00:57", "01:53"} <= set(chapters) <= starts


def test_judge_commands_and_exit_codes(tmp_path):
    instructions = (ROOT / "docs/JUDGE_CASES.md").read_text(encoding="utf-8")

    def run(command, expected):
        # Only execute fixed arguments from this test. Never execute text read from Markdown.
        assert f"\npython -m margin_sentinel.cli {command}\n" in instructions
        argv = command.split()
        if "--out" in argv:
            argv[argv.index("--out") + 1] = str(tmp_path)
        result = subprocess.run([sys.executable, "-X", "utf8", "-m", "margin_sentinel.cli", *argv],
                                cwd=ROOT, capture_output=True, encoding="utf-8")
        assert result.returncode == expected, result.stderr
        data = json.loads(result.stderr if expected == 2 else result.stdout)
        assert data["ok"] is (expected != 2)
        return data

    locate = "locate --report demo/marginal.study.html --ref "
    error = run(locate + "NO_SUCH_REF", 2)
    assert "missing or ambiguous schematic target: NO_SUCH_REF" in error["error"]
    hit = run(locate + "C1", 0)
    assert hit["live"] is False and hit["page"] == "Board1 / P1"
    assert (hit["location"]["x"], hit["location"]["y"]) == (650, 610)

    gate = " --out demo/out/judge --fail-on violation"
    run("scan --netlist examples/study/bus.enet --config examples/study/config.json "
        "--study examples/study/corners.json --llm host --llm-responses docs/host-run/ip5306-bound.json "
        "--report-name corners" + gate, 1)
    corners = read_review(tmp_path / "corners.study.html")

    def ratio(data, mode, name, check):
        case = next(row for row in data[mode]["runs"] if row["name"] == name)
        return next(f["ratio_text"] for f in case["findings"] if f["id"] == check)

    assert ratio(corners, "original", "标称阻值", "power:bleed") == "96.0%"
    assert ratio(corners, "original", "边界 3", "power:bleed") == "101.1%"
    assert ratio(corners, "candidate", "边界 3", "power:bleed") == "50.5%"
    review = run("recheck --report demo/review.study.html --inputs demo/rails.json" + gate, 1)
    assert review["recheck"]["resolved"] == 9
    assert review["summary"]["by_severity"] == {"violation": 2, "critical": 1, "pass": 6, "unknown": 0}
    run("scan --netlist examples/pins/bench.enet --config examples/pins/config.json "
        "--study examples/pins/plan.json --report-name pins" + gate, 1)
    pins = read_review(tmp_path / "pins.study.html")
    assert ratio(pins, "original", "源极下移", "voltage:switch") == "26.7%"
    assert ratio(pins, "original", "源极下移", "pin.VGS:switch") == "108.3%"
