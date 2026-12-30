from __future__ import annotations

from base64 import b64encode
import hashlib
from http.client import HTTPConnection
import io
import json
import math
from pathlib import Path
import threading
from zipfile import ZipFile

import pytest

from margin_sentinel.cli import build_parser
from margin_sentinel.config import DEFAULT_CONFIG
from margin_sentinel.eda import EdaClient, EdaError
from margin_sentinel.netlist import read_netlist
from margin_sentinel.rail_drafts import draft_warnings, infer_rails
from margin_sentinel.recheck import read_review, recheck, verified_review
from margin_sentinel.workbench import Review, SAMPLE, Session, encode, settings
from margin_sentinel.workbench_input import preload, project_review
from margin_sentinel.workbench_server import WorkbenchServer


ROOT = Path(__file__).resolve().parents[1]


def blob(value):
    return b64encode(value if isinstance(value, bytes) else encode(value)).decode()


def files(netlist=SAMPLE, **extra):
    return {"netlist": blob(netlist.read_bytes()), **extra}


def edit(value, note=""):
    return {"volts": value, "note": note}


def result(review):
    return review.current.view["summary"]["by_severity"]


def test_cli_workbench():
    opts = build_parser().parse_args(["workbench", "--no-browser"])
    assert opts.no_browser and opts.command == "workbench"


def test_sample_drives_signed_rails_and_strict_boundaries():
    base = Review.load(None)
    assert base.source["sample"] and not base.edits
    assert base.source["defaults"] == {"GND": [0, "ground alias"]}
    assert base.source["drafts"]["+3V3"]["voltage_v"] == 3.3
    assert result(base) == {"unknown": 7, "violation": 0, "critical": 0, "pass": 0}
    assert base.base.view["best"]["covered"] == 6
    first = base.apply({"BUS": edit(49)})
    assert result(first) == {"unknown": 3, "violation": 1, "critical": 2, "pass": 1}
    power = first.current.view["checks"][0]
    assert (power["designator"], power["ratio_text"]) == ("R1", "101.1%")
    assert power["delta_limit"]["violation_v"] == pytest.approx(math.sqrt(.25 * 9500))
    assert not first.current.view["conflicts"]
    band = next(x for x in first.current.view["intervals"] if x["net"] == "MID")
    assert band["lower"]["v"] == 24 and band["upper"]["v"] == 25
    assert band["lower"]["strict"] and band["upper"]["strict"]
    assert first.apply({"BUS": edit(48)}).current.view["checks"][0]["severity"] == "critical"
    second = first.apply({"BUS": edit(52)})
    proof, = second.current.view["conflicts"]
    assert proof["midpoint"]["lower"]["v"] == 27
    assert set(proof["refs"]) == {"C3", "C4"}
    assert result(second)["unknown"] == 3
    last = second.apply({"BUS": edit(-49), "MID": edit(-24.5), "+3V3": edit(0)})
    assert result(last)["unknown"] == 1
    assert last.current.view["new_violations"] == 1
    assert last.apply({}).current.raw == base.base.raw
    assert first.base is second.base is last.base
    assert not base.edits and result(base)["unknown"] == 7


