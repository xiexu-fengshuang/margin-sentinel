# 赛事要求逐项对照（EVENT COMPLIANCE）

- 赛事：[AI驱动硬件开发工具生态热身赛](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)
- 赛道：AI Agent（独立 Agent / Agent Skill / Workflow，须接入模型）
- 报名与作品提交：2026-12-03 至 **2027-02-12**
- 评审结果公示：2027-03-01 至 03-08
- 对照日期：2026-12-13

本版另附[工况复验与候选比较](STUDY.md)。演示视频为 v0.6.0 历史运行，厂商记录为 2026-12-05 历史运行。新版本将按代码版本、手册文本、提示词、料号及预期值分组。目前 v0.7.0 没有新增线上厂商验证。

## 1. 官方要求逐项映射

### 01 开源交付

| # | 官方要求 | 状态 | 仓库证据 / 命令 / 产物 |
| --- | --- | --- | --- |
| 1.1 | GitHub 公开仓库，公开源码与开发记录，方便评委复现 | 已满足 | <https://github.com/xiexu-fengshuang/margin-sentinel>（public）；未压缩源码；`git log`、`README.md` 快速开始与 `docs/REAL_CASE.md` 提供复现路径 |
| 1.2 | 提供中文 README 和目标验收表 | 已满足 | `README.md`（安装、快速开始、案例、规则、限制）；`docs/ACCEPTANCE.md`（A0–A60，含验证证据），README 顶部与「测试与验收」均有直达链接 |
| 1.3 | 从项目启动起保留真实、连续的 Commit/PR 记录，不得临近截止日期一次性上传成品 | 部分满足，需持续提交 | `git log` 为增量提交（功能/修复/文档分开），2026-12-05、12-07、12-08、12-10 均有提交；提交方应在赛期内按开发节奏继续提交，不要在截止前集中导入 |
| 1.4 | 至少 3 个可运行测试案例；README 写明安装步骤、运行命令和各案例预期结果 | 已满足 | `cases/normal`、`cases/marginal`、`cases/violation`（另有 `examples/offline`）；`README.md`「安装」「快速开始」「三个真实验证工程」「离线审查」给出命令与预期；实测 `normal` pass 5、`marginal` warn 4+1 临界、`violation` fail 1 违规+1 临界+1 通过+2 待确认，离线 `fail total=8` |
| 1.5 | README.md 完整保留统一参赛话题 | 已满足 | `README.md` 第 3 行与「赛事提交与复现」均含精确原文 `#嘉立创EDA AI生态热身赛`；全仓已清除长短变体 |

### 02 功能演示

| # | 官方要求 | 状态 | 仓库证据 / 命令 / 产物 |
| --- | --- | --- | --- |
| 2.1 | 演示视频须在评审期间可正常查看 | 需用户本人完成 | 本地 `demo/margin-sentinel-demo.mp4`（v0.6.0 重录）已核验：MP4/avc1、1280×720、25 fps、4609 帧 / 184.4 s、3,997,635 字节，`moov` 在 `mdat` 之前；2026-12-13 通过 FFmpeg 整片解码核验（`-v error -xerror -f null -`）；结尾卡已烧入参赛话题；上传平台、账号与可见性由提交方设置 |
| 2.2 | 说明目标用户、使用场景及需要解决的问题 | 已满足（仓库材料），视频上传文案需用户粘贴 | `demo/SCRIPT.md`「目标用户、场景与问题」；`README.md` 首段；`docs/SUBMISSION.md` 第 4 节简介模板 |
| 2.3 | 展示真实输入、操作过程和可核验结果，并演示条件变化或异常时如何处理 | 已满足 | 视频八段全部真实执行并捕获输出：`--version` 与 `doctor`（无 EDA 时返回结构化错误 `ok: false`，属异常路径）、`run_tests.py`（388 passed）、离线 `scan`（2 违规 / 1 临界 / 3 通过 / 2 待确认）、MCP stdio 服务器的握手与一次真实 `tools/call`、**条件变化**（`--rail VIN_40V=52` 使 C1 由 80% 临界变为 104% 违规，`diff_reports --fail-on-new` 退出码 1）、`infer_rails` 电源轨草稿、已归档真实工程报告与误报率 provenance（无独立复核署名时不输出百分比）。真实工程的现场 `scan --redact` 与 host 模式不在本视频内，由 `docs/REAL_CASE.md`、`docs/HOST_RUN.md` 与测试覆盖；详见 `demo/SCRIPT.md` |
| 2.4 | 对照立项目标说明已实现功能、现有限制及复现方法 | 已满足 | `README.md` 功能说明与 21 条限制；`docs/ACCEPTANCE.md`；`demo/SCRIPT.md`「完成情况、限制与复现」；`docs/REAL_CASE.md` |
| 2.5 | 视频标题/简介完整保留统一话题 | 需用户本人完成 | 上传时复制 `docs/SUBMISSION.md` 第 4 节或 `demo/README.md` 模板，标题/简介至少一处含精确原文 `#嘉立创EDA AI生态热身赛` |

