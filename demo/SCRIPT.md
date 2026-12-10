# 演示视频分镜、旁白与录制说明

- 文件：`demo/margin-sentinel-demo.mp4`
- 规格：1280×720，25 fps，H.264（avc1），单视频轨、无音轨；4609 帧 / 184.4 s（容器时长 185.36 s），3,997,635 字节
- 核验方式：渲染机没有 `ffmpeg`，本次用 Python 解析 MP4 原子核验：`ftyp` / `moov` / `free` / `mdat` 顺序正确（`moov` 在 `mdat` 之前，可边下边播）、`tkhd` 为 1280×720、`mdhd` 时长 185.36 s、仅一条 `vide` 轨且含 `avc1`。整片解码检查请在有 `ffmpeg` 的机器上补跑：`ffmpeg -v error -i demo/margin-sentinel-demo.mp4 -f null -`
- 录制方式：`demo/render_demo.py` —— 命令在渲染机（Windows 11，无 `lceda-pro`）上真实执行并捕获输出，再按录制现场的外观逐帧回放渲染；字幕与参赛话题直接烧入画面
- 发布话题：结尾卡已烧入 `#嘉立创EDA AI生态热身赛`；平台标题/简介仍须原样保留该话题；模板见 [`docs/SUBMISSION.md`](../docs/SUBMISSION.md) 第 4 节
- 版本说明：本文件对应 v0.6.0 视频，测试数 388（非 e2e `388 passed, 4 deselected`），真实工程为 42 通过 / 1 临界 / 52 待确认，与仓库当前报告一致。
- 与 v0.2 视频的关系：早期 `Xvfb` + `xterm` 抓屏版本（119 项测试、43 通过 / 51 待确认）已被本视频取代，录制脚本 `demo/record.sh` 与 `demo/make_subtitles.py` 保留为历史路径，`demo/subtitles.srt` 只对应那条旧视频。本视频不含 host 模式演示（该能力由 `docs/HOST_RUN.md` 与测试覆盖）。

## 目标用户、场景与问题

- **目标用户**：使用嘉立创 EDA 专业版的硬件工程师、方案评审人和需要做发布前检查的嵌入式团队。
- **使用场景**：原理图设计完成、PCB 投板前，对 `.eprj3` 工程做耐压/功率/电流降额复核；也适用于只有导出网表、没有 EDA 桌面环境的评审或 CI 环境。
- **需要解决的问题**：人工逐颗对照手册容易漏掉额定值、悬空引脚和未映射网络；普通脚本又容易把“数据缺失”当成“通过”。本工具把无法判定的项目单列为“待人工确认”，并输出可复核的 JSON + Markdown。

## 异常与条件变化

| 场景 | 工具行为 | 可核验证据 |
| --- | --- | --- |
| 自动命名网络（如 `$1N5`）没有电压映射 | 耐压/功率判 `unknown`，不当作 0 应力通过 | `violation` 案例 R3；报告依据写明 `pin 2 net $1N5 未配置 rail 电压` |
| 缺少额定值或已连接引脚不足 | 判 `unknown`，列入“待人工确认” | `reports/*.json` 的 `unknown_reason`；`tests/test_rules.py` |
| 厂商返回非 JSON 或 HTTP 错误 | 记录到 `llm.errors` 并跳过该次抽取，规则报告继续生成 | `tests/test_llm.py`；`SKILL.md` 错误处理 |
| 未配置厂商 Key | 不阻塞规则审查，保留模板建议 | `SKILL.md` 厂商模式表 |
| 器件多电源域只有一个额定值 | 超限或落在通过边界与 50% 下界之间时判 `unknown`，避免假通过 | `multi_rail_ambiguous` / `multi_rail_understated` 测试与真实 U2 |
| 模型把典型工作电流当成额定电流 | 抽取电流默认不写入 `current_limit_a`、不参与判定；来源章节不是绝对最大额定值时置 `null` 并记录 `rejected` | `tests/test_llm.py` 电流门禁用例；报告 `llm.extractions[].rejected` |

