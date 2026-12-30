# MCP 服务器（margin-sentinel-mcp）

`margin_sentinel/mcp_server.py` 是一个零依赖的 MCP stdio 服务器，把裕量哨兵的审查能力直接暴露给支持 MCP 的 Agent 宿主（Qoder、Claude Code、Codex 等）。它与 [`SKILL.md`](../SKILL.md) 是两种互补的接入方式：

| 接入方式 | 适用场景 | 宿主需要做什么 |
| --- | --- | --- |
| Agent Skill | 宿主支持 `SKILL.md`，由模型自己拼 CLI 命令 | 读 `SKILL.md`，按其中的命令调用 `margin-sentinel` |
| MCP 服务器 | 宿主支持 MCP 工具调用 | 在 MCP 配置里登记命令，之后按工具名调用 |

两者共用同一套规则引擎与报告格式，结论完全一致；MCP 只是省掉「拼命令 + 解析 stdout」这一步。

## 启动

```bash
python -m margin_sentinel.mcp_server --list-tools   # 打印工具定义（JSON）后退出
python -m margin_sentinel.mcp_server                # 作为 stdio 服务器运行，直到 stdin 关闭
# 安装后也可直接用控制台脚本
margin-sentinel-mcp
```

服务器只用标准库，传输为换行分隔的 JSON-RPC 2.0（MCP stdio transport），支持协议版本 `2025-06-18` / `2025-03-26` / `2024-11-05`；客户端请求其他版本时回落到 `2025-06-18`。除协议消息外不向 stdout 写任何内容（工具执行期间 stdout 被重定向到 stderr）。

## 宿主配置

各宿主的配置位置不同，按其文档填写 `command` / `args` 即可；下面是通用形状（把路径换成你自己的仓库或虚拟环境）：

```json
{
  "mcpServers": {
    "margin-sentinel": {
      "command": "python",
      "args": ["-m", "margin_sentinel.mcp_server"],
      "cwd": "/absolute/path/to/margin-sentinel"
    }
  }
}
```

Windows 上若 `python` 不在 PATH，可写成 `"command": "py", "args": ["-3.12", "-m", "margin_sentinel.mcp_server"]`。

## 工具

| 工具 | 作用 | 必需参数 |
| --- | --- | --- |
| `margin_sentinel_scan_netlist` | 审查导出的 `.enet` 网表（可选 BOM），离线可用 | `netlist` |
| `margin_sentinel_scan_project` | 通过 `lceda-pro` headless 审查 `.eprj3` 文件夹工程 | `project` |
| `margin_sentinel_triage` | 按工况核对缺项、压差阈值和未知电位约束 | `report`，可选 `condition`、`candidate`、`net`、`out_dir` |
| `margin_sentinel_recheck` | 读取同版本交互报告，离线复算电压或替换工况计划 | `report` 加 `inputs`、`rails` 或 `study` 至少一项 |
| `margin_sentinel_locate` | 按位号查询图页与坐标，指定已有 `session` 后在 EDA 中选中并缩放 | `report`、`ref` |
| `margin_sentinel_doctor` | 默认查询状态。传入 `{"probe":true}` 会打开临时无界面会话，核对连接及版本后关闭 | 无 |
| `margin_sentinel_list_vendors` | 列出已实现适配器的厂商、协议、默认模型与密钥环境变量 | 无 |

两个 scan 工具共用的可选参数：`review`、`study`、`datasheets`、`llm_requests_out`、`llm_responses`、`config`、`out_dir`、`report_name`、`llm`、`llm_model`、`llm_base_url`、`llm_api_key_env`、`rails`（`{网络名: 电压}`）、`redact`、`no_topology`、`include_findings`（默认 `true`）、`include_markdown`（默认 `false`）。`margin_sentinel_scan_project` 另有 `board`、`schematic`、`eda_user`、`display`、`eda_binary`、`work_root`、`keep_work`。

在大板上建议先用 `review: true` 和 `include_findings: false` 读取摘要、前五个待补电压及本地报告路径。`schematic: true` 会额外保存图纸。多板工程须明确指定 `board`。对分单元器件调用 `margin_sentinel_locate` 时，先省略 `session` 和 `unit` 查全部位置，再传入准确的 `unit` 和目标会话。已有会话由调用者管理。

### 完整会话

