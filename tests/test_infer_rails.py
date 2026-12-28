from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location(
    "infer_rails", ROOT / "scripts" / "infer_rails.py"
)
assert _spec is not None and _spec.loader is not None
infer_rails_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(infer_rails_module)

infer_rails = infer_rails_module.infer_rails
build_config_snippet = infer_rails_module.build_config_snippet

CFG = {
    "rail_name_patterns": [
        r"^(?:VCC|VDD|VIN|VBUS|VSYS|VOUT|VREF|\+)?[_-]?(\d+)V(\d+)$",
        r"^(?:VCC|VDD|VIN|VBUS|VSYS|VOUT|VREF|\+)?[_-]?(\d+(?:\.\d+)?)V$",
    ]
}


def _netlist(components: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"version": "2.0.0", "components": components}


def _component(
    designator: str,
    pins: dict[str, str | None],
    *,
    pin_names: dict[str, str] | None = None,
    **props: Any,
) -> dict[str, Any]:
    pin_names = pin_names or {}
    pin_info = {}
    for number, net in pins.items():
        pin_info[str(number)] = {
            "name": pin_names.get(str(number), str(number)),
            "number": str(number),
            "net": net,
        }
    return {
        "props": {"Designator": designator, **props},
        "pinInfoMap": pin_info,
    }


def _rail(result: dict[str, Any], net: str) -> dict[str, Any]:
    return result["rails"][net]


def test_net_name_patterns_infer_rails_and_skip_ground_and_signals():
    data = _netlist(
        {
            "c1": _component("C1", {"1": "GND", "2": "3V3"}),
            "c2": _component("C2", {"1": "GND", "2": "+5V"}),
            "c3": _component("C3", {"1": "GND", "2": "VCC_12V"}),
            "c4": _component("C4", {"1": "GND", "2": "SIGNAL"}),
        }
    )

    result = infer_rails(data, CFG, source_netlist="board.enet")

    assert list(result["rails"]) == ["+5V", "3V3", "VCC_12V"]
    assert _rail(result, "+5V")["voltage_v"] == 5.0
    assert _rail(result, "3V3")["voltage_v"] == 3.3
    assert _rail(result, "VCC_12V")["voltage_v"] == 12.0
    assert _rail(result, "3V3")["confidence"] == 0.9
    assert _rail(result, "3V3")["evidence"][0]["source"] == "net_name"
    assert "GND" not in result["rails"]
    assert "SIGNAL" not in result["rails"]
    assert result["conflicts"] == []
    assert result["warnings"] == []


def test_output_voltage_property_maps_to_output_pin_net():
    data = _netlist(
        {
            "u1": _component(
                "U1",
                {"1": "+5V", "2": "GND", "5": "3V3"},
                pin_names={"1": "VIN", "2": "VSS", "5": "VOUT"},
                **{"Output Voltage": "3.3V", "Manufacturer Part": "LDO1"},
            )
        }
    )

    result = infer_rails(data, CFG)
    rail = _rail(result, "3V3")

    assert rail["voltage_v"] == 3.3
    assert rail["confidence"] == 0.95
    assert [item["source"] for item in rail["evidence"]] == [
        "net_name",
        "component_output_voltage",
    ]
    property_evidence = rail["evidence"][1]
    assert property_evidence["designator"] == "U1"
    assert property_evidence["property"] == "Output Voltage"
    assert property_evidence["pin"] == "5 (VOUT)"
    assert "VOUT" in property_evidence["detail"]


def test_output_voltage_without_output_pin_is_not_guessed():
    data = _netlist(
        {
            "u1": _component(
                "U1",
                {"1": "N1", "2": "GND"},
                **{"Output Voltage": "1.8V"},
            )
        }
    )

    result = infer_rails(data, CFG)

    assert "N1" not in result["rails"]
    assert result["conflicts"] == []
    assert any("找不到输出引脚" in warning for warning in result["warnings"])


def test_output_pin_without_net_is_not_guessed():
    data = _netlist(
        {
            "u1": _component(
                "U1",
                {"1": "N1", "5": None},
                pin_names={"1": "VIN", "5": "VOUT"},
                **{"Output Voltage": "1.8V"},
            )
        }
    )

    result = infer_rails(data, CFG)

    assert result["rails"] == {}
    assert any("未连接网络" in warning for warning in result["warnings"])


