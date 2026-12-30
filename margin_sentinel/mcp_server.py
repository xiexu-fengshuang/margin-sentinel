"""Minimal MCP stdio server exposing the margin-sentinel review tools.

The server speaks newline-delimited JSON-RPC 2.0 on stdin/stdout, which is the
MCP stdio transport, and has no third-party dependencies. It exists so an agent
host (Qoder, Claude Code, Codex, ...) can call the review directly instead of
shelling out and re-parsing CLI output.

Run it with ``python -m margin_sentinel.mcp_server`` or the ``margin-sentinel-mcp``
console script, and register it in the host's MCP configuration.

Tool execution errors are returned as ``isError`` results so the model can react
to them; only malformed calls produce JSON-RPC errors. Nothing is ever written
to stdout except protocol messages: stdout is redirected to stderr while a tool
runs, so a stray ``print`` in a dependency cannot corrupt the stream.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable, TextIO

from . import __version__
from .eda import EdaClient, EdaError
from .llm import list_vendors, llm_modes
from .pipeline import scan_netlist, scan_project
from .schematic import locate
from .recheck import recheck
from .triage import triage
from .study import BASE

SERVER_NAME = "margin-sentinel"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# A connected host should supply its own answers, never spawn another Codex session.
_LLM_ENUM = [name for name in llm_modes() if name != "codex"]
_RAIL_SCHEMA = {
    "type": "object",
    "description": "网络名到电压上限的映射，例如 {\"$1N17\": 3.9, \"VBAT\": 4.2}",
    "additionalProperties": {"type": "number"},
}
_COMMON_SCAN_PROPERTIES: dict[str, Any] = {
    "config": {"type": "string", "description": "规则配置 JSON 路径（默认 configs/default.json）"},
    "out_dir": {"type": "string", "description": "报告输出目录（默认 reports）"},
    "report_name": {"type": "string", "description": "报告文件名（不含扩展名）"},
    "llm": {
        "type": "string",
        "enum": _LLM_ENUM,
        "description": "LLM 模式，默认 none；厂商模式需要对应环境变量里的密钥",
    },
    "llm_model": {"type": "string", "description": "厂商模式下的精确模型名称"},
    "llm_base_url": {"type": "string", "description": "覆盖厂商端点（网关或中转）"},
    "llm_api_key_env": {"type": "string", "description": "存放密钥的环境变量名"},
    "datasheets": {"type": "string", "description": "仅在此本地目录匹配料号或型号的 TXT、Markdown 或 PDF 手册，厂商模式会发送匹配的手册摘录"},
    "llm_requests_out": {"type": "string", "description": "host 模式待处理请求的 JSON 输出路径"},
    "llm_responses": {"type": "string", "description": "host 模式的抽取响应 JSON 路径"},
    "review": {"type": "boolean", "description": "保存可离线补录电压和复验的基准审查，与 redact 互斥"},
    "study": {"type": "string", "description": "工况、独立边界与候选额定值 JSON 路径，另返回最坏工况统计和交互报告，与 redact 互斥"},
    "rails": _RAIL_SCHEMA,
    "redact": {"type": "boolean", "description": "省略器件表、网络与 rail 映射，只保留结论与 findings"},
    "no_topology": {"type": "boolean", "description": "关闭串联拓扑电流估算"},
    "include_findings": {"type": "boolean", "description": "是否在返回里附带 findings 明细（默认 true）"},
    "include_markdown": {"type": "boolean", "description": "是否附带完整 Markdown 报告（默认 false）"},
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "margin_sentinel_scan_netlist",
        "title": "审查导出的网表（离线）",
        "description": (
            "对嘉立创 EDA 导出的 .enet 网表（可选 BOM CSV）做耐压/功率/电流降额审查，"
            "写出 JSON 与 Markdown 报告并返回结论。不需要 lceda-pro，也不访问网络（llm=none 时）。"
            "无法判定的项目会列为 unknown（待人工确认），不会当作通过。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "netlist": {"type": "string", "description": "JLCEDA 导出的 .enet 网表路径"},
                "bom": {"type": "string", "description": "与网表一起导出的 BOM CSV 路径"},
                **_COMMON_SCAN_PROPERTIES,
            },
            "required": ["netlist"],
            "additionalProperties": False,
        },
    },
    {
        "name": "margin_sentinel_scan_project",
        "title": "审查 .eprj3 工程（需要 lceda-pro）",
        "description": (
            "通过 lceda-pro headless 打开 .eprj3 文件夹工程，导出网表与 BOM 后执行同样的审查。"
            "需要本机已安装编辑器命令行与可用显示（Xvfb）；不满足时请改用 margin_sentinel_scan_netlist。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "board": {"type": "string", "description": "多板工程需指定准确的板名，每次只审查一块板"},
                "schematic": {"type": "boolean", "description": "在报告中嵌入完整原理图和定位信息，与 redact 互斥"},
                "project": {"type": "string", "description": ".eprj3 文件夹工程路径"},
                "eda_user": {"type": "string", "description": "运行编辑器的系统用户（默认 user）"},
                "display": {"type": "string", "description": "headless 编辑器使用的 X display（默认 :1）"},
                "eda_binary": {"type": "string", "description": "编辑器命令行可执行文件名（默认 lceda-pro）"},
                "work_root": {"type": "string", "description": "临时工程副本目录"},
                "keep_work": {"type": "boolean", "description": "保留临时工程副本与导出文件"},
                **_COMMON_SCAN_PROPERTIES,
            },
            "required": ["project"],
            "additionalProperties": False,
        },
    },
    {
        "name": "margin_sentinel_triage",
        "title": "列出缺失资料、反算压差并检查未知网络的约束冲突",
        "description": "从同版本审查快照列出待核实的网络电压和料号资料，比较最多两条电压能补齐的输入，反算两端阻容阈值，合并指定引脚约束，给出未知电位的必要区间或冲突证据。仅对该工况成立，不得据此补写电压或判定安全。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report": {"type": "string", "description": "原始 .study.html 或 .study.json"},
                "condition": {"type": "string", "description": "工况名，默认基准"},
                "candidate": {"type": "boolean", "description": "改用候选额定值"},
                "net": {"type": "string", "description": "精确网名。只收取该网络的推导路径、关联检查、补录搭配及全局统计，报告仍含全量数据"},
                "out_dir": {"type": "string"},
            },
            "required": ["report"],
            "additionalProperties": False,
        },
    },
    {
        "name": "margin_sentinel_recheck",
        "title": "离线复算审查快照",
        "description": "对同版本 .study.json 或 .study.html 补录网络电压或替换工况计划，返回新报告、变化摘要和原方案最坏结论。不会连接 EDA 或模型。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report": {"type": "string"},
                "inputs": {"type": "string", "description": "匹配原报告的补录 JSON 文件"},
                "rails": _RAIL_SCHEMA,
                "study": {"type": "string", "description": "新的工况与候选计划路径，会替换原计划"},
                "out_dir": {"type": "string"},
            },
            "required": ["report"],
            "additionalProperties": False,
        },
    },
    {
        "name": "margin_sentinel_locate",
        "title": "定位原理图器件",
        "description": "按位号查询 .study.json 或 .study.html。仅指定 session 时切换该会话的图页、选择和缩放，不保存工程。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report": {"type": "string", "description": "启用 schematic 的 .study.json 或 .study.html 路径"},
                "ref": {"type": "string", "description": "位号，如 C1"},
                "unit": {"type": "string", "description": "分单元器件的子部件名，缺省时离线列出所有位置"},
                "session": {"type": "string", "description": "可选，已打开的编辑器会话 ID"},
                "eda_binary": {"type": "string"},
                "eda_user": {"type": "string"},
                "display": {"type": "string"},
            },
            "required": ["report", "ref"],
            "additionalProperties": False,
        },
    },
    {
        "name": "margin_sentinel_doctor",
        "title": "检查编辑器命令行环境",
        "description": "检查 lceda-pro / easyeda-pro 是否可用，返回结构化结果；失败时 ok 为 false 而不是抛错。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "eda_user": {"type": "string"},
                "display": {"type": "string"},
                "eda_binary": {"type": "string"},
                "probe": {"type": "boolean", "description": "新建临时无界面会话，验证版本与连接后关闭"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "margin_sentinel_list_vendors",
        "title": "列出支持的模型厂商",
        "description": "返回已实现适配器的厂商、协议、默认模型与密钥环境变量；不发起任何网络请求。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "protocol": {
                    "type": "string",
                    "enum": ["openai_compat", "anthropic", "google", "cohere"],
                }
            },
            "additionalProperties": False,
        },
    },
]


class ToolError(ValueError):
    """A tool call that cannot run as requested (reported as an isError result)."""


def _require_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f"参数 {key} 必须是非空字符串")
    return value


def _optional_str(args: dict[str, Any], key: str) -> str | None:
    value = args.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f"参数 {key} 必须是非空字符串或省略")
    return value


def _optional_bool(args: dict[str, Any], key: str, default: bool = False) -> bool:
    value = args.get(key, default)
    if not isinstance(value, bool):
        raise ToolError(f"参数 {key} 必须是布尔值")
    return value


def _rails(args: dict[str, Any]) -> dict[str, float] | None:
    value = args.get("rails")
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ToolError("参数 rails 必须是 {网络名: 电压} 对象")
    rails: dict[str, float] = {}
    for net, volts in value.items():
        if not isinstance(net, str) or not net.strip():
            raise ToolError("rails 的网络名必须是非空字符串")
        if isinstance(volts, bool) or not isinstance(volts, (int, float)):
            raise ToolError(f"rails[{net}] 必须是数字")
        try:
            number = float(volts)
        except OverflowError as exc:
            raise ToolError(f"rails[{net}] 超出可表示范围") from exc
        if not math.isfinite(number):
            raise ToolError(f"rails[{net}] 必须是有限数值")
        rails[net] = number
    return rails


def _scan_common(args: dict[str, Any]) -> dict[str, Any]:
    mode = _optional_str(args, "llm") or "none"
    if mode.lower() == "codex":
        raise ValueError("codex exec is CLI-only. Use llm=host for Codex over MCP.")
    return {
        "config_path": Path(_optional_str(args, "config")) if args.get("config") else None,
        "out_dir": Path(args.get("out_dir") or "reports"),
        "datasheets": Path(_optional_str(args, "datasheets")) if args.get("datasheets") is not None else None,
        "llm_requests_out": (Path(_optional_str(args, "llm_requests_out"))
                             if args.get("llm_requests_out") is not None else None),
        "llm_responses": Path(_optional_str(args, "llm_responses")) if args.get("llm_responses") is not None else None,
        "llm_mode": mode,
        "report_name": _optional_str(args, "report_name"),
        "rewrite_suggestions": False,
        "review": _optional_bool(args, "review"),
        "study_path": Path(_optional_str(args, "study")) if args.get("study") is not None else None,
        "rail_overrides": _rails(args),
        "redact": _optional_bool(args, "redact"),
        "llm_model": _optional_str(args, "llm_model"),
        "llm_base_url": _optional_str(args, "llm_base_url"),
        "llm_api_key_env": _optional_str(args, "llm_api_key_env"),
        "disable_topology": _optional_bool(args, "no_topology"),
    }


def _scan_payload(result: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    report = result["report"]
    payload: dict[str, Any] = {
        "ok": True,
        "verdict": report["summary"]["verdict"],
        "summary": report["summary"],
        "json": str(result["json_path"]),
        "markdown_path": str(result["markdown_path"]),
        "llm": report["llm"],
        "warnings": report["warnings"],
        "diagnostics": report.get("diagnostics", {}),
    }
    if "study" in result:
        payload["study"] = result["study"]
        payload["baseline"] = payload["summary"]
        payload["summary"] = result["study"]["original"]
        payload["verdict"] = payload["summary"]["verdict"]
    if _optional_bool(args, "include_findings", True):
        payload["findings"] = (result["study_findings"] if "study" in result else report["findings"])
    if _optional_bool(args, "include_markdown"):
        payload["markdown"] = result["markdown"]
    return payload


def _tool_scan_netlist(args: dict[str, Any]) -> dict[str, Any]:
    netlist = Path(_require_str(args, "netlist"))
    bom = _optional_str(args, "bom")
    result = scan_netlist(
        netlist=netlist,
        bom=Path(bom) if bom else None,
        **_scan_common(args),
    )
    return _scan_payload(result, args)


def _tool_scan_project(args: dict[str, Any]) -> dict[str, Any]:
    project = Path(_require_str(args, "project"))
    work_root = _optional_str(args, "work_root")
    result = scan_project(
        project=project,
        schematic=_optional_bool(args, "schematic"),
        board=_optional_str(args, "board"),
        eda_user=args.get("eda_user") or "user",
        display=args.get("display") or ":1",
        eda_binary=_optional_str(args, "eda_binary"),
        work_root=Path(work_root) if work_root else None,
        keep_work=_optional_bool(args, "keep_work"),
        display_path=str(project),
        **_scan_common(args),
    )
    return _scan_payload(result, args)


def _tool_triage(args: dict[str, Any]) -> dict[str, Any]:
    return triage(Path(_require_str(args, "report")), Path(_optional_str(args, "out_dir") or "reports"),
                  condition=_optional_str(args, "condition") or BASE, candidate=_optional_bool(args, "candidate"),
                  net=_optional_str(args, "net"))


def _tool_recheck(args: dict[str, Any]) -> dict[str, Any]:
    inputs = _optional_str(args, "inputs")
    study = _optional_str(args, "study")
    return recheck(Path(_require_str(args, "report")), Path(_optional_str(args, "out_dir") or "reports"),
                   rails=_rails(args), inputs=Path(inputs) if inputs else None,
                   study=Path(study) if study else None)


def _tool_locate(args: dict[str, Any]) -> dict[str, Any]:
    return locate(Path(_require_str(args, "report")), _require_str(args, "ref"),
                  _optional_str(args, "session"), unit=_optional_str(args, "unit"), binary=_optional_str(args, "eda_binary"),
                  user=_optional_str(args, "eda_user") or "user", display=_optional_str(args, "display") or ":1")


def _tool_doctor(args: dict[str, Any]) -> dict[str, Any]:
    client = EdaClient(
        binary=_optional_str(args, "eda_binary"),
        user=args.get("eda_user") or "user",
        display=args.get("display") or ":1",
    )
    try:
        version = client.version()
        doctor = client.probe() if _optional_bool(args, "probe") else client.doctor()
    except EdaError as exc:
        return {"ok": False, "binary": client.binary, "error": str(exc)}
    return {"ok": True, "binary": client.binary, "version": version, "doctor": doctor}


def _tool_list_vendors(args: dict[str, Any]) -> dict[str, Any]:
    vendors = list_vendors()
    protocol = _optional_str(args, "protocol")
    if protocol:
        vendors = [vendor for vendor in vendors if vendor["protocol"] == protocol]
    return {"ok": True, "modes": _LLM_ENUM, "count": len(vendors), "vendors": vendors}


TOOL_IMPLEMENTATIONS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "margin_sentinel_scan_netlist": _tool_scan_netlist,
    "margin_sentinel_scan_project": _tool_scan_project,
    "margin_sentinel_triage": _tool_triage,
    "margin_sentinel_recheck": _tool_recheck,
    "margin_sentinel_locate": _tool_locate,
    "margin_sentinel_doctor": _tool_doctor,
    "margin_sentinel_list_vendors": _tool_list_vendors,
}


def _text_result(payload: dict[str, Any], is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
        "isError": is_error,
    }


class MCPServer:
    """Newline-delimited JSON-RPC 2.0 server for the MCP stdio transport."""

    tools = TOOLS
    handlers = TOOL_IMPLEMENTATIONS

    def __init__(self, stdin: TextIO | None = None, stdout: TextIO | None = None):
        self.stdin = stdin if stdin is not None else sys.stdin
        self.stdout = stdout if stdout is not None else sys.stdout

    # -- protocol ----------------------------------------------------------
    def handle(self, message: Any) -> dict[str, Any] | None:
        if not isinstance(message, dict):
            return self._error(None, INVALID_REQUEST, "request must be a JSON object")
        method = message.get("method")
        message_id = message.get("id")
        if not isinstance(method, str):
            return self._error(message_id, INVALID_REQUEST, "request is missing a string method")
        if "id" not in message or message_id is None:
            # Notifications never get a response.
            return None
        params = message.get("params")
        if params is not None and not isinstance(params, dict):
            return self._error(message_id, INVALID_PARAMS, "params must be an object")
        params = params or {}
        try:
            if method == "initialize":
                return self._ok(message_id, self._initialize(params))
            if method == "ping":
                return self._ok(message_id, {})
            if method == "tools/list":
                return self._ok(message_id, {"tools": self.tools})
            if method == "tools/call":
                return self._ok(message_id, self._call_tool(params))
        except _InvalidParams as exc:
            return self._error(message_id, INVALID_PARAMS, str(exc))
        except Exception as exc:  # a protocol-level failure must not kill the server
            return self._error(message_id, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
        return self._error(message_id, METHOD_NOT_FOUND, f"unknown method: {method}")

    def serve(self) -> int:
        for line in self.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as exc:
                self._write(self._error(None, PARSE_ERROR, f"invalid JSON: {exc}"))
                continue
            if isinstance(message, list):
                responses = [response for response in (self.handle(item) for item in message) if response]
                if responses:
                    self._write(responses)
                continue
            response = self.handle(message)
            if response is not None:
                self._write(response)
        return 0

    # -- internals ---------------------------------------------------------
    def _initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": __version__},
            "instructions": (
                "裕量哨兵：审查嘉立创 EDA 原理图的耐压/功率/电流降额裕量。"
                "先调用 margin_sentinel_doctor 判断能否直接审查 .eprj3；"
                "不能时改用 margin_sentinel_scan_netlist 审查导出的 .enet 网表。"
                "unknown（待人工确认）不是通过，必须在结论里单列。"
            ),
        }

    def _call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or name not in self.handlers:
            raise _InvalidParams(f"unknown tool: {name}")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            raise _InvalidParams("arguments must be an object")
        # Argument problems are returned as tool errors, not protocol errors, so
        # the model can read the message and retry with a corrected call.
        allowed = set(self._tool_schema(name)["properties"])
        unknown = sorted(set(args) - allowed)
        if unknown:
            return _text_result(
                {"ok": False, "tool": name, "error": f"unknown argument(s): {unknown}"}, True
            )
        # Keep the protocol stream clean even if a tool prints something.
        real_stdout = sys.stdout
        sys.stdout = sys.stderr
        try:
            payload = self.handlers[name](args)
        except (ToolError, ValueError, EdaError, RuntimeError, OSError) as exc:
            return _text_result({"ok": False, "tool": name, "error": f"{type(exc).__name__}: {exc}"}, True)
        finally:
            sys.stdout = real_stdout
        return _text_result(payload)

    def _tool_schema(self, name: str) -> dict[str, Any]:
        for tool in self.tools:
            if tool["name"] == name:
                return tool["inputSchema"]
        raise _InvalidParams(f"unknown tool: {name}")

    def _ok(self, message_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": message_id, "result": result}

    def _error(self, message_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}

    def _write(self, payload: Any) -> None:
        self.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.stdout.flush()


class _InvalidParams(ValueError):
    """A malformed tools/call request."""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="margin-sentinel-mcp",
        description="MCP stdio server exposing the margin-sentinel review tools",
    )
    parser.add_argument("--list-tools", action="store_true", help="print the tool definitions as JSON and exit")
    args = parser.parse_args(argv)
    # The protocol is UTF-8 JSON; a Windows console default (GBK) would mangle
    # Chinese paths and findings.
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    if args.list_tools:
        print(json.dumps({"tools": TOOLS}, ensure_ascii=False, indent=2))
        return 0
    return MCPServer().serve()


if __name__ == "__main__":
    raise SystemExit(main())