在项目根目录运行 `python scripts/agent_case.py`。程序通过标准输入输出连接单独的 MCP 进程，重放三次本地模型回答，核对九次调用及两次补录对照。无需在线密钥或编辑器。可打开[交互会话页](../demo/agent.html)，对照[可复现的模型请求和工具返回](AGENT_SESSION.md)。同分约定只用于该示例，实际设计应结合电源时序和风险安排复核。

使用 `python scripts/agent_matrix.py` 可复验[四个本机模型的两轮会话](agent-runs/README.md)，含一次弃答中止和一次换序复核。宿主先验证回答，工具再按数据来源复算，所有失败路径均保留。

### 缺项优先级与反算阈值

```json
{"jsonrpc":"2.0","id":20,"method":"tools/call","params":{"name":"margin_sentinel_triage","arguments":{"report":"demo/corners.study.html","condition":"边界 3","out_dir":"demo/out"}}}
```

在返回的 `top_pairs` 中查找 BUS 与 GND。R1 的功率违规线约为 48.734 V，选中工况的实际输入假设为 49 V。传入 `candidate: true` 可反算候选。改用 `demo/review.study.html` 并移除 `condition` 可读取缺失输入的优先级。只返回前五条摘要，完整清单见输出的 `html` 和 `json`。不得将单项压差阈值作为供电建议。[公式与适用范围](TRIAGE.md)

将 `report` 换成 `demo/bridge.study.html`，省略 `condition`。此时正向检查有两项待确认，`bound_summary.status` 为 `conflict`。`top_conflicts[0]` 给出 C2、C1 对应的路径，总压差 24 V，允许的压差严格小于 20 V。改用 `condition` 等于“降压”，`top_intervals[0]` 显示 8 V < MID < 10 V。请同时检查 `skipped_nets`，不得把推导区间当成实测输入。MCP 将有效的冲突证据当作正常结果返回。[证据字段](BOUNDS.md)

大工程建议先用 `include_findings=false` 和 `review=true` 获取报告路径，再按确切网名查询。以下请求返回 `focus.lower` 和 `focus.upper` 的逐步证据。`focus.connected_checks` 提供相关检查摘要，`focus.view` 可在生成报告的电脑上跳转到精确网名。原始文件仍含全量数据，建议不要把整份文件传给模型。

```json
{"jsonrpc":"2.0","id":21,"method":"tools/call","params":{"name":"margin_sentinel_triage","arguments":{"report":"demo/bridge.study.html","condition":"降压","net":"MID","out_dir":"demo/out"}}}
```