def test_export_download_can_be_reproduced_offline(tmp_path):
    initial = Review.load(files())
    review = initial.apply({"BUS": edit(52, "假设工况，待核实"), "MID": edit(28)})
    with ZipFile(io.BytesIO(review.bundle())) as z:
        assert z.testzip() is None
        names = z.namelist()
        assert not any("/" in n or "\\" in n or n.endswith((".csv", ".enet")) for n in names)
        lines = z.read("SHA256SUMS.txt").decode().splitlines()
        assert len(lines) == len(names)-1
        for line in lines:
            checksum, name = line.split("  ", 1)
            assert hashlib.sha256(z.read(name)).hexdigest() == checksum
        evidence = json.loads(z.read("evidence.json"))
        assert evidence["edits"]["BUS"]["note"] == "假设工况，待核实"
        assert evidence["source"]["sha256"]["netlist"] == hashlib.sha256(SAMPLE.read_bytes()).hexdigest()
        assert z.read("base.study.json") == initial.base.raw
        assert str(ROOT) not in z.read("base.study.json").decode()
        assert settings(z.read("settings.json")) == initial.config
        z.extractall(tmp_path)
    assert verified_review(tmp_path/"base.study.html")[1] == initial.source["base_sha256"]
    new = recheck(tmp_path/"base.study.json", tmp_path/"重跑", inputs=tmp_path/"inputs.json")
    assert new["study"]["review_sha256"] == evidence["review_sha256"]
    assert read_review(Path(new["study"]["json"])) == read_review(tmp_path/"updated.study.html")
    assert json.loads(review.current.raw)["recheck"]["parent_sha256"] == initial.source["base_sha256"]
    with ZipFile(io.BytesIO(initial.bundle())) as z:
        assert "inputs.json" not in z.namelist() and "updated.study.json" not in z.namelist()


def test_pending_snapshot_tracks_only_current_unknown_checks():
    review = Review.load(None)
    updated = review.apply({"BUS": edit(52, "不应写入任务清单的备注")})
    done = review.apply({"BUS": edit(48), "MID": edit(24), "+3V3": edit(3.3)})
    for r, n in [(review, 7), (updated, 3), (done, 0), (done.apply({}), 7)]:
        with ZipFile(io.BytesIO(r.bundle())) as z:
            raw = z.read("pending.json").decode()
            assert "不应写入任务清单的备注" not in raw and str(ROOT) not in raw
            pending = json.loads(raw)
            assert pending["review_sha256"] == json.loads(z.read("evidence.json"))["review_sha256"]
        assert pending["total"] == 7
        assert pending["unknown"] == len(pending["checks"]) == sum(g["checks"] for g in pending["reasons"]) == n
        assert {c["id"] for c in pending["checks"]} == {
            c["id"] for c in r.current.view["checks"] if c["severity"] == "unknown"
        }
        assert not pending["ratings"]
        assert pending["best"]["covered"] == min(6, n)
    assert {c["designator"] for c in updated.current.pending()["checks"]} == {"C2", "C3", "C4"}


def test_pending_voltages_match_pin_pairs_and_joint_plan():
    path = ROOT / "examples/pins"
    cfg = json.loads((path / "config.json").read_bytes())
    cfg["rails"] = {}
    r = Review.load(files(path / "bench.enet", config=blob(cfg)))
    pending = r.current.pending()
    by_id = {row["id"]: set(row["missing_rails"]) for row in pending["checks"]}
    assert len(by_id) == pending["voltage_checks"] == 9
    assert by_id["pin.VGS:switch"] == {"DRIVE", "RETURN"}
    assert by_id["pin.VDS:switch"] == {"LOAD", "RETURN"}
    assert by_id["voltage:switch"] == {"DRIVE", "RETURN", "LOAD"}
    plan = pending["best"]
    assert sum(nets <= set(plan["nets"]) for nets in by_id.values()) == plan["covered"] == 3
    assert plan["joint"] == 1


def test_pending_ratings_use_exact_identity_and_exclude_other_checks():
    data = json.loads(SAMPLE.read_bytes())
    for key, part in [("upper", "TEST-1"), ("filter", "TEST-1"), ("lower", "TEST-10"), ("logic", "")]:
        props = data["components"][key]["props"]
        del props["Voltage Rating"]
        props["Supplier Part"] = part
        props["Value"] = "100nF"
    review = Review.load({"netlist": blob(data)})
    pending = review.current.pending()
    assert {r["reason"]: r["checks"] for r in pending["reasons"]} == {
        "missing_voltage_rating": 4, "rail_unmapped": 3,
    }
    assert {g["supplier_part"]: set(g["ids"]) for g in pending["ratings"]} == {
        "TEST-1": {"voltage:filter", "voltage:upper"},
        "TEST-10": {"voltage:lower"}, "": {"voltage:logic"},
    }
    assert pending["voltage_checks"] == 3
    assert not any("missing_rails" in c for c in pending["checks"] if c["unknown_reason"] == "missing_voltage_rating")
    post = review.apply({"BUS": edit(48)}).current.pending()
    assert post["unknown"] == 4 and post["ratings"] == pending["ratings"]
    assert not post["best"]["covered"] and not post["voltage_checks"]


