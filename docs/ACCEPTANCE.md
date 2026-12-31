# 裕量哨兵 v0.9.0 验收记录

2026-12-31 在 Windows、Python 3.12.10 和 JLCEDA Pro 4.1.128 上实测 1,093 项通过，无跳过。非 e2e 为 1087 passed, 6 deselected。[四个独立测试案例与预期值](JUDGE_CASES.md) · [参赛视频逐帧核对](../demo/contest-evidence.json) · [工程演示运行证据](../demo/walkthrough-evidence.json) · [工况复验](STUDY.md)

### v0.6.0 验收背景

- 验收日期：2026-12-05（初版）；2026-12-07 更新离线料号缓存、电源轨草稿推断与测试计数；2026-12-10 更新厂商注册表、MCP 服务器与测试计数
- 环境：Ubuntu 22.04.5 LTS x86_64，JLCEDA Pro 4.1.126.e878aa07，Xvfb `:1`，Python 3.12.16，pytest 9.2.0；2026-12-10 的新增项在 Windows 11 x64 / Python 3.12.10 上验证
- 代码位置：公开仓库 `https://github.com/xiexu-fengshuang/margin-sentinel`（本机克隆目录仅用于验证）
- 结论：**通过（带已知限制）**。本地实测 `388 passed, 4 deselected`（4 个 e2e 用例需 `lceda-pro` + Xvfb，未计入）；三个由 EDA API 真实生成的工程完成端到端审查；离线网表模式、离线料号额定值缓存、电源轨草稿推断、串联拓扑电流估算、19 个厂商适配器（4 种协议）与 MCP stdio 服务器完成 mock/协议回归；6 条真实 API 运行均 `ok=true`、`voltage_max_v=6.0`：厂商模式 3 条为 DeepSeek `deepseek-chat` 直连、Anthropic `claude-sonnet-4.5` 与 Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；OpenAI 兼容入口 3 条为 `grok-4.7`、`gpt-5.6-terra`、`glm-5` 经 `eazydata.org/v1`（`vendor=openai`，不代表对应厂商原生协议已验证）；其余 15 个注册厂商尚无真实运行记录；另完成 1 个公开 OSHWHub 工程的下载/转换/审查，以及 1 次基于真实 IP5306 手册的宿主模式闭环。

## 1. 功能验收