def test_conflicting_sources_are_reported_and_not_resolved():
    data = _netlist(
        {
            "u1": _component(
                "U1",
                {"1": "+5V", "5": "5V"},
                pin_names={"1": "VIN", "5": "VOUT"},
                **{"Output Voltage": "12V"},
            )
        }
    )

    result = infer_rails(data, CFG)

    assert "5V" not in result["rails"]
    assert len(result["conflicts"]) == 1
    conflict = result["conflicts"][0]
    assert conflict["net"] == "5V"
    assert [candidate["voltage_v"] for candidate in conflict["candidates"]] == [5.0, 12.0]
    assert [candidate["confidence"] for candidate in conflict["candidates"]] == [0.9, 0.95]


def test_no_candidate_returns_empty_sections():
    data = _netlist({"r1": _component("R1", {"1": "SIG_A", "2": "SIG_B"})})

    result = infer_rails(data, CFG)

    assert result["rails"] == {}
    assert result["conflicts"] == []
    assert result["warnings"] == []


def test_voltage_units_are_parsed_for_properties():
    data = _netlist(
        {
            "u1": _component(
                "U1",
                {"1": "GND", "5": "N500"},
                pin_names={"1": "GND", "5": "OUT"},
                **{"Output Voltage": "500 mV"},
            ),
            "u2": _component(
                "U2",
                {"1": "GND", "5": "N33"},
                pin_names={"1": "GND", "5": "OUTPUT"},
                **{"输出电压": "3.3 V"},
            ),
        }
    )

    result = infer_rails(data, CFG)

    assert _rail(result, "N500")["voltage_v"] == 0.5
    assert _rail(result, "N33")["voltage_v"] == 3.3


def test_power_symbol_voltage_is_a_lower_confidence_candidate():
    data = _netlist(
        {
            "#PWR01": {
                "props": {
                    "Designator": "#PWR01",
                    "Type": "电源符号",
                    "Value": "12V",
                },
                "pinInfoMap": {
                    "1": {"name": "1", "number": "1", "net": "VBUS"}
                },
            }
        }
    )

    result = infer_rails(data, CFG)
    rail = _rail(result, "VBUS")

    assert rail["voltage_v"] == 12.0
    assert rail["confidence"] == 0.8
    assert rail["evidence"][0]["source"] == "power_symbol"


def test_multiple_output_pins_are_not_auto_mapped():
    data = _netlist(
        {
            "u1": _component(
                "U1",
                {"5": "OUT_A", "6": "OUT_B"},
                pin_names={"5": "VOUT", "6": "OUT"},
                **{"Output Voltage": "5V"},
            )
        }
    )

    result = infer_rails(data, CFG)

    assert result["rails"] == {}
    assert any("多个输出网络" in warning for warning in result["warnings"])


def test_invalid_output_voltage_is_reported():
    data = _netlist(
        {
            "u1": _component(
                "U1",
                {"5": "OUT_A"},
                pin_names={"5": "VOUT"},
                **{"Output Voltage": "not-a-voltage"},
            )
        }
    )

    result = infer_rails(data, CFG)

    assert result["rails"] == {}
    assert any("无法解析为电压" in warning for warning in result["warnings"])


def test_custom_rail_name_patterns_are_used():
    cfg = {"rail_name_patterns": [r"^RAIL_(\d+)V$"]}
    data = _netlist({"r1": _component("R1", {"1": "RAIL_9V", "2": "GND"})})

    result = infer_rails(data, cfg)

    assert result["rails"]["RAIL_9V"]["voltage_v"] == 9.0


def test_output_order_is_deterministic():
    components = {
        "z": _component("Z1", {"1": "9V", "2": "GND"}),
        "a": _component("A1", {"1": "1V8", "2": "GND"}),
        "m": _component("M1", {"1": "5V", "2": "GND"}),
    }

    first = infer_rails(_netlist(components), CFG)
    second = infer_rails(_netlist(dict(reversed(list(components.items())))), CFG)

    assert list(first["rails"]) == ["1V8", "5V", "9V"]
    assert first["rails"] == second["rails"]