def test_real_file_input_with_optional_bom_and_draft_check():
    data = files(ROOT/"examples/offline/demo.enet", bom=blob((ROOT/"examples/offline/demo_bom.csv").read_bytes()))
    base = Review.load(data)
    assert not base.source["sample"] and result(base)["unknown"] == 8
    assert base.base.view["draft_warnings"] == {
        "VIN_48V": {"side": "upper", "boundary_v": "10.0", "strict": True, "steps": 1, "refs": ["R1"]}}
    assert base.source["drafts"]["VIN_48V"]["voltage_v"] == 48
    h = {net: edit(x["voltage_v"]) for net, x in base.source["drafts"].items()}
    assert result(base.apply(h)) == {"unknown": 2, "violation": 2, "critical": 1, "pass": 3}
    configured = Review.load({**data, "config": blob((ROOT/"configs/default.json").read_bytes())})
    assert result(configured) == result(base.apply(h))
    assert configured.source["configured"]["VIN_48V"] == 48
    assert not configured.base.view["draft_warnings"]
    assert configured.apply({"VIN_48V": edit(0)}).current.view["new_unknown"] > 0


@pytest.mark.parametrize("name", ["pins", "operating", "bridge", "paired"])
def test_import_review_configs_and_annotated_pin_pairs(name):
    path = ROOT / "examples" / name
    rev = Review.load(files(path/"bench.enet", config=blob((path/"config.json").read_bytes())))
    assert rev.base.view["summary"]["total"] > 0
    for item in rev.base.view["checks"]:
        assert set(item["nets"]) <= rev.nets
        if item["rule_label"] == "引脚间电压":
            assert len(item["nets"]) <= 2


@pytest.mark.parametrize("config", [
    {"llm": {"mode": "openai"}}, {"part_ratings_cache": {"dir": "private-folder"}},
    {"rail_name_patterns": ["(not a default)"]}, {"_review_defaults": {"BUS": [40, "ground alias"]}},
    {"_corner_resistors": {}}, {"name": []}, {"foo": 0}, [1, 2],
])
def test_reject_external_configuration(config):
    with pytest.raises(ValueError):
        settings(encode(config))


@pytest.mark.parametrize("payload", [
    {"netlist": "invalid input"}, {"netlist": ""}, files(bom=blob(b"not a BOM")),
    files(config=blob(b'{"rails":{},"rails":{}}')), {"netlist": blob({"components": {}})},
    {"netlist": blob({"components": {"u": 1}})}, files(path="foo.enet"), {"bom": blob(b"x")},
])
def test_bad_input_keeps_previous_session(payload):
    s = Session()
    s.request("sample", {"revision": s.revision})
    prev = s.request("state", {})
    with pytest.raises(ValueError):
        s.request("scan", {"revision": s.revision, "files": payload})
    assert s.request("state", {}) == prev


@pytest.mark.parametrize("changes", [
    {"NO_NET": edit(10)}, {"BUS": edit(True)}, {"BUS": edit("0")}, {"BUS": edit(float("nan"))},
    {"BUS": edit(12, "x"*241)}, {"BUS": edit(12, {})}, {"BUS": {"volts": 0}}, [],
])
def test_bad_voltage_edits(changes):
    with pytest.raises(ValueError):
        Review.load(None).apply(changes)


def test_no_duplicate_netlist_keys(tmp_path):
    path = tmp_path/"duplicated.enet"
    path.write_text('{"components":{"a":{"pinInfoMap":{"1":{"net":"GND","net":"BUS"}}}}}')
    with pytest.raises(ValueError, match="duplicate netlist key: net"):
        read_netlist(path)


