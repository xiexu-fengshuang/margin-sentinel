# 赛事要求逐项对照（EVENT COMPLIANCE）

- 赛事：[AI驱动硬件开发工具生态热身赛](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)
- 赛道：AI Agent（独立 Agent / Agent Skill / Workflow，须接入模型）
- [活动页面](https://activity.jlc-bbs.com/activity-detail/26120400562)列出的截止日期为 **2027-02-12**
- 评审结果公示：2027-03-01 至 03-08
- 对照日期为 2026-12-31。另见[主办方活动说明](https://activity.jlc-bbs.com/activity-detail/26120400562)与[赛事答疑](https://oshwhub.com/article/article_lmhssouw)。

v0.9.0 支持[未知电压的约束推导](BOUNDS.md)、[输入工作范围对照](OPERATING.md)、[引脚间电压核对](PIN_LIMITS.md)、[公差边界与图纸反查](STUDY.md)、[双网络补录和阈值清单](TRIAGE.md)、[离线补录](RECHECK.md)。[实机运行记录](../demo/walkthrough-evidence.json)来自 Windows 版 JLCEDA Pro 4.1.128。手册环节回放宿主回答，另有故意构造的反向测试。另有[四套权重本机实测](local-runs/README.md)与 304 次请求记录，含 3 次截断。独立的 [Qwen 与 MCP 会话](AGENT_SESSION.md)包含三次本地推理、九次实际工具调用。[四模型对照](agent-runs/README.md)保留两轮共 8 次会话、25 次本机推理和 67 次 MCP 工具调用。另有 86 次手册抽取请求。另有 [Codex CLI 手册抽取](VENDOR_RUN.md#codex-cli)和 [Codex 自主调用工具试算候选](OPTIONS.md)，与六条历史 HTTP 请求分开核验。

[公开工程分压对照](DIVIDERS.md)补充 14 次 Codex 自主探测与 260 个 ngspice 工况。可离线重放，局部直流试算保留输入假设。

## 1. 官方要求逐项映射

### 01 开源交付

| # | 官方要求 | 状态 | 仓库证据 / 命令 / 产物 |
| --- | --- | --- | --- |
| 1.1 | GitHub 公开仓库，公开源码与开发记录，方便评委复现 | 已满足 | <https://github.com/xiexu-fengshuang/margin-sentinel>（public）；未压缩源码；`git log`、`README.md` 快速开始与 `docs/REAL_CASE.md` 提供复现路径 |
| 1.2 | 提供中文 README 和目标验收表 | 已满足 | `README.md`（安装、快速开始、案例、规则、限制）；`docs/ACCEPTANCE.md`（A0–A104，含验证证据），README 顶部与「测试与验收」均有直达链接 |
| 1.3 | 保留持续开发的公开提交历史 | 可查 | 从 [12 月 5 日初版](https://github.com/xiexu-fengshuang/margin-sentinel/commit/10c5124c979c76c5eb8fb61ada34094d90542150) 到 [12 月 13 日图纸联动](https://github.com/xiexu-fengshuang/margin-sentinel/commit/c7f29be35d3cd9203e50ffb410b68c07861a4519)、[12 月 20 日中点约束](https://github.com/xiexu-fengshuang/margin-sentinel/commit/10ce3a5f9bf4bee135ea80cfd2fcfce6c2ea5603)、[12 月 29 日交互复验](https://github.com/xiexu-fengshuang/margin-sentinel/commit/b2355db59ae960e280033d1a6995648e58f7613c)。截至 `b2355db` 已有 78 次提交，涉及 13 个提交日期。[完整历史](https://github.com/xiexu-fengshuang/margin-sentinel/commits/main/) |
| 1.4 | 至少三个可运行案例，附安装、命令和预期结果 | 已验证 | [四个独立离线案例及异常恢复](JUDGE_CASES.md)与 [README 快速复验](../README.md#用一条命令复现-v090)。另有 `cases/normal`、`cases/marginal`、`cases/violation` 三个自建 EDA 工程。 |
| 1.5 | README 完整保留统一话题 | 已核对 | [中文 README](../README.md) 顶部与「赛事提交与复现」含 `#嘉立创EDA AI生态热身赛`。 |

### 02 功能演示

| # | 官方要求 | 状态 | 仓库证据 / 命令 / 产物 |
| --- | --- | --- | --- |
| 2.1 | 评审期间正常播放 | 仓库成片通过，平台待核 | [两分钟参赛片](../demo/margin-sentinel-contest.mp4)为 1080p、25 fps、H.264 视频与 AAC 音效，无旁白。[逐帧核验](../demo/contest-evidence.json)覆盖 3,000 帧。发布后按[清单](SUBMISSION.md#4-演示视频发布文案)复查公开可见性。 |
| 2.2 | 使用场景与问题 | 已展示 | 00:00 投板前审查。49 V 时同一颗电阻按标称阻值计算没有越限，下偏 5% 后功率占用达 101.1%。 |
| 2.3 | 真实操作、结果与异常处理 | 已展示 | 00:17 调压反算，00:32 切换 C1 工况并定位，00:57 拒绝 5.5 V 误答，01:02 核对原文确认 6 V，01:18 核对临界电容，01:37 试选阻值并对比功耗。[操作来源与时间表](../demo/README.md)区分了浏览器操作、三维示意和本机模型会话回放。 |
| 2.4 | 完成情况、限制和复现 | 已展示 | 01:47 用 48 个方案独立核对四条分压支路的选档。01:53 说明已实现公差复算、图纸定位和手册核验，仅核对设定的直流工况，示例电压未实测，投板前仍需人工复核。片尾给出 `index.html` 与 `python scripts/quickcheck.py` 两个入口。 |
| 2.5 | 视频发布话题或简介完整保留统一话题 | 文案已核，发布页待核 | [简介第一行](../demo/contest-description.txt)已写入完整话题。发布后请核对平台显示的简介。 |

以上时点均对应[参赛片字幕](../demo/contest.srt)。网页导出后用 CLI 复算的片段位于另附的 [110 秒工程演示](../demo/margin-sentinel-v0.9.mp4)，从 01:13 开始。

## 2. 评审关注点与仓库证据

赛事说明：评审对照立项目标、代码、测试记录及视频逐项核验；采用四维度综合评审，**具体权重、难度分段和专项加分规则将在评审前公布**。下表只列可核验材料，不预测得分。

| 评审关注点 | 仓库证据 |
| --- | --- |
| 是否真正接入嘉立创 EDA / `.eprj3` | `margin_sentinel/eda.py` 调用 `lceda-pro open/invoke`；`js/export.js` 调 `sch_ManufactureData` 导出网表/BOM；三个自建 `.eprj3` 案例与[四个公开样例的实机复验](BOARD_BENCHMARK.md) |
| 评委如何换自己的输入 | [本机审查台](WORKBENCH.md)支持打开网表和工程副本、按位号反查、改变电压并下载前后对照。四个公开工程补录前后共 6,420 行与 CLI 一致，4 份下载包复算一致 |
| 是否解决真实工程问题 | 耐压/功率/电流降额、rail 映射、同网/零电位差/0Ω/多电源域保守判定、缺失参数单列、JSON+Markdown、`--fail-on` |
| 工程完成度 | 19 个注册适配器和 5 种 HTTP 协议（含 Responses），另支持 Codex CLI、MCP stdio 服务器、离线网表模式、离线料号额定值缓存、配置校验、报告限值类型统计、脱敏、CI、wheel 打包 |
| 可复现性 | `scripts/quickcheck.py`、`scripts/build_kit.py`、`scripts/run_cases.sh`、`scripts/fetch_real_case.sh`、`scripts/diff_reports.py`、`scripts/infer_rails.py`、`scripts/verify_matrix.py`、`margin_sentinel/topology.py`、`examples/offline`、`data/part_ratings`；本地实测 1087 passed, 6 deselected |
| 模型接入与兼容性 | 厂商注册表 19 个适配器（15 家模型厂商 + 3 家推理服务商 + 1 个本地运行时）。另增 Responses 和 Codex CLI 两个入口。`margin-sentinel vendors` 可查；四家厂商适配器 + 本地 mock HTTP 测试；6 条真实 API 运行记录（均 `ok=true`，`voltage_max_v=6.0`，2026-12-05）：厂商模式 DeepSeek `deepseek-chat` 直连、Anthropic `claude-sonnet-4.5` 与 Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；OpenAI 兼容入口 `grok-4.7`、`gpt-5.6-terra`、`glm-5` 经 `eazydata.org/v1`（`vendor=openai`）。记录见 `docs/vendor-runs/`，自动汇总见 `docs/vendor-runs/SUMMARY.md`；`verify_vendor.py` / `verify_matrix.py` 一键记录与批量补跑 |
| 真实性与边界 | 报告明确 `unknown` 不等于通过；LLM 抽取电流只作元数据、不参与判定，来源章节不符即拒绝；串联拓扑估算只在路径唯一、端点电压已知时给出，标 `estimated` 与 `assumptions`，配置优先；料号缓存带来源/抓取时间，非法或过期即跳过；README 21 条限制；公开工程报告脱敏；不宣称替代签核 |

## 3. 模型厂商验证状态

| 厂商 | 适配器 | 本地 mock 测试 | 真实 API 运行 |
| --- | --- | --- | --- |
| OpenAI Codex CLI | 完成 | 通过 | [手册取值](codex-run.json)和[自选组合](codex-trial.json)，请求 `gpt-6.2-sol`，登录方式为 ChatGPT。单独记录，不重复计入 HTTP 厂商数 |
| OpenAI Responses API | 完成 | 通过 | 模拟测试，未直连实测 |
| OpenAI 兼容（16 个厂商共用协议） | 完成 | 通过 | **已完成（经 `eazydata.org` OpenAI 兼容入口）**：`grok-4.7`、`gpt-5.6-terra`、`glm-5`，2026-12-05，三条记录均 `ok=true`（22886.2 / 17574.2 / 17946.5 ms）；`vendor=openai`，不代表 xAI/智谱原生协议已验证 |
| DeepSeek | 完成 | 通过 | **已完成（直连）**：`deepseek-chat`，2026-12-05，`deepseek-deepseek-chat-20261205T083042Z.json`（`ok=true`，1332.4 ms） |
| Anthropic | 完成 | 通过 | **已完成（中转）**：`claude-sonnet-4.5`，2026-12-05，`anthropic-claude-sonnet-4.5-20261205T113319Z.json`（`ok=true`，6618.0 ms） |
| Google Gemini | 完成 | 通过 | **已完成（中转）**：`gemini-3.1-pro`，2026-12-05，`google-gemini-3.1-pro-20261205T113338Z.json`（`ok=true`，18901.1 ms） |
| Cohere（v2 chat 原生协议） | 完成 | 通过 | 未实测（需 `COHERE_API_KEY`） |
| xAI / 阿里云百炼 / Moonshot / 智谱 / MiniMax / 百川 / 阶跃星辰 / 腾讯混元 / 讯飞星火 / Mistral | 完成 | 通过 | 未实测（需各自密钥） |
| Groq / Together AI / 硅基流动 | 完成 | 通过 | 未实测；推理服务商，不计为模型厂商 |
| Ollama（本地，免密钥） | 完成 | 通过 | 未实测（需本机 `ollama serve` 与模型） |
| 本地 GGUF 辅助脚本 | 完成 | 通过 | 共享 llama.cpp 运行时。4 套权重在 10 份材料上按章节选行后采用 12/24，逐行换序核验后采用 19/24。[保留所有结果](local-runs/README.md)，不计入在线厂商 |
| 宿主 Agent（host） | 完成 | 通过 | 已完成 IP5306 手册闭环；按赛事口径不计厂商 |
| 离线 fixture | 完成 | 通过 | 不计厂商 |

真实运行命令与记录格式见 `docs/VENDOR_RUN.md`，自动汇总见 `docs/vendor-runs/SUMMARY.md`。Anthropic 与 Gemini 两条记录以及 3 条 OpenAI 兼容记录均经 `eazydata.org` 中转，不是厂商直连；OpenAI 兼容记录的 `vendor` 字段为 `openai`，不得据此宣称 xAI/智谱等厂商原生协议已实测通过。上述 6 条记录为 legacy schema `1.0`（无 `source_section` / `limit_class` / `transport`），未重跑；新记录 schema `1.2` 增加来源章节、限值分类、协议、传输方式与模型厂商，但 `ok` 仍只看电压，抽取电流默认不参与判定。**适配器已实现不等于厂商已实测**：其余 15 个注册厂商目前只有本地 mock HTTP 测试。

## 4. 统一参赛话题（官方原文）

统一参赛话题（一字不差）：`#嘉立创EDA AI生态热身赛`

[仓库首页](../README.md)与[发布简介](../demo/contest-description.txt)应同时保留完整话题。`python -m pytest tests/test_submission.py` 会检查话题、视频章节时间和四个案例的命令与结果。发布页仍需在未登录窗口展开简介核对。

## 5. 提交前检查清单

- [x] Windows 实机 1,093 项全部通过，含 6 项 EDA e2e。独立执行非 e2e 为 1087 passed, 6 deselected。
- [x] 三个自建案例的预期结论已由 Windows 实机 `tests/test_e2e.py` 验证。Linux 另提供 `bash scripts/run_cases.sh`。
- [x] 离线示例结论为 `fail total=8 violation=2 critical=1 unknown=2 pass=3`
- [x] `margin-sentinel --version` 为 `0.9.0`
- [x] `python3 -m margin_sentinel.mcp_server --list-tools` 输出 7 个工具；`tests/test_mcp_server.py` 通过
- [x] [Codex CLI 实测](VENDOR_RUN.md#codex-cli)附请求模型名、手册行号、复验命令和原方案与候选的结果。`python scripts/verify_codex.py` 默认离线。OpenAI Responses API 仅经模拟测试，二者均不增加 HTTP 厂商实测数。
- [x] 6 条真实 API 记录位于 `docs/vendor-runs/`，且均 `ok=true`：厂商模式 DeepSeek `deepseek-chat` 直连；Anthropic `claude-sonnet-4.5`、Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；另有 3 条经 `eazydata.org/v1` OpenAI 兼容入口的记录（`vendor=openai`，模型 `grok-4.7`、`gpt-5.6-terra`、`glm-5`）（2026-12-05）
- [x] 四个独立离线案例均有预期结果，错误位号与恢复操作有单独说明。
- [ ] 正式视频页面的简介完整显示统一话题
- [ ] 视频在评审期间可公开查看
- [ ] 提交表单中的仓库 URL、视频 URL、项目简介与实际材料一致
- [ ] 报名信息由参赛者本人确认