| ID | 要求 | 实现 | 验证证据 | 结果 |
| --- | --- | --- | --- | --- |
| A0 | 环境自检 | `margin-sentinel doctor` 调用 `lceda-pro doctor` | `connected: true`、`versionMatch: true`、版本 `4.1.126.e878aa07` | 通过 |
| A1 | 输入 JLCEDA Pro `.eprj3` 工程 | `scan_project` 校验目录与 `.eprj3` 后缀 | `cases/*/*.eprj3` 三个工程均被读取 | 通过 |
| A2 | headless 打开工程 | `lceda-pro open --path ... --headless true`；`waitForReady` | e2e 三次审查均成功打开 | 通过 |
| A3 | 导出 JLCEDA JSON 网表 + BOM | `margin_sentinel/js/export.js` 调用 `sch_ManufactureData`；逐页 `openDocument` / `waitForDocumentReady` / `waitForAllDocsConsistent` | `cases` 成功导出 3 个网表与 3 个 BOM；`test_e2e.py` | 通过 |
| A4 | 归一化器件属性 | `normalize.py`：按电容/电阻/电感/MOSFET/二极管/LED/IC/模组/连接器/开关/保险丝等分别维护别名；SI 单位、RKM 码、电压区间 | `tests/test_normalize.py` 全部通过；真实工程暴露的 `Overload Voltage (Max)`、`Voltage-Supply(Max)`、`Drain Source Voltage (Vdss)` 等已覆盖 | 通过 |
| A5 | 解析 nets/pins | `.enet` 的 `pinInfoMap` → `Component.pins`；`net_index` | `tests/test_netlist.py`、报告 `nets` 字段 | 通过 |
| A6 | 可配置降额规则 | `configs/default.json`：`severity`、`rails`、`checks`、`part_ratings`、`current_estimates`、`part_ratings_cache` | e2e 三个案例使用同一配置；真实工程使用 `configs/eda-pager.json` | 通过 |
| A7 | 耐压裕量 | 两个已连接端子的两端负载按引脚间电压差；连接器/开关等触点类、IC/模块/MOSFET（即使只连两脚）及更多已连接引脚器件按最高引脚对地电压（封装空置引脚不计），再除以最大额定电压；绝对最大值默认 80%，工作上限仅 >100%；同网/零电位差判 `unknown`；多电源域单限值只在通过边界与其 50% 下界之间判 `multi_rail_understated`，超限判 `multi_rail_ambiguous`，低于下界按正常通过 | marginal：C1 40/50 = 80.0% → `critical`；violation：C1 48/50 = 96.0% → `critical`；真实 U6 5/6 = 83.3% → `critical`；Q1 5/30 = 16.7% → pass；U2 5/6.5 = 76.9% → `unknown` | 通过 |
| A8 | 功率裕量 | `P = U²/R` / 额定功率；仅电阻，R 必须 >0 | violation：R1 2.304 W / 0.1 W = 2304% → `violation`；0Ω 回归测试判 `zero_resistance` | 通过 |
| A9 | 电流裕量（按需） | 仅当器件有 `current_limit_a` 时计算 `I = U/R`，或用 `current_estimates`；0Ω 不除零。该限值可来自库属性、`part_ratings`、本地料号缓存或人工估计，LLM 抽取的 `current_rating_a` 默认不写入 | `tests/test_rules.py` 电流/0Ω/估算优先级用例；`tests/test_llm.py` 电流门禁用例；`tests/test_part_cache.py` 缓存电流来源 | 通过 |
| A10 | 缺失字段不静默通过 | 缺少额定值/网络未映射/引脚不足/电流无法推算/多电源域单一额定值 → `unknown`，带结构化原因 | violation：R3 两项 `unknown`；真实工程 52 个 `unknown` 按原因分组 | 通过 |
| A11 | JSON 输出 | `report.build_report` + `write_json` | `reports/{normal,marginal,violation}.json` | 通过 |
| A12 | Markdown 输出 | `render_markdown`：结论/判定依据/违规临界/待确认/无法判定原因/通过/限制 | `reports/{normal,marginal,violation}.md`；`tests/test_report.py` | 通过 |
| A13 | LLM 厂商中立适配器 | `llm.py`：`none` / `fixture` / `host` + 厂商注册表（19 个适配器、4 种协议）；统一 `vendor/vendor_label/protocol/model/endpoint` 元数据 | `tests/test_llm.py`、`tests/test_vendors.py`、`tests/test_vendor_registry.py` mock HTTP 回归 | 通过 |
| A14 | host-held model 模式 | CLI 写请求 JSON、宿主填响应 JSON；不调用外部 API | `tests/test_e2e.py` host 用例；真实 IP5306 运行见 `docs/HOST_RUN.md` | 通过 |
| A15 | 离线 fixture，无需密钥 | `FixtureAdapter`，来源固定 `llm-fixture`，样本标注非真实手册 | e2e normal 断言 `llm.mode=fixture`、`source=llm-fixture`、`applied=[]` | 通过 |
| A16 | 不伪造模型输出 | 报告记录 `llm.mode` 与 `source`；fixture 文件首行声明 `SYNTHETIC FIXTURE` | `tests/test_llm.py`、e2e 断言 | 通过 |
| A17 | SKILL.md | `SKILL.md`：命令、报告解读、host 提示词、错误处理、输出契约 | 文件存在并含可执行命令 | 通过 |
| A18 | ≥3 个真实 `.eprj3` | `cases/normal`、`cases/marginal`、`cases/violation`，均由编辑器 API 创建 | `scripts/build_cases.py` 实测成功；每个工程含 `sch/`、`pcb/`、`panel/` | 通过 |
| A19 | 端到端报告 | 三个工程均生成 JSON + Markdown | `reports/` 6 个文件 | 通过 |
| A20 | 一键可复现测试 | `bash scripts/run_all.sh`（自动确保 Xvfb）；`python scripts/run_tests.py` 为跨平台等价入口，Windows 无需 Xvfb。配置 `MARGIN_EDA_BINARY` 可执行 e2e。右侧为历史记录 | 本地实测（Windows 11 x64 / Python 3.12.10）`python -m pytest -m "not e2e"` 388 passed, 4 deselected；`python scripts/run_tests.py` 388 passed + 4 skipped；`python scripts/run_offline.py` 结果与 Linux 一致；CI（`ubuntu-latest` / `windows-latest`，Python 3.10 / 3.12）跑同一套测试，数字以 GitHub Actions 为准 | 通过 |
| A20b | 电阻连续工作电压优先 | `normalize.py` 电阻电压别名表先取 `Operating Voltage (Max)` / `Max. Working Voltage` / `Working Voltage` / `Rated Voltage` / `Voltage Rating` / `Voltage-Supply(Max)`，`Overload Voltage (Max)` 仅供核对，不能用作稳态限值 | `tests/test_normalize.py`：同时存在 150 V 过载与 75 V 工作电压时取 75 V；各别名回退用例 | 通过 |
| A20c | 按电容种类的耐压阈值（可选） | 配置 `capacitor_derating`：`aluminum_electrolytic` / `tantalum` / `ceramic_class2` 各自 `critical_at`；种类来自类型/描述/介质字段；只收紧不放宽（取与通用阈值的较小值）；不作用于 `operating` 限值；finding 的 `basis` 与 `inputs` 记录所用阈值；示例配置 `configs/strict-derating.json` | `tests/test_rules.py` 7 个用例（未配置不变、收紧阈值、三档种类、不放宽、operating 不受影响、非电容不受影响、非法配置项忽略）；`tests/test_config.py` 3 个用例（合法配置、非法配置报错、示例配置可加载）；`tests/test_offline.py` 2 个端到端离线用例（铝电解电容 40 V/52 V 由通过变为临界；示例配置不改变 `examples/offline` 参考结果） | 通过 |
| A56 | 误报率统计工具 | `scripts/false_positive_report.py`：`init` 从报告生成空白标注表（UTF-8 带 BOM 的 CSV）；`summarize` 按 `agree` / `disagree` / `uncertain` 把违规/临界计为确认或误报、通过计为确认或被推翻、待确认计为理由成立或应能判定，并统计 `kind=missed` 的漏报；`--require-complete` 在未标注时退出码 1，标注表错误时退出码 2；流程见 `docs/FALSE_POSITIVE.md` | `tests/test_false_positive_report.py` 16 个用例（同一结论可按报告分别判定、留空行对所有报告生效且指定报告的行优先、指定报告的校验、init 合并多报告、同一标注作用于多份报告、未标注与 uncertain 单独计数、无样本时比例为空、非法标注报错、无 findings 的报告被拒绝、CLI 输出与完整性检查、Markdown 转义、未署名或 `self` 署名不输出百分比、一行未署名即整表未经复核、第三方署名后输出百分比、无 `reviewer` 列的旧标注表可读取、init 写出空的 `reviewer` 列）；`real-cases/eda-pager/labels/eda-pager.csv` 为 95 行，`reviewer` 列为 `self`，统计产物按「未经独立复核」只给绝对计数 | 工具通过；标注待独立复核 |
| A57 | 新增真实工程的一键流程 | `scripts/add_real_case.py`：对同一个 `.eprj3` 用默认配置和指定配置各扫描一次，脱敏报告写入 `real-cases/<name>/reports/`，原始网表与 BOM 复制到已被 `.gitignore` 忽略的 `real-cases/<name>/exports/`，写出 `source.json` 并生成空白标注表；临时工程副本在成功和失败时都会删除 | `tests/test_add_real_case.py` 4 个用例（带配置时扫描两次并复制导出文件、不带配置时只跑基线、扫描失败时清理工作目录、CLI 错误退出码）；脚本本身尚未在装有 `lceda-pro` 的 Linux 上实际运行 | 工具通过；待实际运行 |
| A58 | 厂商注册表与批量验证汇总 | `llm.py` 用 `VendorSpec` 注册表取代硬编码（19 个适配器、4 种协议），新增 Cohere v2 chat 原生协议与免密钥本地模式；报告与记录新增 `protocol` / `vendor_label`；`verify_vendor.py` 记录 `transport`（按端点主机判定 direct/relay/local）与 `model_vendor`，schema 升到 1.2；`verify_matrix.py` 按矩阵批量验证并生成 `docs/vendor-runs/SUMMARY.md`；旧记录的模型厂商由 `annotations.json` 人工补充，不能把中转写成直连 | `tests/test_vendor_registry.py` 46 个用例（注册表完整性、每个厂商的协议与端点、Cohere v2/旧式响应/异常信封、免密钥模式、厂商前缀配置、报告 provenance、`vendors` 子命令、`verify_vendor` 的 transport 与 model_vendor、矩阵 argv/汇总分类/标注/dry-run）；`margin-sentinel vendors` | 通过（适配器与工具）；其余 15 家厂商的真实运行待密钥 |
| A59 | MCP stdio 服务器 | `margin_sentinel/mcp_server.py`：零依赖、换行分隔 JSON-RPC 2.0，支持 `2025-06-18` / `2025-03-26` / `2024-11-05` 协议版本协商；7 个工具（`scan_netlist` / `scan_project` / `triage` / `recheck` / `locate` / `doctor` / `list_vendors`）；工具执行失败返回 `isError` 结果，结构性错误才返回 JSON-RPC 错误；工具执行期间 stdout 重定向到 stderr，避免污染协议流；`margin-sentinel-mcp` 控制台脚本 | `tests/test_mcp_server.py` 等用例（握手、版本回落、通知无响应、未知方法、非法 JSON 不中断、批量请求、`tools/list`、离线审查工具、findings/markdown 开关、rail 覆盖、缺失文件、缺参/未知参数、rails 类型校验、doctor 结构化失败、vendors 工具、stdio 子进程端到端）；`docs/MCP.md` | 通过 |
| A21 | 中文 README | 安装、运行、规则、输出、案例、离线模式、真实工程、宿主运行、厂商验证、限制 | `README.md` | 通过 |
| A22 | 验收表 | 本文件 | `docs/ACCEPTANCE.md` | 通过 |
| A23 | 已知限制 | README 第「已知限制」节，20 条 | `README.md` | 通过 |
| A24 | 真实公开工程验证 | 下载 OSHWHub EDA-Pager，`.epro2` 经官方 API 转 `.eprj3`，实际审查 | `docs/REAL_CASE.md`；`real-cases/eda-pager/reports/`；64 元件/50 网络/244 引脚 | 通过 |
| A25 | 新增真实驱动修复 | 工作上限不套 80%、按器件类型别名、电压区间、未连接引脚、连接器识别 | `tests/test_normalize.py`、`tests/test_rules.py`；`docs/REAL_CASE.md` 第 7 节 | 通过 |
| A26 | 自动网络名映射 | `configs/eda-pager.json` 显式映射 `$1N7`…`$1N167`；CLI `--rail NET=VOLT` | 真实工程 A→B 待确认 84→52（含缓存命中的 U6）；非零应力可判定 42 项；`test_report.py` 含 `$1Nx` 指引 | 通过 |
| A27 | 判定依据 / 无法判定原因 | JSON `diagnostics`；Markdown「判定依据」「无法判定原因」「未映射网络」 | `tests/test_report.py` 断言章节与 diagnostics | 通过 |
| A28 | 宿主真实手册闭环 | 下载 IP5306 PDF → 提取文本 → 宿主返回 6 V → CLI 记录/应用 | `docs/HOST_RUN.md`；2026-12-05 抽取直接应用时 U6 5/6 = 83.3% `critical`、`limit_source=llm extraction`；加入料号缓存后由 `cache:C181692` 提供同值，抽取 `applied=[]` | 通过 |
| A29 | 真实运行存档 | 下载来源/许可、命令、请求/响应、哈希、前后计数 | `docs/HOST_RUN.md`、`docs/REAL_CASE.md`、`docs/host-run/` | 通过 |
| A30 | 误报/漏报修正记录 | 逐条记录真实工程暴露的问题与修复 | `docs/REAL_CASE.md` 第 7 节；新增回归测试 | 通过 |
| A31 | 零电位差不当通过 | 同网两脚、不同网络但声明电压相同 → `zero_voltage_differential`，提示串联元件需工作电流/压降 | `tests/test_rules.py` 两个回归用例；真实工程 25 项由 pass 转 unknown，另有 1 项电流原本即 unknown | 通过 |
| A32 | 0Ω 不崩溃 | 功率/电流在 R≤0 时判 `zero_resistance`，不执行除法 | `tests/test_rules.py`；原 ZeroDivisionError 复现后修复 | 通过 |
| A33 | finding 唯一标识 | `id = rule:component_id`，不再用位号；多 Board 同位号不冲突 | `tests/test_rules.py::test_finding_id_uses_component_id_not_designator` | 通过 |
| A34 | 限值入参校验 | 额定值必须 >0；非数值/负数/NaN 给结构化 `RatingInputError`，写入 `llm.errors`；`"6 V"` 可解析 | `tests/test_normalize.py` 参数化用例；`tests/test_report.py` | 通过 |
| A35 | 多电源域保守判定 | 单额定值 + 多电位：超限 → `multi_rail_ambiguous`；通过边界与 50% 下界之间 → `multi_rail_understated`；低于下界 → 正常通过。两个已连接端子的两端负载按压差，连接器/开关等触点类、IC/模块/MOSFET（即使只连两脚）及更多已连接引脚器件按对地电压 | `tests/test_rules.py` 多电源域回归、下界与按已连接引脚数选模式用例 | 通过 |
| A36 | 编码与合并 | 无 BOM UTF-16LE/BE 按 NUL 字节识别；多页器件合并引脚；BOM 去重策略统一为首行 | `tests/test_netlist.py` 三个用例 | 通过 |
| A37 | 四值 verdict 与脱敏 | `fail/warn/incomplete/pass`；`--redact` 省略器件表/网络引脚/未映射清单/rail 映射 | `tests/test_rules.py`、`tests/test_report.py`；真实工程报告脱敏 | 通过 |
| A38 | 版本与 CI | `pyproject`/`__init__`/`--version` 统一 0.9.0；GitHub Actions 跑非 e2e + 离线示例 | `tests/test_cli.py`；`.github/workflows/ci.yml` | 通过 |
| A39 | 离线网表审查 | `scan --netlist --bom` 直接读取 `.enet`/BOM，不依赖 lceda-pro；报告标记 `offline (no lceda-pro)` | `examples/offline/`；`tests/test_offline.py`；实测 `verdict=fail total=8 violation=2 critical=1 unknown=2 pass=3` | 通过 |
| A40 | 厂商注册表与适配器 | 19 个适配器（15 家模型厂商 + 3 家推理服务商 + 1 个本地运行时）、4 种线路协议（OpenAI 兼容 / Anthropic Messages / Gemini `generateContent` / Cohere v2 chat）；密钥仅从环境变量读取，本地运行时免密钥；HTTP 请求默认带 `margin-sentinel/<版本>` UA，可用 `llm.user_agent` 覆盖；`margin-sentinel vendors` 输出注册表 | `tests/test_vendors.py`、`tests/test_vendor_registry.py` 本地 mock 服务器验证路径、鉴权头、请求体、UA、错误处理、Cohere v2 解析、免密钥模式 | 通过（mock；真实运行记录见 A46，其余厂商待补跑） |
| A41 | 厂商验证脚本 | `scripts/verify_vendor.py` 用真实 IP5306 手册抽取 6.0 V，记录厂商/模型/端点/协议/传输/模型厂商/命令/哈希/耗时/证据；`scripts/verify_matrix.py` 按 `scripts/vendor_matrix.json` 批量验证并生成 `docs/vendor-runs/SUMMARY.md` | `--help`、真实样例文件；6 条真实 API 记录（厂商模式 DeepSeek 直连、Anthropic/Gemini 经 `eazydata.org` 中转；OpenAI 兼容入口 `grok-4.7`/`gpt-5.6-terra`/`glm-5` 经 `eazydata.org/v1`）；`docs/VENDOR_RUN.md`；`tests/test_vendor_registry.py` 覆盖 transport 判定、model_vendor、矩阵 argv、汇总分类与 dry-run | 通过（6 条真实 API 运行） |
| A42 | 配置校验 | 缺失/非法 JSON/OSError 给出明确错误；阈值有限且 critical≤violation；rail 可 0/负但仍须有限；正则、额定值与 `part_ratings_cache`（目录、正整数或 null 有效期）校验 | `tests/test_config.py`、`tests/test_cli.py` | 通过 |
| A43 | 报告可移植与限值类型 | 参考报告使用相对工程路径；Markdown 阈值动态读取配置；新增限值类型统计；LLM 头部仅在实际启用时显示厂商/模型 | `reports/*.md`、`tests/test_report.py` | 通过 |
| A44 | 赛事材料 | README 顶部统一话题、中文 README、验收表、提交清单、逐项对照、视频文案模板 | `README.md`、`docs/SUBMISSION.md`、`docs/EVENT_COMPLIANCE.md`、`demo/README.md` | 通过 |
| A45 | 厂商运行记录目录 | `docs/vendor-runs/README.md` 说明记录格式与当前状态，避免把 mock/fixture 当实测 | `docs/vendor-runs/` | 通过 |
| A46 | 真实厂商运行记录（6 条） | `verify_vendor.py` 对 IP5306 手册抽取 6.0 V。厂商模式：DeepSeek `deepseek-chat` 直连 `ok=true`/1332.4 ms；Anthropic `claude-sonnet-4.5` 经 `eazydata.org` 中转 `ok=true`/6618.0 ms；Gemini `gemini-3.1-pro` 经同一中转 `ok=true`/18901.1 ms。OpenAI 兼容入口：`grok-4.7`/22886.2 ms、`gpt-5.6-terra`/17574.2 ms、`glm-5`/17946.5 ms 经 `eazydata.org/v1`，均 `ok=true`，记录 `vendor=openai` | `docs/vendor-runs/deepseek-deepseek-chat-20261205T083042Z.json`、`anthropic-claude-sonnet-4.5-20261205T113319Z.json`、`google-gemini-3.1-pro-20261205T113338Z.json`、`openai-grok-4.7-20261205T114245Z.json`、`openai-gpt-5.6-terra-20261205T114303Z.json`、`openai-glm-5-20261205T114321Z.json`（均位于 `docs/vendor-runs/`） | 通过（真实 API / 中转） |
| A47 | 错误信息密钥脱敏 | `_post_json` 与 OpenAI/Anthropic/Google 响应错误统一经 `scrub_secrets`；`verify_vendor.py` 记录与扫描报告/Markdown 均不回显已知格式：URL `key=`、`key:`/`Key =`、JSON `key`/`token` 字段、`Authorization`、`x-api-key`、`sk-`、`AIza`。自定义网关的其它格式不在保证范围 | `tests/test_vendors.py` 的 mock 401 回显用例；`test_scan_error_report_and_markdown_do_not_contain_the_key`、`test_verify_vendor_record_scrubs_error_details`、`test_scrub_secrets_leaves_benign_identifiers_alone` | 通过 |
| A48 | 非 JSON 模型回复降级 | 模型返回自然语言或非对象 JSON 时记录 `llm.errors` 并继续生成报告，不中断整次扫描 | `tests/test_vendors.py::test_non_json_model_reply_degrades_to_unknown_instead_of_crashing` | 通过 |
| A49 | LED 耐压别名修正 | 移除 `Voltage - Forward (Vf) (Max)` 耐差别名；LED 正向压降不再被当作反向耐压，缺少反向耐压时判 `unknown` | `tests/test_normalize.py::test_led_forward_voltage_is_not_used_as_a_reverse_voltage_rating` | 通过 |
| A50 | 多电源域 80%–100% 行为 | 绝对最大值多电源域在 80%–100% 仍按单一限值判 `critical`（如 IP5306 5/6 = 83.3%）；超过 100% 判 `multi_rail_ambiguous`；低于下界（绝对 40%、工作 50%）按正常通过，文档已明示 | `tests/test_rules.py::test_multi_rail_between_80_and_100_percent_stays_critical_by_single_limit_rule`、`test_multi_domain_guard_has_lower_bound` | 通过（有意设计） |
| A51 | 多电源域低电位假通过守卫 | 3.0 V/3.5 V 对 6 V 单限值原会 58.3%/66.7% 通过，现判 `multi_rail_understated`；16.7%/31.3%/41.7% 低于下界按 pass；两端 `other`/LED/R/C 仍按压差；两端 connector/switch 恢复按对地最高电位，避免 48 V/33 V 触点被 15 V 压差误判通过；蜂鸣器/保险丝仍按两端负载压差 | `tests/test_rules.py::test_multi_domain_below_critical_is_unknown_not_silent_pass`、`test_multi_domain_guard_has_lower_bound`、`test_two_pin_load_kinds_use_differential_mode`、`test_two_pin_contact_kinds_use_ground_reference`、`test_two_pin_buzzer_uses_terminal_differential`、`test_multi_pin_connector_stays_ground_referenced`、`test_connector_single_rating_is_not_treated_as_multiple_domains` | 通过 |
| A52 | LLM 抽取电流门禁与来源校验 | 抽取响应新增 `source_section` / `limit_class`；`current_rating_a` 仅当来源为绝对最大额定值（及同义章节）才保留为元数据，默认不写入 `current_limit_a`、不参与判定；缺章节、非绝对最大章节、分类矛盾、非法值写入 `rejected` 并置 null；人工 `part_ratings` 优先且不受影响；旧响应缺新字段仍可解析；host 模式共用同一路径 | `tests/test_llm.py` 缺章节/章节不匹配/旧 schema/人工配置优先/电流不参与判定/提示词与响应 schema 用例；`tests/test_vendors.py` 来源字段解析；`scripts/verify_vendor.py` schema 1.1，`ok` 仍只看电压；电流门禁单独上线时 EDA-Pager 95 项计数不变 | 通过 |
| A53 | 离线料号额定值缓存 | 按供应商料号读取本地 JSON（`supplier_part`/`voltage_max_v`/`power_w`/`current_rating_a`/`source_url`/`fetched_at`/`notes`）；文件名与料号一致、额定值正数且至少一个非空、来源和时间必填；过期/非法条目跳过并写 `warnings`；优先级为属性 > `part_ratings` > 缓存 > LLM 抽取；`limit_source` 区分 `cache:<料号>` 与 `config:part_ratings[<料号>]`；运行时和 CI 不联网 | `tests/test_part_cache.py`（命中/缺失/非法/过期/来源/配置覆盖/抽取优先级/仓库缓存有效性）、`tests/test_normalize.py` 别名与优先级用例；`data/part_ratings/C14663.json`、`C181692.json`；EDA-Pager B 由 `cache:C181692` 判 U6 临界 | 通过 |
| A54 | 电源轨电压草稿推断 | `scripts/infer_rails.py` 从 `.enet` 生成 `{schema_version, generated_at, source_netlist, rails, conflicts, warnings}`；网络名复用 `rail_name_patterns`，`Output Voltage`/`输出电压`/`Vout` 需定位到 `VOUT`/`OUT`/`OUTPUT` 引脚，电源符号仅在带电压属性时纳入；每条候选带 evidence 与 confidence；同网不同值列入 `conflicts` 且不写入 `rails`；`--config-snippet` 只输出未确认草稿；脚本只读，`scan` 行为不变 | `tests/test_infer_rails.py` 14 个用例（网络名、属性+输出引脚、引脚缺失/未连接、冲突、无候选、单位、电源符号、多输出、非法值、自定义模式、确定性顺序、CLI 草稿与 snippet 输出）；EDA-Pager 实测 3 个候选、0 冲突、0 警告 | 通过 |
| A55 | 串联回路电流估算 | `pinInfoMap` 的引脚名保留到内部模型；`topology.py` 仅对两类明确拓扑估算：LED 的 `A`/`K` 可识别且与单只电阻构成唯一串联支路、两端网络电压已知时 `I=(V_supply−V_return−Vf)/R`（Vf 取属性，区间取低值，缺失按 2 V 假设）；电阻两端电压均已知时 `I=|V1−V2|/R`，不推断分压中点负载电流。来源 `topology:led_series`/`topology:divider`，带 `estimated: true` 与 `assumptions[]`；配置 `current_estimates` 优先；电阻两端估算在 `assumptions[]` 中注明两端按硬源处理、由有源器件驱动的上拉/下拉电阻实际电流可能明显高于估算值。配置 `topology.enabled` / `led_series` / `divider` 或命令行 `--no-topology` 可关闭估算，关闭后的配置写入报告 `config` 段，显式 `current_estimates` 不受影响。finding 的 `measured` 标「（估算）」、`basis` 显示来源，JSON 顶层含 `estimated`/`assumptions`；脱敏报告移除拓扑网络明细。多路径、LED 并联旁路、开路、电压缺失、候选不唯一、0Ω 均不估算并保持 `current_stress_unavailable` | `tests/test_topology.py` 17 个用例（LED 正常/缺 Vf/单位/区间/多电阻/并联旁路/中点多余引脚/开路/反接/无 A-K 名、分压正常/中点缺失、配置覆盖、脱敏、缺 Vf 说明不承诺固定百分比、分压假设提示有源器件、开关整体关闭/分别关闭/保留配置估算/返回计数）；本地实测 `388 passed, 4 deselected`；EDA-Pager 复跑覆盖 0 条，电流 unknown 仍为 13（12 `current_stress_unavailable` + 1 `zero_voltage_differential`），总 unknown 52、通过 42、临界 1 不变 | 通过 |