def test_cli_writes_draft_and_paste_ready_snippet(tmp_path, capsys):
    netlist = tmp_path / "board.enet"
    netlist.write_text(
        json.dumps(_netlist({"r1": _component("R1", {"1": "5V", "2": "GND"})})),
        encoding="utf-8",
    )
    out = tmp_path / "draft.json"
    snippet = tmp_path / "snippet.json"

    code = infer_rails_module.main(
        [
            "--netlist",
            str(netlist),
            "--out",
            str(out),
            "--config-snippet",
            str(snippet),
        ]
    )

    assert code == 0
    draft = json.loads(out.read_text(encoding="utf-8"))
    assert draft["rails"]["5V"]["voltage_v"] == 5.0
    assert json.loads(snippet.read_text(encoding="utf-8")) == {"rails": {"5V": 5.0}}
    assert build_config_snippet(draft) == {"rails": {"5V": 5.0}}
    assert "未经人工确认" in capsys.readouterr().err


def test_cli_config_snippet_without_path_prints_snippet(tmp_path, capsys):
    netlist = tmp_path / "board.enet"
    netlist.write_text(
        json.dumps(_netlist({"r1": _component("R1", {"1": "5V", "2": "GND"})})),
        encoding="utf-8",
    )

    code = infer_rails_module.main(
        ["--netlist", str(netlist), "--out", str(tmp_path / "draft.json"), "--config-snippet"]
    )

    captured = capsys.readouterr()
    assert code == 0
    assert '"rails"' in captured.out
    assert '"5V": 5.0' in captured.out
    assert "未经人工确认" in captured.err


@pytest.mark.parametrize("net,expected", [
    ("+3V3_DUAL", 3.3), ("+5V_STBY", 5), ("-5V_AUX", -5), ("vcc1p05_proc", 1.05),
    ("+VCCPRIM_1P8V", 1.8), ("VDD_1.8V_IO", 1.8), ("+0P82V_STANDBY", 0.82),
    ("3V3_MAIN", 3.3), ("+VCC1P8_PROC", 1.8), ("+3P3V_ALW", 3.3),
])
def test_domain_hints_are_opt_in_and_never_guess_in_scan(net, expected):
    from margin_sentinel.rules import rail_voltage
    data = _netlist({"r": _component("R1", {"1": net, "2": "GND"})})
    assert net not in infer_rails(data, CFG)["rails"]
    result = infer_rails(data, CFG, domain_hints=True)["rails"][net]
    assert result["voltage_v"] == expected
    assert result["evidence"][0]["source"] == "domain_name"
    assert rail_voltage(net, CFG)[0] is None


@pytest.mark.parametrize("net", [
    "+3V3_DUAL_EN", "+1P8V_ALW_PGD", "+3P3V_ALW_PGD", "+VCC1P05_PROC_EN",
    "+VCC1P8_PROC_PGD", "5VSB_CTRL", "+V0P82A_PWRGD", "+VCCCORE", "+VDD2_EDGECAP",
    "5V_EN", "12V_OK", "V12MOS", "+3V3_ADC", "P5V_A", "+VCCPRIM_P82V", "USB5V",
    "+VCCIN_AUX_CPU", "3V3_5V", "-12V_FB", "1V8/SNS", "3VA", "AUX_3V3",
    " +3 V3_EN", "+-1P8V", "#3V3", "0V_AUX", "VCC", "5V_UNKNOWN",
])
def test_control_signals_domains_and_ambiguous_numbers_abstain(net):
    data = _netlist({"r": _component("R1", {"1": net, "2": "GND"})})
    assert not infer_rails(data, CFG, domain_hints=True)["rails"]


def test_domain_property_conflict_keeps_both_sources():
    name = "+3V3_DUAL"
    data = _netlist({"u": _component("U1", {"1": name}, pin_names={"1": "OUT"},
                                     **{"Output Voltage": "1.8V"})})
    before = infer_rails(data, CFG)
    assert before["rails"][name]["voltage_v"] == 1.8
    current = infer_rails(data, CFG, domain_hints=True)
    assert not current["rails"]
    assert [item["voltage_v"] for item in current["conflicts"][0]["candidates"]] == [1.8, 3.3]