在 `examples/paired/bench.enet` 的[七电容实验](TRIAGE.md#只能核对两条电压时)中，不传 `net` 可读 `rail_plan.first_two` 与 `rail_plan.best`。前两条能覆盖 3 项电压输入，最优组合能覆盖 4 项。若先选 HI，传 `net="HI"` 可查看 `focus.companion` 和 `focus.rail_view`。`added` 为给定首网后再补第二条可多覆盖的检查数。不要把这些数字写成已解决数或违规数，应先取得对应电压再调用 `margin_sentinel_recheck`。

### 离线补录与复算

下面的请求可以在初始化后发送，路径相对服务器的工作目录。

```json
{"jsonrpc":"2.0","id":21,"method":"tools/call","params":{"name":"margin_sentinel_recheck","arguments":{"report":"demo/review.study.html","inputs":"demo/rails.json","out_dir":"demo/out/mcp-recheck"}}}
```

结果应含 `recheck.resolved=9`、`recheck.new_violations=2`、`verdict="fail"`。如果改用 `report="demo/bus.study.html"` 和 `study="examples/study/corners.json"`，移除 `inputs`，将得到 4 组边界和 1 个仅在边界越限的检查项。详见[复算规则](RECHECK.md)。

### 工具返回值

返回值是 `content[0].text` 里的一段 JSON。

```json
{
  "ok": true,
  "verdict": "fail",
  "summary": {"total": 8, "by_severity": {"violation": 2, "critical": 1, "unknown": 2, "pass": 3}},
  "json": "/abs/path/reports/offline-demo.json",
  "markdown_path": "/abs/path/reports/offline-demo.md",
  "llm": {"mode": "none", "vendor": "none", "protocol": "none"},
  "warnings": [],
  "diagnostics": {},
  "findings": []
}
```

## 定位示例

对 `margin_sentinel_scan_project` 传入 `"schematic": true`，从响应中读取 `study.json` 路径和 `study.schematic` 覆盖统计。图纸仅包含在生成的文件中。可用仓库样例直接测试离线调用。

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"margin_sentinel_locate","arguments":{"report":"demo/marginal.study.json","ref":"C1"}}}
```

多板工程在扫描时用 `board` 选择一块板。若 `locate` 返回 `locations`，表示一个位号对应多个符号，选择其中一个 `location.unit` 原样传给 `unit`。在参数中增加目标工程的 `session` 会改变当前选中项和视口。仅在返回 `live=true` 时报告已选中。详见[图纸保密与定位限制](STUDY.md#原理图定位)。

## 错误语义

- 工具执行失败（网表不存在、配置非法、编辑器缺失、参数类型不对、出现未知参数）→ 返回 `isError: true`，`content[0].text` 里是 `{"ok": false, "tool": ..., "error": ...}`。模型可以读到原因后改参数重试。
- 结构性错误（未知工具名、`arguments` 不是对象、未知方法、非法 JSON）→ JSON-RPC 错误（`-32602` / `-32601` / `-32700`），服务器继续运行。
- `margin_sentinel_doctor` 在没有编辑器时**不是**错误：它返回 `ok: false` 与 `binary`、`error` 字段，供模型决定改走离线网表。

## 结论口径（与 CLI 相同）

- `unknown`（待人工确认）不是通过；`incomplete` 表示数据不全，不代表设计安全。
- 报告是规则计算结果，不替代器件手册、热设计、EMC、安规与工程签核。
- Codex 作为 MCP 宿主时，使用 `llm=host` 配合 `llm_requests_out` 和 `llm_responses`。MCP 不接受 `llm=codex`，避免重复启动宿主。需要直接运行 Codex 时，使用 [CLI 实例](VENDOR_RUN.md#codex-cli)。
- 若使用 OpenAI API，可将 `llm` 设为 `openai-responses`，在 `llm_model` 指定模型。若已在服务器进程环境中设置 `OPENAI_API_KEY`，请将 `llm_api_key_env` 设为字符串 `OPENAI_API_KEY`，只填变量名。该路径仅做过模拟 HTTP 测试。
- 厂商模式会把手册内容发到配置的模型端点。MCP 扫描不启用建议改写。`redact` 只影响输出，不能阻止模型请求。含保密资料时请选择 `none` 或受控的 `host`。
- 服务器与宿主同权限运行，只读写你传入的路径；不联网（除非显式选择厂商 LLM 模式）。

## 让 Codex 选择要试算的器件

[两份公开样例的工具记录与复跑步骤](OPTIONS.md)展示了独立的最小权限演示。运行 `python scripts/codex_trial.py` 会在本机重新执行 6 次 MCP 请求，并与两份报告的全部 16 种组合核对。无需登录或联网。

这个演示使用独立命令 `python scripts/codex_trial.py --serve`。它只开放 `try_ratings`，只能读取两个固定摘要的仓库示例。参数示例为 `{"case":"bus","refs":["C1","R1"]}`。不能在这个进程上运行其他七个通用工具。如需在自己的工况报告上对照全部候选，请使用 `python -m margin_sentinel.cli options --report 报告路径 --out 输出目录`。

## 自检

```bash
# 端到端：握手 + tools/list + 一次离线审查
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{}}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"margin_sentinel_scan_netlist","arguments":{"netlist":"examples/offline/demo.enet","bom":"examples/offline/demo_bom.csv","out_dir":"reports-mcp","report_name":"mcp-offline","include_findings":false}}}' \
  | python -m margin_sentinel.mcp_server

python -m pytest tests/test_mcp_server.py -q   # 握手、协议错误、七个工具、stdio 端到端
```

服务器输出为 UTF-8；在仍使用 GBK 代码页的 Windows 传统控制台里可能看到乱码，可先执行 `chcp 65001`，或改用 `python -X utf8 -m margin_sentinel.mcp_server`。把输出接到其他程序时，请让对方也按 UTF-8 读取（GBK 解码会把 UTF-8 中文解码出多余的 `\`）。

## 多工况复验

从仓库根目录启动服务器后，向 `margin_sentinel_scan_netlist` 传入以下参数。

```json
{
  "netlist": "examples/study/bus.enet",
  "config": "examples/study/config.json",
  "study": "examples/study/plan.json",
  "llm": "host",
  "llm_responses": "docs/host-run/ip5306-responses.json",
  "out_dir": "demo/out"
}
```

`verdict` 为原方案跨工况的 `fail`，`baseline.verdict` 为 `pass`，`study.candidate.verdict` 为 `pass`。`findings` 按最严重工况汇总，`study.html` 和 `study.json` 指向完整报告。详见[工况与限制](STUDY.md)。