受视频时长限制，画面重点展示 `violation` 案例的待确认计数与真实工程输出；上表其余异常路径由自动化测试和报告文件覆盖，均可按本文件命令复跑。

## 完成情况、限制与复现

- **已实现**：headless `.eprj3` 网表/BOM 导出、离线网表审查、耐压/功率/电流降额、rail 映射、多电源域守卫、唯一 LED-电阻串联与已知端电压电阻分压的电流估算（标 `estimated`/`assumptions`）、JSON + Markdown 报告、脱敏、19 个厂商适配器（4 种线路协议）、MCP stdio 服务器、host 模式真实手册闭环、LLM 抽取来源校验与电流默认不参与判定、CI。
- **现有限制**：规则审查不替代器件手册、热设计、EMC、安规和工程签核；公开工程报告已脱敏；真实 API 记录共 6 条（厂商模式：DeepSeek `deepseek-chat` 直连，Anthropic `claude-sonnet-4.5`、Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；OpenAI 兼容入口：`grok-4.7`、`gpt-5.6-terra`、`glm-5` 经 `eazydata.org/v1`，`vendor=openai`，不代表对应厂商原生协议），其中 5 条经中转；完整限制见 `README.md`「已知限制」节。
- **复现方法**：`git clone` 后 `python3 -m pip install -e '.[dev]'`，运行 `python3 -m pytest`、`bash scripts/run_cases.sh` 和离线示例；视频重录用 `bash demo/record.sh`。命令与预期见本文件末尾和 `README.md`。

## 时间轴

| 时间 | 段落 | 画面内容 | 中文字幕（旁白文字稿） |
| --- | --- | --- | --- |
| 0:00–0:10 | 标题卡 | 产品名与一句话定位 | 裕量哨兵 MarginSentinel / 原理图电气安全裕量审查 Agent |
| 0:10–0:15 | 项目概览 | 目标用户、使用场景、已实现能力、限制 | 目标用户、使用场景，以及工具不替代签核的边界 |
| 0:15–0:26 | [1/8] 环境自检 | `margin-sentinel --version` 显示 0.6.0；`doctor` 返回结构化错误 `ok: false`、退出码 2（本机无 `lceda-pro`，这是预期行为） | 第一步：版本号为 0.6.0；本机没有 EDA 命令行，doctor 返回结构化错误 |
| 0:26–0:36 | [2/8] 测试 | `scripts/run_tests.py` 实跑 | 388 项测试通过；4 项需要 EDA 的端到端测试自动跳过，不会伪造通过 |
| 0:36–0:59 | [3/8] 离线审查 | `scan --netlist … --bom …` 成功，展示四条 severity 计数；`show_report.py` 读同一份 JSON | 离线模式：2 项违规、1 项临界、3 项通过、2 项待确认；数字直接取自 JSON |
| 0:59–1:09 | [4/8] Agent 接入 | `demo/show_mcp.py` 驱动 MCP stdio 服务器：握手、`tools/list`、一次 `tools/call` 离线审查 | MCP：握手、4 个工具、一次真实离线审查，结论与 CLI 完全一致（fail · 8 项） |
| 1:09–1:39 | [5/8] 报告对比门禁 | 把 `VIN_40V` 从 40 V 调到 52 V 后重扫，`diff_reports.py` 报告 `C1 critical -> violation`；`--fail-on-new` 退出码 1 | 把 40 V 电源轨调到 52 V 后重新审查：C1 由临界恶化为违规，门禁退出码 1 |
| 1:39–2:01 | [6/8] 电源轨推断 | `infer_rails.py --config-snippet` 写出草稿，再打印该文件：三条 rail 与电压同屏可见 | 从网表推断电源轨：VCC_5V、VIN_40V、VIN_48V，置信度 0.9 |
| 2:01–2:35 | [7/8] 真实工程 + 误报率 | 展示已归档的 EDA-Pager 报告（42 通过 / 1 临界 / 52 待确认），再运行误报率统计，输出「未经独立复核，不输出百分比」 | 真实公开工程 EDA-Pager：95 项结论，42 通过、1 临界、52 待确认；IP5306 5 V / 6 V = 83.3% 判临界 |
| 2:35–2:52 | [8/8] 输出与仓库 | `git ls-files` 列出报告，`git log`、`git remote` | 输出 JSON + Markdown 报告；公开仓库可复现；版本 0.6.0 |
| 2:52–3:04 | 结尾卡 | 结论语、GitHub 地址、参赛话题 | 用真实数据，做可复核的裕量审查；GitHub: github.com/xiexu-fengshuang/margin-sentinel |