def test_session_stale_actions_do_not_cross_projects():
    s = Session()
    rev = s.revision
    s.request("sample", {"revision": rev})
    with pytest.raises(ValueError, match="刷新"):
        s.request("apply", {"revision": rev, "edits": {"BUS": edit(48)}})
    s.request("apply", {"revision": s.revision, "edits": {"BUS": edit(48)}})
    assert result(s.review)["critical"] >= 1
    assert s.request("triage", {"revision": s.revision}) == ("html", s.review.current.sheet)
    assert s.request("report", {"revision": s.revision}) == ("html", s.review.current.html)
    assert s.request("bundle", {"revision": s.revision})[0] == "zip"
    s.request("clear", {"revision": s.revision})
    with pytest.raises(ValueError):
        s.request("bundle", {"revision": s.revision})
    s.request("close", {"revision": s.revision})
    assert s.review is None and s.closed
    with pytest.raises(ValueError):
        s.request("state", {})


def output(net, voltage):
    return {"props": {"Designator": "U1", "Output Voltage": voltage},
            "pinInfoMap": {"1": {"net": net, "name": "VOUT"}}}


@pytest.mark.parametrize("bad", ["1.8V–5.5V", False, "2.2~3.3V", True, "9V to 12V", math.inf, "-0V"])
def test_output_drafts_require_single_nonzero_voltage(bad):
    data = infer_rails({"components": {"x": output("OUT", bad)}}, DEFAULT_CONFIG)
    assert data["warnings"] and not data["rails"]


def test_no_rounding_away_conflicts_or_negative_output():
    raw = {"a": output("+3V3", "3.3000001V"), "b": output("-5V", "−5000mV"),
           "c": output("<unconnected>", "12V"), "d": output(" OUT ", "0.5uV")}
    data = infer_rails({"components": raw}, DEFAULT_CONFIG)
    assert set(data["rails"]) == {"-5V", " OUT "}
    assert data["rails"]["-5V"]["voltage_v"] == -5
    assert data["rails"][" OUT "]["voltage_v"] == 5e-7
    assert [r["voltage_v"] for r in data["conflicts"][0]["candidates"]] == [3.3, 3.3000001]


def test_bound_warnings_use_exact_endpoints_and_direction():
    graph = {"intervals": [{"net": "A", "lower": {"v": -5.0, "strict": True, "edge": 0},
                            "upper": {"v": 5.0, "strict": False, "edge": 1}}],
             "edges": [{"end": "GND", "ref": "C1"}, {"start": "GND", "ref": "R2"}]}
    def check(value):
        return draft_warnings({"A": {"voltage_v": value}}, graph)
    assert check(-5)["A"]["side"] == "lower"
    assert not check(5)
    graph["intervals"][0]["upper"]["v_decimal"] = "4.999999999999999999999999"
    assert check(5)["A"]["refs"] == ["R2"]
    graph["intervals"][0]["lower"]["v_decimal"] = "-5.000000000000000001"
    assert not check(-5)


def test_bound_warning_can_follow_two_devices():
    raw = read_netlist(SAMPLE)
    raw["components"] = {k: raw["components"][k] for k in ["upper", "lower"]}
    raw["components"]["upper"]["pinInfoMap"]["2"]["net"] = "+50V"
    r = Review.load({"netlist": blob(raw)})
    proof = r.base.view["draft_warnings"]["+50V"]
    assert proof["steps"] == 2 and proof["refs"] == ["C3", "C4"]
    assert proof["strict"] and result(r)["unknown"] == 2
    assert r.apply({"+50V": edit(50)}).current.view["bound_summary"]["conflicts"] == 1


@pytest.fixture
def http():
    with WorkbenchServer() as server:
        thread = threading.Thread(target=server.run, args=(60,), daemon=True)
        thread.start()

        def send(route="", payload=None, **override):
            headers = {"Origin": server.origin, "X-Margin-Session": server.token,
                       "Content-Type": "application/json", **override}
            conn = HTTPConnection(server.host, timeout=10)
            try:
                content = payload if isinstance(payload, bytes) else encode(payload or {})
                if route:
                    conn.request("POST", "/" + route, content, headers)
                else:
                    conn.request("GET", "/", headers=headers)
                response = conn.getresponse()
                body = response.read()
                assert response.getheader("Cache-Control") == "no-store"
                assert response.getheader("Access-Control-Allow-Origin") is None
                assert response.getheader("X-Frame-Options") == "DENY"
                assert "connect-src 'self'" in response.getheader("Content-Security-Policy")
                return response.status, body
            finally:
                conn.close()
        yield server, send
        server.session.closed = True
        thread.join(3)
        assert not thread.is_alive()