## 2. 评审关注点与仓库证据

赛事说明：评审对照立项目标、代码、测试记录及视频逐项核验；采用四维度综合评审，**具体权重、难度分段和专项加分规则将在评审前公布**。下表只列可核验材料，不预测得分。

| 评审关注点 | 仓库证据 |
| --- | --- |
| 是否真正接入嘉立创 EDA / `.eprj3` | `margin_sentinel/eda.py` 调用 `lceda-pro open/invoke`；`js/export.js` 调 `sch_ManufactureData` 导出网表/BOM；三个 `.eprj3` 案例与 EDA-Pager 真实工程报告 |
| 是否解决真实工程问题 | 耐压/功率/电流降额、rail 映射、同网/零电位差/0Ω/多电源域保守判定、缺失参数单列、JSON+Markdown、`--fail-on` |
| 工程完成度 | 19 个厂商适配器（4 种线路协议）、MCP stdio 服务器、离线网表模式、离线料号额定值缓存、配置校验、报告限值类型统计、脱敏、CI、wheel 打包 |
| 可复现性 | `scripts/run_all.sh`、`scripts/run_cases.sh`、`scripts/fetch_real_case.sh`、`scripts/diff_reports.py`、`scripts/infer_rails.py`、`scripts/verify_matrix.py`、`margin_sentinel/topology.py`、`examples/offline`、`data/part_ratings`；本地实测 432 passed, 4 deselected |
| 模型接入与兼容性 | 厂商注册表 19 个适配器（15 家模型厂商 + 3 家推理服务商 + 1 个本地运行时）、4 种线路协议；`margin-sentinel vendors` 可查；四家厂商适配器 + 本地 mock HTTP 测试；6 条真实 API 运行记录（均 `ok=true`，`voltage_max_v=6.0`，2026-12-05）：厂商模式 DeepSeek `deepseek-chat` 直连、Anthropic `claude-sonnet-4.5` 与 Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；OpenAI 兼容入口 `grok-4.7`、`gpt-5.6-terra`、`glm-5` 经 `eazydata.org/v1`（`vendor=openai`）。记录见 `docs/vendor-runs/`，自动汇总见 `docs/vendor-runs/SUMMARY.md`；`verify_vendor.py` / `verify_matrix.py` 一键记录与批量补跑 |
| 真实性与边界 | 报告明确 `unknown` 不等于通过；LLM 抽取电流只作元数据、不参与判定，来源章节不符即拒绝；串联拓扑估算只在路径唯一、端点电压已知时给出，标 `estimated` 与 `assumptions`，配置优先；料号缓存带来源/抓取时间，非法或过期即跳过；README 21 条限制；公开工程报告脱敏；不宣称替代签核 |

## 3. 模型厂商验证状态