### v0.9.0 增量验收

| 编号 | 目标 | 验证与范围 | 状态 |
| --- | --- | --- | --- |
| A66 | 多板隔离、图纸包与分单元选择 | [四板实机](BOARD_BENCHMARK.md)导出 71 页，2,225 个可定位位号。每板抽查两次真实选中，含多页及分单元。`scripts/test_eda_ready.cjs` 覆盖延迟就绪与错误项目。 | 通过 |
| A67 | 缺电压时可补录与离线复算 | [复算指南](RECHECK.md)、`tests/test_recheck.py`。9 项待确认复算为 2 违规、1 临界、6 通过。拒绝串用和损坏的文件。 | 通过 |
| A68 | 手册数值可回溯，章节冲突时拒绝 | `tests/test_datasheet_flow.py` 和[宿主证据](DATASHEETS.md)。拒绝错标的 5.5 V，接受第 10 行的 6 V。同料号多位号共用请求。 | 通过 |
| A69 | 负电源与电阻工作限值 | `tests/test_working_limits.py` 核对正负电源间压差、过载与稳态的区别、27 条新增型号的功率约束。四板 663 条检查补到稳态限值但仍缺网络电压。 | 通过 |
| A70 | 枚举输入电压与电阻公差组合 | `tests/test_corners.py`、[示例](../demo/corners.study.html)。R1 从 96.0% 上升到 101.1%，500 mW 假设下为 50.5%。原方案仍触发拦截。 | 通过 |
| A71 | 反算压差并列出优先核对的资料 | `tests/test_triage.py` 检查临界与违规点的两侧、正负压差、工作上限及电容降额。四板可反算 2,371 项，[适用范围](TRIAGE.md)限于两端阻容。 | 通过 |
| A72 | 新装环境与浏览器交互 | `scripts/check_wheel.py` 隔离安装，`scripts/build_kit.py` 在无 pip 的虚拟环境解压复验。真实 Chrome 点选六份报告和主片的七个章节，检查手机端宽度。 | 通过 |
| A73 | 无声视频和命令复现 | [19 段字幕](../demo/walkthrough.srt)、[实测数据](../demo/walkthrough-evidence.json)、[复拍步骤](../demo/README.md)。110 秒，完整解码 2,750 帧，无音轨。非实时模式读取已有导出。 | 通过 |
| A74 | 独立校核引脚电压 | [正负偏压与掉电实验](PIN_LIMITS.md)和[EDA-Pager 实机对照](pin-benchmark.json)。原 95 项逐项一致，新增 7 项，实机选中 Q1 与 U2。 | 通过 |
| A75 | 拒绝错误的数量与单位 | [手册说明](DATASHEETS.md)。`tests/test_evidence_units.py` 覆盖压摆率、增益、分数、相对电压及开启阈值。 | 通过 |
| A76 | 本地模型接入与原文核验 | [四套 GGUF 的两轮实测](local-runs/README.md)包含 304 次请求与 3 次截断。`tests/test_supply.py` 检查摘要、章节、换序、缺失回答与真实宿主复算。 | 通过 |
| A77 | 离线对照模型回答 | [单文件复核台](../demo/model-lab.html)由 `scripts/model_lab.py` 逐字复验，`scripts/test_model_lab.cjs` 测试 200 种浏览组合、4 个快捷案例及按需复问的 7 组变化。 | 通过 |
| A78 | 防止误用 IC 手册上限 | [供电证据与接线复核](DATASHEETS.md)。`tests/test_supply_scope.py` 验证输出脚、使能脚、短时电压、供电冲突、偏置地及离线复算。 | 通过 |
| A79 | 独立判断输入工作区间与极限 | [IP5306 六工况](OPERATING.md)。`tests/test_operating.py` 覆盖过低、过高、边界、带偏置参考、复算和脱敏。浏览器测试六行定位与缺少可比条件时隐藏极限线。 | 通过 |
| A80 | 多网络直流约束与冲突证据 | [中点未知实验](BOUNDS.md)逐点回放 176 个正向结果。`tests/test_bounds.py` 另以 250 组固定种子小网络枚举简单路径，核实边界与冲突。四板涉及 1,234 条未知网络，其中 900 条得到双侧界限。 | 通过 |
| A81 | 按确切网名追溯约束 | CLI `triage --net` 和 MCP `net` 给出相连器件的检查、界限与路径。`tests/test_bounds.py` 核对跨网、已知电位和长链截断。网页测试覆盖中文、特殊字符和大小写，完整报告仍可查看全板。 | 通过 |
| A82 | 本机模型回答与 MCP 工具联调 | [Qwen 会话](AGENT_SESSION.md)记录三次真实推理与九次调用。重放时另从同一份报告分别补两条网络，核对拒绝旧表、分支统计及真实子进程返回。`tests/test_agent_case.py` 检查错误摘要、错误记录和离线行为。 | 通过 |
| A83 | 无声短片与逐句回看 | [54 秒短片](../demo/margin-sentinel-agent.mp4)含 11 句字幕，已完整解码 1,350 帧。`tests/test_demo_video.py` 检查两部片的单视频轨与连续字幕。真实 Chrome 离线点验 15 个章节和 30 句字幕，`scripts/test_study_ui.cjs` 检查切片与字幕同步。 | 通过 |
| A84 | 两条电压输入的组合复核 | [七电容示例](../demo/paired.html)对照全部六种组合和两个额外工况。[260 组随机对照](../tests/test_rail_plan.py)核对全局选择和指定首网。四板按板穷举 386,389 组，最大覆盖数一致。[适用范围](TRIAGE.md#只能核对两条电压时) | 通过 |
| A85 | 四模型会话与按需换序 | [两轮独立实测](agent-runs/README.md)保留弃答与错误提议。`python scripts/agent_matrix.py` 重跑 67 次 MCP 调用，并独立复核 86 次手册回答。`tests/test_agent_matrix.py` 验证触发条件和记录一致性。 | 通过 |
| A86 | 离线压差试算 | [两端电位与纯压差](TRIAGE.md#在浏览器里试算)保留原报告，支持严格工作上限及临界配置。`scripts/test_study_ui.cjs` 在 480 组输入上对照 3,740 个 Python 正向等级。[四板独立核对](BOARD_BENCHMARK.md)另有 23,710 次等级比较。 | 通过 |
| A87 | 两分钟参赛片和三片切换 | [参赛片](../demo/margin-sentinel-contest.mp4)含 23 句中文字幕与操作音效。FFmpeg 完整解码 3,000 帧，逐帧对照画面和字幕区。合成音轨前后视频流摘要一致。AAC 为 48 kHz 双声道，每声道解码 5,760,000 个采样。[核对记录](../demo/contest-evidence.json)。Chrome 离线点验三部片的 23 个章节、53 句字幕和 17 个报告入口。在报告中切换 C1、R1 后可从原处继续播放。 | 通过 |
| A88 | 本机工作台导入与复算 | 首页 BUS 试算的 81 档与工作台复算逐档核对，同时检查功率曲线坐标、毫瓦数和方案对比刻度。[浏览器测试](../demo/film/check_player.cjs)覆盖曲线拖动、方向键跨越阈值和触屏点选。[使用说明](WORKBENCH.md)。`node scripts/test_workbench_ui.cjs` 实际启动 Chrome，核对六种宽度、拖放、BOM、补录、复算、下载、表单异常和无页面外部请求。 | 通过 |
| A89 | 电压建议的适用范围 | [候选测试](../tests/test_infer_rails.py)与[工作台测试](../tests/test_workbench.py)覆盖带符号电位、分域候选、控制信号、冲突保留、精确边界和多器件约束路径。 | 通过 |
| A90 | 从工程副本定位 | [实机测试](../scripts/test_workbench_project.cjs)通过启动脚本打开自建工程，C1 在 40 V 时临界、52 V 时违规，两次均定位到 P1 同一坐标，原文件内容未变。[实测图](../demo/workbench-c1.png) | 通过 |
| A91 | 四板真实浏览器与下载复验 | [独立对照](workbench-benchmark.json)。初审和单条假设后共 6,420 行与从导出文件重扫一致。四份 ZIP 解压复算后的完整数据一致。另计候选假设下可判定的检查，基础 20 项、扩展 110 项，未实测板上电压。 | 通过 |
| A92 | 参赛材料与复现命令 | [自动检查](../tests/test_submission.py)核对 README 和视频简介原稿中的完整话题，检查简介时间与字幕对应。按[案例说明](JUDGE_CASES.md)核验四个 CLI 案例、各自的退出码，以及位号不存在时的错误和恢复。视频发布页的最终可见性及话题显示需另行核实。 | 仓库通过 |
| A93 | OpenAI Codex 提取手册限值 | [实测记录](codex-run.json)与[复跑步骤](VENDOR_RUN.md#codex-cli)。`python scripts/verify_codex.py` 离线核对 IP5306 第 10 行的 VIN 6 V，候选从 1 项待确认变为 9 项通过，原设计仍有 2 项违规。 | CLI 实测与离线复算通过 |
| A94 | OpenAI Responses API | [模拟 HTTP 测试](../tests/test_openai_responses.py)检查请求、网表联动、截断、拒答和异常。与历史 Chat Completions 记录分开统计。 | 模拟通过，未直连实测 |
| A95 | 工作台待确认清单 | [操作步骤](WORKBENCH.md#待确认项先查什么)。`tests/test_workbench.py` 与 `scripts/test_workbench_ui.cjs` 检查筛选、缺失电压覆盖、复算更新及下载包中的 `pending.json`。 | 通过 |
| A96 | 候选位号逐项试算 | [两份工况对照](OPTIONS.md)。`tests/test_options.py` 从独立导出的计划逐一重算，两份合成报告与自建 EDA 报告共 18 个组合。浏览器检查 16 种组合、下载及 48 次单项变更预览。 | 通过 |
| A97 | Codex 自选工具调用 | [实测记录](codex-trial.json)保存 6 次 MCP 调用和 4 个选择。`python scripts/codex_trial.py` 离线重新执行并与 16 种组合核对。 | 实测与离线重放通过 |
| A98 | 手册短时条件 | [回归测试](../tests/test_supply_scope.py)核对章节标题、折行、编号脚注。仅允许脉冲的限值不能直接用于直流判定。 | 通过 |
| A99 | 公开工程分压支路 | [四个工程重新导出](DIVIDERS.md)。151 个候选中选取四条支路。工作台与 CLI 在 260 个工况的结果一致，外部引脚需明确高阻假设，试算不影响原判定。 | 通过 |
| A100 | 模型自主探测与负载下限 | [14 次工具调用](divider-agent.json)按原参数重放，四个结果均有实探的相邻失败档。另核对 48 个候选与连续反算边界。 | 通过 |
| A101 | 独立仿真对照 | [ngspice 47 记录](divider-spice.json)与解析计算逐项核对 1,300 个量。验证 [SPICE 网表](../demo/dividers.cir)、异常输出、缺行、超差和页面交互。仅限理想分压直流工作点。 | 通过 |
| A102 | 接地电容分组试算 | [四板对照](BANKS.md)含 642 颗符合条件的电容。可试算 110 → 183 颗，按 +5% 假设有 10 颗转入临界。核对两个电压条件下的逐项结果、引脚冲突、缺失依据和报告隔离。引脚冲突时同时拦截试算及一键填入，保留手工补录。 | 通过 |
| A103 | 模型根据仿真结果选档 | [实际调用](CLOSED_LOOP.md)含 Codex 调用 ngspice 的 40 个直流工作点。另算 48 个候选的 240 个工作点，验证选档、相邻失败档和输入功率。 | 通过 |
| A104 | 参赛片与离线复验 | [四板审查记录](../demo/lab-notes.html)可回放两组电容及全部八次仿真。[浏览器测试](../scripts/test_lab_notes.cjs)核对 320 至 1440 像素宽度下的交互。[统一界面测试](../scripts/test_ui.cjs)包含章节时间和 11 处复验目标核对。 | 通过 |

`python scripts/quickcheck.py` 还会重放四项 Codex 实测、对比候选页、重算导出的最少改动组合。它执行视频中的六组校验、引脚实验、工作范围对照、中点电压推导、七电容复算、MCP 会话、四模型对照和手册抽取回放。`--live` 重新导出自建测试工程。[公开工程复验](BOARD_BENCHMARK.md)单独执行。自动化测试中的模型回答主要为模拟输入或本地回放。六条厂商运行记录保留原始日期。

### v0.8.0 增量验收

| 编号 | 目标 | 证据 | 结果 |
| --- | --- | --- | --- |
| A63 | 从风险项定位原理图并反查器件 | [交互报告](../demo/marginal.study.html) 与 [定位数据](../demo/marginal.study.json) 一致。Chrome 实际渲染确认 C1 圆圈位置。jsdom 验证鼠标、键盘、方案和工况联动 | 通过 |
| A64 | 在另一个副本上验证真实选择 | `tests/test_e2e.py` 在 JLCEDA Pro 4.1.128 的独立会话中依次定位 C1 和 R1，检查图元 ID 和返回的视口范围，改动报告坐标后拒绝定位 | 通过 |
| A65 | 离线查询和保密边界 | `tests/test_schematic.py` 覆盖 CLI 与 MCP 一致性、重复位号、无效坐标、预览异常、脱敏冲突和错误选中项 | 通过 |

### v0.7.0 增量验收

| 编号 | 目标 | 证据 | 结果 |
| --- | --- | --- | --- |
| A56b | 工况变化应触发复验，候选不覆盖原结论 | `tests/test_study.py`，36 V 基准通过，52 V 两项违规、1 项临界，候选通过 | 通过 |
| A57b | 保留未知项，避免空表和阈值误判 | `tests/test_review_boundaries.py`，空网表、浮点边界、异常输入 | 通过 |
| A58b | 模型值可定位，虚构量值不得填入 | `tests/test_rating_trace.py`，手册数量单位匹配、错误单位、拒绝 999 V | 通过 |
| A59b | 同一份离线报告可复验 | `scripts/test_study_ui.cjs`，jsdom 测试方案切换、选择、筛选、无匹配项；未人工检查浏览器布局 | 交互测试通过 |
| A60 | 限定同版本、同样例的厂商比较 | `tests/test_vendor_registry.py`，不同版本、样例及提示词分组，跨传输方式去重 | 逻辑通过，历史 6 条未计入新版实测 |
| A61 | Windows 无界面导出 | `doctor --probe` 实测连接成功且版本匹配，三个 .eprj3 均生成网表和 BOM，`tests/test_e2e.py` 四项通过 | 通过 |
| A62 | 视频和实测记录一致 | [18 段分镜](../demo/SCRIPT.md)、[导出摘要](../demo/evidence.json)、[同款工况报告](../demo/marginal.study.html)，FFmpeg 完整解码 | 通过 |

## 2. 三个案例的实际结果

运行命令（`scripts/run_cases.sh`）：

```bash
python3 -m margin_sentinel.cli scan --project cases/<case>/*.eprj3 \
  --config configs/default.json --out reports --report-name <case> --llm none
```

| 案例 | verdict | total | violation | critical | unknown | pass |
| --- | --- | --- | --- | --- | --- | --- |
| normal | pass | 5 | 0 | 0 | 0 | 5 |
| marginal | warn | 5 | 0 | 1 | 0 | 4 |
| violation | fail | 5 | 1 | 1 | 2 | 1 |

关键项：

- normal：C1 5/50 = 10.0%；R1 25 mW/100 mW = 25.0%；R2 2.5 mW/100 mW = 2.5%。
- marginal：C1 40/50 = 80.0%，正好落在 `critical_at`，判为 `critical`。
- violation：R1 2.304 W/0.1 W = 2304.0%，`violation`；C1 48/50 = 96.0%，`critical`；R3 的 `pin 2 net $1N5` 未映射，耐压与功率均 `unknown`。

## 3. 真实公开工程（EDA-Pager）

以下为历史记录。当前版本另有[四板导出与对照数据](BOARD_BENCHMARK.md)，包含最新 EDA-Pager 复验。

来源与许可：OSHWHub `https://oshwhub.com/course-examples/eda-pager`，作者 JasonYANG170，GPL 3.0，`allow_reprint=false`；附件匿名下载成功，无需登录。原始 `.epro2` 通过 `importProjectByProjectFile`（Offline Client Local Path，`fileFormat: eprj3`）转为 `.eprj3`。详细记录见 `docs/REAL_CASE.md`。

规模：64 个元件、50 个网络、244 个已连接引脚、1 个原理图页。审查耗时约 10–11 s。

| 运行 | 配置 | total | violation | critical | pass | unknown | verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 默认配置，无 rail 映射 | 95 | 0 | 0 | 11 | 84 | `incomplete` |
| B | `configs/eda-pager.json` | 95 | 0 | 1 | 42 | 52 | `warn` |
| C | B + 宿主提取 IP5306 手册 | 95 | 0 | 1 | 42 | 52 | `warn` |

B 的 42 个通过项都是非零应力项（36 个耐压 + 6 个电阻功率）；52 个待确认 = 13 个缺耐压属性 + 26 个电位差为 0（同网或两端映射到同一电压）+ 12 个无法仅由电压推算工作电流 + 1 个多电源域单一额定值可能低估应力（U2）；Q1 5/30 = 16.7% 低于下界，按正常通过。U6 的 6 V 绝对最大输入电压由本地缓存 `data/part_ratings/C181692.json` 提供（`limit_source=cache:C181692`），5/6 = 83.3% 判为 `critical`；C 的宿主抽取仍记录在 `llm.extractions`，但缓存已提供耐压，`applied=[]`，因此 B/C 计数相同。公开报告已用 `--redact` 去掉 64 个器件明细、50 个网络引脚、未映射网络清单和配置中的 48 条 rail 映射。

## 4. 测试清单

| 文件 | 覆盖内容 |
| --- | --- |
| `tests/test_normalize.py` | 单位解析、按器件类型的别名、电压区间、电感、电流估计只补缺失、正数限值校验、`part_ratings`/缓存只补缺失与优先级、料号/厂商别名 |
| `tests/test_rules.py` | 轨道解析、阈值边界、绝对/工作限值、同网两脚、零电位差、0Ω、多电源域、finding id、四值 verdict、耐压/功率/电流 |
| `tests/test_netlist.py` | `.enet` 解析、UTF-16LE BOM、无 BOM UTF-16LE、重复元件合并引脚、BOM 去重冲突、net index |
| `tests/test_part_cache.py` | 缓存 JSON 命中、缺失目录、非法 JSON、文件名/来源/时间/过期/空额定值校验、有效期关闭、仓库缓存有效性、`scan_netlist` 端到端来源统计 |
| `tests/test_infer_rails.py` | 网络名模式、输出属性+输出引脚、引脚缺失/未连接、同网冲突、无候选、单位解析、电源符号、多输出拒绝映射、非法值、自定义模式、确定性顺序、CLI 草稿与 snippet 输出 |
| `tests/test_topology.py` | LED+单只电阻串联（Vf 属性/缺失/单位/区间）、多电阻/并联旁路/中点多余引脚/开路/反接/无 A-K 名不估算、电阻分压两端已知与中点缺失、配置 `current_estimates` 覆盖、来源/估算标记/脱敏 |
| `tests/test_llm.py` | fixture 标注、host 请求/响应、none、openai 缺密钥、抽取只补缺失、提示词约束、来源章节/限值分类契约、抽取电流门禁、旧 schema 兼容、人工配置与缓存优先 |
| `tests/test_vendors.py` | OpenAI/DeepSeek/Anthropic/Google 的路径、鉴权头、请求体、默认与可覆盖 User-Agent、错误处理、建议改写、缺密钥；厂商默认值；错误回显脱敏、非 JSON 降级、记录文件不含 Key |
| `tests/test_vendor_registry.py` | 注册表完整性与厂商数量、每个厂商的协议/端点/默认值、Cohere v2 解析与异常信封、免密钥本地模式、厂商前缀配置、报告中的 protocol/vendor_label、`vendors` 子命令、`verify_vendor` 的 transport 与 model_vendor、`verify_matrix` 的 argv/汇总分类/标注/dry-run |
| `tests/test_mcp_server.py` | MCP 握手与协议版本回落、通知无响应、未知方法、非法 JSON 不中断、批量请求、`tools/list`、七个工具的参数与错误语义、stdio 子进程端到端 |
| `tests/test_offline.py` | 离线 `.enet` + BOM 摘要与关键 finding、`--fail-on`、参数组合错误、缺失文件、脱敏 |
| `tests/test_config.py` | 缺失配置、非法 JSON、NaN rail、critical>violation、非法正则、零/负 rail、缓存目录/有效期校验 |
| `tests/test_report.py` | Markdown「判定依据」「无法判定原因」「未映射网络」、`diagnostics`、限值类型统计、未知项不混入通过、JSON 往返、脱敏 |
| `tests/test_cli.py` | `--version` 与包版本一致、非法 `--rail`、缺失工程的结构化错误 |
| `tests/test_diff_reports.py` | 报告 diff 的 new/worsened/improved/resolved/unchanged 分类、id 兜底、unknown 迁移、配置/工程警告、`--fail-on-new` 退出码与 `--json-out` |
| `tests/test_eda.py` | 从 `--help` 提取版本号、`ExportResult` 警告列表隔离 |
| `tests/test_e2e.py` | 三个真实工程的完整 headless 审查与关键结论断言 |

实测（2026-12-10，Windows 11 x64 / Python 3.12.10，未安装 `lceda-pro`）：

```text
$ python -m pytest -m "not e2e"
388 passed, 4 deselected in 10.16s
$ python scripts/run_tests.py
388 passed, 4 skipped in 10.22s
```

CI 在 `ubuntu-latest` / `windows-latest`（Python 3.10 / 3.12）跑同一套非 e2e 测试与离线示例；本次提交推送后的 CI 数字以 GitHub Actions 为准，本文件不预先宣称。

端到端测试需要 `lceda-pro` 和 Xvfb；条件不满足时自动 skip，不会伪造通过。CI 只跑 `-m "not e2e"` 并额外执行一次离线示例。真实公开工程与宿主运行不纳入默认 pytest，避免依赖网络/大文件，证据单独存档。

## 5. 未验证 / 限制

1. 实测包含 Linux 4.1.126 和 Windows 4.1.128。其他版本和平台仍需验证。
2. 三个自建案例是测试电路。四个公开工程主要验证导出、定位和规则复算，没有进行量产设计签核。
3. 浏览器已做目视和交互验证。连接关系仍以导出网表为准，T 型连接、junction 及自动网络名需要人工复核。
4. 没有做热、浪涌、EMC、寿命、降额曲线等检查；规则范围见 README。
5. 器件库额定值可能缺失或过时；`part_ratings`、本地料号缓存与 LLM 抽取都需要可追溯出处，缓存超过 `max_age_days` 会被跳过。
6. 真实 API 记录共 6 条，适配器共 19 个：厂商模式 3 条为 DeepSeek `deepseek-chat` 直连、Anthropic `claude-sonnet-4.5` 与 Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；OpenAI 兼容入口 3 条为 `grok-4.7`（xAI）、`gpt-5.6-terra`（OpenAI）、`glm-5`（智谱）经 `eazydata.org/v1`（均 `ok=true`，2026-12-05），记录 `vendor=openai`，只验证兼容适配器与中转入口，不代表对应厂商原生协议。六条记录的 `current_rating_a` 均返回 2.4 A（典型负载电流），说明模型对额定值语义仍有偏差；这些值现在只作为元数据保留、不参与判定，需人工复核。5 条中转记录不代表厂商直连。其余 15 个注册厂商（含 Cohere 原生协议与 Ollama 本地模式）只有本地 mock HTTP 测试，没有真实运行记录。
7. 宿主模式只用 1 个真实器件（IP5306）验证，`pdftotext` 只处理过这一份可复制文本 PDF；未做多器件抽取准确率评估，扫描版 PDF 需要 OCR。
8. 手册核对支持数值、单位、可识别的章节及摘要。多列表格、引脚适用性和具体工况仍需工程师核对。置信度不参与判定。
9. `.epro2` 不能直接打开，依赖编辑器 `importProjectByProjectFile` 转换；其他旧格式未验证。
10. 端到端测试要求可用的 EDA CLI。Windows 使用 `MARGIN_EDA_BINARY`，必要时设置 `MARGIN_EDA_WORK_ROOT`。Linux 还需显示服务和适用的非 root 用户。
11. 常规两端负载检查中，同网两脚、不同网络但声明电压相同、0Ω 电阻一律判 `unknown`，可能把确实无应力的项目也列入待确认；这是有意的保守策略。
12. 多电源域器件只有一个额定值：最高电位超过它时判 `multi_rail_ambiguous`；通过边界（绝对最大值按降额线，工作上限为 100%）与其 50% 下界之间判 `multi_rail_understated`；更低的比值按正常通过。绝对最大值 80%–100% 区间仍按单一限值判 `critical`，用户可另配 `pin_limits` 对指定端子进行独立复核。两个已连接端子的两端负载按引脚间压差；连接器/开关等触点类按触点对地最高电位；IC/模块/MOSFET 即使只连两脚也按最高引脚对地电压，避免 GND 未画进网表时压差掩盖对地过压；已连接 3 脚及以上也按最高引脚对地电压；其余按已连接引脚数而非识别类型选择，封装空置引脚不计。四脚 Kelvin 接法（4 脚连到 2 个网络）会因「已连接 3 脚及以上按对地」规则计算，可能高估应力，需人工复核。蜂鸣器、保险丝是两端负载，仍按压差；连接器/开关/保险丝等单一触点额定值通常不触发多电源域守卫。
13. 公开真实工程报告已脱敏，不能从仓库重建上游 64 器件/50 网络的完整连接；复现需自行下载 `.epro2`。
14. 厂商模式向选定端点发送手册文本，启用改写时还可能发送位号及网络等信息。脱敏输出不代表禁止外发。见[数据流向](DATASHEETS.md#数据流向)。
15. 离线模式只读取已导出的 `.enet`/BOM，不重新打开工程，也没有 EDA 版本、页面和导出警告；工程变更后必须重新导出。
16. 统一参赛话题以官方原文为准：`#嘉立创EDA AI生态热身赛`。README、demo 文案、SUBMISSION 与视频标题/简介必须完整保留该字符串，不得增删空格或使用其他长短变体。
17. 电源轨推断只读且仅作草稿：网络名模式不是电气测量，`Output Voltage` 也不是绝对最大额定值；引脚名不可用或多输出时脚本只告警不猜值，冲突项不进入 `rails`。确认前不得把 `--config-snippet` 直接用于正式审查。
18. 赛事评审权重和专项加分规则尚未公布；本仓库只按公开要求准备材料，不预测得分。
19. LICENSE 为 MIT，`pyproject.toml` 与打包元数据一致；不再存在“未添加 LICENSE”的缺口。
