"""Run the live EDA demo. Only publish the allow-listed evidence in demo/out/review."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from margin_sentinel import __version__
from margin_sentinel.eda import EdaClient, prepare_workdir

OUT = ROOT / "demo/out/review"
CLI = ["-m", "margin_sentinel.cli"]


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run(*args, expected=0):
    proc = subprocess.run([sys.executable, *args], cwd=ROOT, env=dict(os.environ, PYTHONUTF8="1"),
                          capture_output=True, text=True, encoding="utf-8", timeout=450)
    print("python", *args, "=>", proc.returncode, flush=True)
    if proc.returncode != expected:
        raise RuntimeError(proc.stderr or proc.stdout)
    return proc.stdout


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    probe = json.loads(run(*CLI, "doctor", "--probe"))
    doctor = probe["doctor"]
    require(doctor["connected"] and doctor["versionMatch"], "Bridge probe failed")
    evidence = dict(version=__version__, eda=probe["version"], connected=doctor["connected"],
                    versionMatch=doctor["versionMatch"], cases={})
    for name in ("normal", "marginal", "violation"):
        project, = (ROOT / "cases" / name).glob("*.eprj3")
        flags = ["--schematic", "--study", "demo/conditions.json", "--fail-on", "violation"] if name == "marginal" else []
        with tempfile.TemporaryDirectory(dir=OUT) as scratch:
            args = [*CLI, "scan", "--project", project.relative_to(ROOT).as_posix(), "--out", "demo/out/review",
                    "--report-name", name, "--keep-work", "--work-root", Path(scratch).relative_to(ROOT).as_posix(),
                    *flags]
            payload = json.loads(run(*args, expected=1 if flags else 0))
            report = read(payload["json"])
            expected = read(project.parent / "case.json")["expected"]
            actual = report["summary"]
            require(not report["warnings"] and report["eda"]["version"] == probe["version"], "Check EDA export")
            require(all(v == (actual["verdict"] if k == "verdict" else actual["by_severity"][k])
                        for k, v in expected.items()), "Unexpected result " + name)
            exports, = Path(scratch).glob("*/exports")
            files = {}
            for ext in ("enet", "csv"):
                path, = exports.glob("*." + ext)
                raw = path.read_bytes()
                require(len(raw) > 10, f"Empty export: {path.name}")
                files[ext] = dict(name=path.name, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            evidence["cases"][name] = dict(project=project.name, files=files, verdict=actual["verdict"],
                                          counts=actual["by_severity"], command="python " + " ".join(args[:5] + flags))
            if flags:
                study = read(payload["study"]["json"])
                require(payload["verdict"] == "fail" and study["candidate"]["summary"]["verdict"] == "pass",
                        "Expected the original gate to fail and the candidate to pass")
                rows = []
                for before, after in zip(study["original"]["runs"], study["candidate"]["runs"]):
                    def c1(r):
                        return next(f for f in r["findings"] if f["designator"] == "C1" and f["rule"] == "voltage")
                    item = c1(before)
                    rows.append(dict(input=item["measured"], rating=item["limit"], original=item["ratio"],
                                     severity=item["severity_label"], candidate=c1(after)["ratio"],
                                     new_rating=c1(after)["limit"]))
                evidence["c1"] = sorted(rows, key=lambda r: r["original"])
                require([r["original"] for r in evidence["c1"]] == [0.72, 0.8, 1.04]
                        and evidence["c1"][-1]["candidate"] == 0.65, "Unexpected C1 curve")
                eda = EdaClient()
                copied, _ = prepare_workdir(project, Path(scratch))
                session = eda.open_project(copied)
                try:
                    png = Path(scratch) / "schematic.png"
                    info = eda.invoke(session, ROOT / "demo/export_page.js", {"file": png.as_posix()})
                    require(info["saved"] and info["bytes"] == png.stat().st_size, "Missing page PNG")
                    evidence["page"] = info["page"]
                    (OUT / "page.png").write_bytes(png.read_bytes())
                finally:
                    error = eda.close_session(session)
                    require(not error, error)
            if name == "violation":
                r1 = next(f for f in report["findings"] if f["designator"] == "R1" and f["rule"] == "power")
                evidence["power"] = {k: r1[k] for k in ("measured", "limit", "ratio_text")}
                require(r1["ratio"] == 23.04 and actual["by_severity"]["unknown"] == 2, "Check violation case")
    args = [*CLI, "scan", "--netlist", "examples/study/bus.enet", "--config", "examples/study/config.json",
            "--study", "examples/study/plan.json", "--out", "demo/out/review"]
    host = json.loads(run(*args, "--llm", "host", "--llm-responses", "docs/host-run/ip5306-responses.json"))
    missing = json.loads(run(*args, "--report-name", "missing"))
    trace, = host["llm"]["extractions"]
    evidence["host"] = dict(line=trace["source_lines"]["voltage_max_v"], voltage=trace["values"]["voltage_max_v"],
                            part=trace["part"], source=trace["datasheet"], sha256=trace["text_sha256"],
                            with_source=host["study"]["candidate"]["verdict"],
                            without_source=missing["study"]["candidate"]["verdict"])
    require(evidence["host"]["with_source"] == "pass" and evidence["host"]["without_source"] == "incomplete"
            and trace["values"]["voltage_max_v"] == 6, "Check host evidence")
    mcp = run("demo/show_mcp.py")
    require("verdict=fail" in mcp and "共 8 项" in mcp, "Check MCP")
    evidence["mcp"] = mcp.splitlines()[:3]
    (OUT / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("Verified", OUT)


if __name__ == "__main__":
    main()