| 厂商 | 适配器 | 本地 mock 测试 | 真实 API 运行 |
| --- | --- | --- | --- |
| OpenAI 兼容（16 个厂商共用协议） | 完成 | 通过 | **已完成（经 `eazydata.org` OpenAI 兼容入口）**：`grok-4.7`、`gpt-5.6-terra`、`glm-5`，2026-12-05，三条记录均 `ok=true`（22886.2 / 17574.2 / 17946.5 ms）；`vendor=openai`，不代表 xAI/智谱原生协议已验证 |
| DeepSeek | 完成 | 通过 | **已完成（直连）**：`deepseek-chat`，2026-12-05，`deepseek-deepseek-chat-20261205T083042Z.json`（`ok=true`，1332.4 ms） |
| Anthropic | 完成 | 通过 | **已完成（中转）**：`claude-sonnet-4.5`，2026-12-05，`anthropic-claude-sonnet-4.5-20261205T113319Z.json`（`ok=true`，6618.0 ms） |
| Google Gemini | 完成 | 通过 | **已完成（中转）**：`gemini-3.1-pro`，2026-12-05，`google-gemini-3.1-pro-20261205T113338Z.json`（`ok=true`，18901.1 ms） |
| Cohere（v2 chat 原生协议） | 完成 | 通过 | 未实测（需 `COHERE_API_KEY`） |
| xAI / 阿里云百炼 / Moonshot / 智谱 / MiniMax / 百川 / 阶跃星辰 / 腾讯混元 / 讯飞星火 / Mistral | 完成 | 通过 | 未实测（需各自密钥） |
| Groq / Together AI / 硅基流动 | 完成 | 通过 | 未实测；推理服务商，不计为模型厂商 |
| Ollama（本地，免密钥） | 完成 | 通过 | 未实测（需本机 `ollama serve` 与模型） |
| 宿主 Agent（host） | 完成 | 通过 | 已完成 IP5306 手册闭环；按赛事口径不计厂商 |
| 离线 fixture | 完成 | 通过 | 不计厂商 |

真实运行命令与记录格式见 `docs/VENDOR_RUN.md`，自动汇总见 `docs/vendor-runs/SUMMARY.md`。Anthropic 与 Gemini 两条记录以及 3 条 OpenAI 兼容记录均经 `eazydata.org` 中转，不是厂商直连；OpenAI 兼容记录的 `vendor` 字段为 `openai`，不得据此宣称 xAI/智谱等厂商原生协议已实测通过。上述 6 条记录为 legacy schema `1.0`（无 `source_section` / `limit_class` / `transport`），未重跑；新记录 schema `1.2` 增加来源章节、限值分类、协议、传输方式与模型厂商，但 `ok` 仍只看电压，抽取电流默认不参与判定。**适配器已实现不等于厂商已实测**：其余 15 个注册厂商目前只有本地 mock HTTP 测试。

## 4. 统一参赛话题（官方原文）

统一参赛话题（一字不差）：`#嘉立创EDA AI生态热身赛`

- `README.md` 顶部、「赛事提交与复现」、`demo/README.md` 标题模板、`demo/SCRIPT.md`、`docs/SUBMISSION.md` 第 4 节均使用该原文。
- 全仓不再保留任何长短变体；提交前可用 `grep -rn "#嘉立创EDA" .` 核对，所有命中都应只包含上述精确字符串。
- 视频标题或简介由用户上传时填写，至少一处包含该原文，不能依赖平台自动截断或改写。

## 5. 提交前检查清单

- [ ] `python3 -m pytest -m "not e2e"` 通过（本地实测 432 passed, 4 deselected；无 EDA 环境全量为 432 passed + 4 skipped）
- [ ] `bash scripts/run_cases.sh` 三个案例结论与 README 一致
- [ ] 离线示例结论为 `fail total=8 violation=2 critical=1 unknown=2 pass=3`
- [ ] `margin-sentinel --version` 为 `0.7.0`
- [ ] `python3 -m margin_sentinel.mcp_server --list-tools` 输出 4 个工具；`tests/test_mcp_server.py` 通过
- [x] 6 条真实 API 记录位于 `docs/vendor-runs/`，且均 `ok=true`：厂商模式 DeepSeek `deepseek-chat` 直连；Anthropic `claude-sonnet-4.5`、Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；另有 3 条经 `eazydata.org/v1` OpenAI 兼容入口的记录（`vendor=openai`，模型 `grok-4.7`、`gpt-5.6-terra`、`glm-5`）（2026-12-05）
- [ ] 如需提高兼容性加分：提供密钥后运行 `python3 scripts/verify_matrix.py` 补跑其余厂商，并提交新记录与刷新后的 `docs/vendor-runs/SUMMARY.md`
- [ ] 视频标题或简介包含完整统一话题
- [ ] 视频在评审期间可公开查看
- [ ] 提交表单中的仓库 URL、视频 URL、项目简介与实际材料一致
- [ ] 报名信息由参赛者本人确认