def test_http_download_and_shutdown(http):
    server, send = http
    assert server.server_address[0] == "127.0.0.1"
    status, body = send()
    assert status == 200 and "本机审查台".encode() in body and server.token.encode() not in body
    state = json.loads(send("state")[1])
    assert state["review"] is None
    loaded = json.loads(send("sample", {"revision": state["revision"]})[1])
    rev = loaded["revision"]
    assert send("apply", {"revision": state["revision"], "edits": {}})[0] == 400
    after = json.loads(send("apply", {"revision": rev, "edits": {"BUS": edit(49)}})[1])
    rev = after["revision"]
    with ZipFile(io.BytesIO(send("bundle", {"revision": rev})[1])) as z:
        assert z.read("updated.study.html") == send("report", {"revision": rev})[1]
        assert z.read("triage.html") == send("triage", {"revision": rev})[1]
    assert send("close", {"revision": rev})[0] == 200
    assert server.session.closed and server.session.review is None


@pytest.mark.parametrize("headers", [
    {"Host": "localhost"}, {"Origin": "null"}, {"Origin": "https://example.org"},
    {"X-Margin-Session": "not-the-session"}, {"Content-Type": "text/plain"},
])
def test_http_accepts_only_matching_session(http, headers):
    _, send = http
    assert send("state", **headers)[0] == 403


def test_http_invalid_request_recovery(http):
    server, send = http
    assert send("unknown", {})[0] == 400
    assert send("sample", b'{"revision":null,"revision":"abc"}')[0] == 400
    assert send("scan", b'{invalid')[0] == 400
    assert send("state", b"{}", **{"Content-Length": str(1024**3)})[0] == 413
    assert send("state")[0] == 200 and server.session.review is None


def test_http_idle_close():
    with WorkbenchServer() as server:
        server.run(0)
        assert server.session.review is None


def test_config_and_netlist_on_startup():
    parse = build_parser().parse_args
    assert preload(parse(["workbench"])) is None
    path = ROOT / "examples/offline"
    args = parse(["workbench", str(path / "demo.enet"), "--bom", str(path / "demo_bom.csv"),
                  "--config", str(ROOT / "configs/default.json")])
    review = preload(args)
    assert result(review)["critical"] == 1
    assert review.source["project"] is None
    with pytest.raises(ValueError, match="图纸位置"):
        review.drawings(review.base.view["checks"][0]["id"])


@pytest.mark.parametrize("options", [["--config", "config.json"], ["--board", "A"],
                                      ["sample.enet", "--work-root", "."], ["x.eprj3", "--bom", "y"],
                                      ["missing.enet"], ["old.epro2"]])
def test_invalid_cli_options_do_not_start_editor(monkeypatch, options):
    def unexpected(*args):
        pytest.fail("unexpected editor request")
    monkeypatch.setattr(EdaClient, "_call", unexpected)
    with pytest.raises(ValueError):
        preload(build_parser().parse_args(["workbench", *options]))


def test_wrong_bom_stop_before_scan():
    wrong = blob(b"Designator\tValue\nOTHER99\t10k\n")
    with pytest.raises(ValueError, match="没有匹配的位号"):
        Review.load(files(bom=wrong))