## 实际执行的命令

完整驱动见 `demo/render_demo.py` 的 `build_script()`：每条命令都在渲染机真实执行，输出被捕获后回放。关键命令如下（视频中按实际渲染宽度折行，Shell 实际按单行执行）：

```bash
margin-sentinel --version
margin-sentinel doctor

py -3.12 scripts/run_tests.py

margin-sentinel scan --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv \
  --out demo/out/baseline --report-name baseline
py -3.12 demo/show_report.py demo/out/baseline/baseline.json --unknown 2

py -3.12 demo/show_mcp.py

margin-sentinel scan --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv \
  --out demo/out/current --report-name current --rail VIN_40V=52
py -3.12 scripts/diff_reports.py demo/out/baseline/baseline.json \
  demo/out/current/current.json
py -3.12 scripts/diff_reports.py demo/out/baseline/baseline.json \
  demo/out/current/current.json --fail-on-new

py -3.12 scripts/infer_rails.py --netlist examples/offline/demo.enet \
  --config-snippet demo/out/rails-snippet.json
py -3.12 -c "import pathlib;print(pathlib.Path('demo/out/rails-snippet.json').read_text(encoding='utf-8'))"

py -3.12 demo/show_report.py real-cases/eda-pager/reports/eda-pager-mapped.json
py -3.12 scripts/false_positive_report.py summarize \
  --labels real-cases/eda-pager/labels/eda-pager.csv \
  --report real-cases/eda-pager/reports/eda-pager-default.json \
  --report real-cases/eda-pager/reports/eda-pager-mapped.json \
  --report real-cases/eda-pager/reports/eda-pager-host.json --require-complete

git ls-files reports real-cases/eda-pager/reports
git log --oneline -3
git remote get-url origin
```

## 录制与复现

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev,demo]'
python3 demo/render_demo.py
```

`render_demo.py` 先执行脚本里的每条命令、捕获输出（`--check` 只测量时长不渲染），再逐帧回放渲染，字幕直接烧入画面。它只需要 Python 与 `imageio-ffmpeg`/`Pillow`，不需要 `lceda-pro`、Xvfb 或 `xterm`，因此在 Windows 上也能复现。
输出先写到 `<name>.mp4.part`，`ffmpeg` 返回 0 才改名为最终文件 —— `moov` 缺失的中断产物不会被误当成成品。
产物检查与旧路径（`demo/record.sh`，Xvfb 抓屏 + 外部字幕）见 `demo/README.md`。

## 真实性说明

- 视频中的每条命令都在渲染机上真实执行，终端画面由当次捕获的输出逐帧回放渲染（不是屏幕抓取），字幕随画面一起烧入。
- 命令输出直接来自当次运行；案例报告在 `reports/`，真实工程报告在 `real-cases/eda-pager/reports/`，可逐项核对。
- 第 [7/8] 段的真实工程报告由 Linux + `lceda-pro`（JLCEDA Pro 4.1.126）生成并已归档；渲染机没有 EDA 命令行，因此展示归档报告而不是现场重新导出。
- 第 [4/8] 段由 `demo/show_mcp.py` 真实启动 `python -m margin_sentinel.mcp_server` 子进程，走完 `initialize` → `tools/list` → `tools/call`，打印的每一行都取自服务器的 JSON-RPC 响应；报告写到已 gitignore 的 `demo/out/mcp/`。
- 视频不展示、不附带 EDA-Pager 的上游原理图/PCB/工程文件；真实报告使用 `--redact`。
- 标题卡和结尾卡是唯一生成的画面；没有虚拟配音、没有后期篡改命令或输出。
- 演示只说明流程与可复核性，不构成对任何设计的工程签核。