def test_cli_work_root_looks_up_only_its_own_session(tmp_path, monkeypatch):
    client, events = EdaClient(), []
    monkeypatch.setattr(client, "open_editor", lambda: "owned")
    monkeypatch.setattr(client, "_call", lambda args, **kw: events.append(args) or [str(tmp_path)])
    monkeypatch.setattr(client, "close_session", lambda sid: events.append(sid))
    assert client.project_root() == tmp_path.resolve()
    assert events[0][:3] == ["invoke", "--session", "owned"] and events[-1] == "owned"
    monkeypatch.setattr(client, "_call", lambda *a, **kw: [])
    with pytest.raises(EdaError):
        client.project_root()
    assert events.count("owned") == 2


def test_project_guard_prevents_recursive_copies(tmp_path):
    project = tmp_path / "test.eprj3"
    project.mkdir()
    with pytest.raises(ValueError, match="工程以外"):
        project_review(project, work_root=project)


def test_workbench_snapshot_uses_profile_threshold_and_operating_boundary():
    config = {"severity": {"critical_at": .753, "violation_at": .95}}
    rev = Review.load(files(config=blob(config))).apply({"BUS": edit(48)})
    power = next(r for r in rev.current.view["checks"] if r["id"] == "power:bleed")
    assert "临界线 75.3%，违规线 95%" in power["basis"] and power["severity"] == "violation"


def test_public_workbench_evidence_matches_cli_and_bounds():
    from scripts.benchmark_boards import SAMPLES, VIEWER_REVISION, cache_hash
    data = json.loads((ROOT / "docs/workbench-benchmark.json").read_text(encoding="utf-8"))
    assert data["viewer_commit"] == VIEWER_REVISION
    assert data["cache_sha256"] == cache_hash()
    rows = data["cases"]
    assert set(rows) == set(SAMPLES)
    assert sum(x["pages"] for x in rows.values()) == 71
    assert sum(x["components"] for x in rows.values()) == 2225
    assert sum(x["checks"] for x in rows.values()) == 3210
    for row in rows.values():
        total = row["checks"]
        assert row["download_replayed"] and row["browser"]["before"] == row["browser"]["after"] == total
        assert row["before"]["unknown"] == total
        for key in ("example", "basic_trial", "draft_trial"):
            case = row[key]
            assert sum(case["after"].values()) == total
            assert total - case["after"]["unknown"] == case["resolved"] - case["new_unknown"]
            assert case["after"]["violation"] == case["new_violations"]
    assert sum(x["example"]["resolved"] for x in rows.values()) == 103
    for key, proposals, resolved in [("basic_trial", 6, 20), ("draft_trial", 22, 110)]:
        assert sum(x[key]["proposed"] for x in rows.values()) == proposals
        assert sum(x[key]["resolved"] for x in rows.values()) == resolved


def test_divider_trial_is_read_only_and_bound_to_current_snapshot():
    session = Session()
    session.request("scan", {"revision": session.revision, "files": files(ROOT/"examples/divider/bench.enet")})
    before = session.request("state", {})
    args = {"revision": session.revision, "net": "USB_VBUS", "rails": {"+5V": 5, "GND": 0},
            "load_ohm": 100000, "min_v": 3, "assume_high_z": True}
    result = json.loads(session.request("divider", args)[1])["experiment"]
    assert result["trials"][5]["mid_v"] == pytest.approx(100/33)
    assert result["load_limit"]["corner"] == "+1/-1" and result["mapped_v"] is None
    for change in ({"assume_high_z": False}, {"assume_high_z": 1}, {"net": "other"}, {"rails": {}},
                   {"rails": {"+5V": 5, "GND": None}}, {"ngspice": "not-allowed"}, {"min_v": -10},
                   {"load_ohm": 0}, {"load_ohm": float("inf")}, {"load_ohm": True}):
        with pytest.raises(ValueError):
            session.request("divider", {**args, **change})
    assert before == session.request("state", {})
    session.request("apply", {"revision": session.revision, "edits": {"USB_VBUS": edit(3.2)}})
    with pytest.raises(ValueError, match="更新"):
        session.request("divider", args)
    args["revision"] = session.revision
    followup = json.loads(session.request("divider", args)[1])["experiment"]
    assert followup["mapped_v"] == 3.2
    assert followup["trials"][5]["delta_from_mapped_v"] == pytest.approx(100/33 - 3.2)
