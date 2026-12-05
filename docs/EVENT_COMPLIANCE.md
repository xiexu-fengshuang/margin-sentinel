# 赛事要求逐项对照（EVENT COMPLIANCE）

- 赛事：[AI驱动硬件开发工具生态热身赛](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)
- 赛道：AI Agent（独立 Agent / Agent Skill / Workflow，须接入模型）
- 报名与作品提交：2026-12-03 至 **2027-02-12**
- 评审结果公示：2027-03-01 至 03-08
- 对照日期：2026-12-05

## 1. 硬性提交要求

| # | 要求 | 状态 | 证据 / 说明 |
| --- | --- | --- | --- |
| 1 | GitHub 公开仓库 | 完成 | <https://github.com/xiexu-fengshuang/margin-sentinel>，public |
| 2 | 中文 README | 完成 | `README.md`：安装、快速开始、离线模式、规则、输出、案例、真实工程、LLM、赛事映射、限制 |
| 3 | 目标验收表 | 完成 | `docs/ACCEPTANCE.md`，A0–A45，含验证证据与结果 |
| 4 | 真实、连续的 Commit / PR 记录 | 进行中 | 仓库保留开发提交；本次改动完成后继续提交，不做一次性导入 |
| 5 | 至少 3 个可运行测试案例 | 完成 | `cases/normal`、`cases/marginal`、`cases/violation`；另加 `examples/offline` |
| 6 | README 写明安装步骤、运行命令、各案例预期结果 | 完成 | `README.md`「安装」「快速开始」「三个真实验证工程」「离线审查」 |
| 7 | 项目演示视频，真实输入/操作/可核验输出/异常处理/功能与限制 | 已完成录制，待上传 | `demo/margin-sentinel-demo.mp4`；分镜与复现见 `demo/SCRIPT.md`、`demo/README.md` |
| 8 | README.md 完整保留统一参赛话题 | 完成 | 顶部 `#嘉立创EDA AI生态热身赛` |
| 9 | 视频发布话题或简介完整保留统一参赛话题 | 待上传时确认 | `docs/SUBMISSION.md` 第 4 节提供标题/简介模板 |
| 10 | 至少验证一家模型厂商，注明模型名称及版本、测试样例、预期结果、运行命令 | 完成（DeepSeek） | 2026-12-05 用 `deepseek-chat` 对 `fixtures/datasheets/C181692.txt` 运行 `python3 scripts/verify_vendor.py --vendor deepseek --model deepseek-chat`；`ok=true`、`voltage_max_v=6.0`、耗时 1332.4 ms；记录 `docs/vendor-runs/deepseek-deepseek-chat-20261205T083042Z.json` |
| 11 | 同一作品版本、同一组样例验证多家厂商可获兼容性加分 | 部分完成（可继续加分） | DeepSeek 已实测；OpenAI / Anthropic / Google 适配器与 mock 已就绪，待 Key 后可用同一 `C181692` 样例、同一预期 6.0 V 继续验证 |
| 12 | 作品须为赛事期间新立项，不接受赛前成品 | 需用户确认 | 仓库首个提交为 2026-12-05；请提交方确认立项时间与原创性 |
| 13 | 报名信息、参赛者身份、提交表单 | 待用户完成 | 工具不代填账号、实名或表单 |

## 2. 评审关注点与仓库证据

赛事说明：评审对照立项目标、代码、测试记录及视频逐项核验；采用四维度综合评审，**具体权重、难度分段和专项加分规则将在评审前公布**。下表只列可核验材料，不预测得分。

| 评审关注点 | 仓库证据 |
| --- | --- |
| 是否真正接入嘉立创 EDA / `.eprj3` | `margin_sentinel/eda.py` 调用 `lceda-pro open/invoke`；`js/export.js` 调 `sch_ManufactureData` 导出网表/BOM；三个 `.eprj3` 案例与 EDA-Pager 真实工程报告 |
| 是否解决真实工程问题 | 耐压/功率/电流降额、rail 映射、同网/零电位差/0Ω/多电源域保守判定、缺失参数单列、JSON+Markdown、`--fail-on` |
| 工程完成度 | 7 种 LLM 模式、离线网表模式、配置校验、报告限值类型统计、脱敏、CI、wheel 打包 |
| 可复现性 | `scripts/run_all.sh`、`scripts/run_cases.sh`、`scripts/fetch_real_case.sh`、`examples/offline`；测试 151 passed |
| 模型接入与兼容性 | 四家厂商适配器 + 本地 mock HTTP 测试；DeepSeek `deepseek-chat` 真实运行 `ok=true`（`voltage_max_v=6.0`，2026-12-05，记录 `docs/vendor-runs/deepseek-deepseek-chat-20261205T083042Z.json`）；host 模式真实 IP5306 闭环；`verify_vendor.py` 一键记录 |
| 真实性与边界 | 报告明确 `unknown` 不等于通过；README 20 条限制；公开工程报告脱敏；不宣称替代签核 |

## 3. 模型厂商验证状态

| 厂商 | 适配器 | 本地 mock 测试 | 真实 API 运行 |
| --- | --- | --- | --- |
| OpenAI 兼容 | 完成 | 通过 | 待 Key |
| DeepSeek | 完成 | 通过 | **已完成**：`deepseek-chat`，2026-12-05，`deepseek-deepseek-chat-20261205T083042Z.json`（`ok=true`，1332.4 ms） |
| Anthropic | 完成 | 通过 | 待 Key |
| Google Gemini | 完成 | 通过 | 待 Key |
| 宿主 Agent（host） | 完成 | 通过 | 已完成 IP5306 手册闭环；按赛事口径不计厂商 |
| 离线 fixture | 完成 | 通过 | 不计厂商 |

真实运行命令与记录格式见 `docs/VENDOR_RUN.md`。未产生真实记录前，不得在 README、视频或提交表单中宣称“某厂商已实测通过”。

## 4. 统一话题的两种写法（需提交前确认）

- 活动页「作品提交要求 → 统一参赛话题」当前写的是：`#嘉立创EDA AI生态热身赛`。
- 灵感库文章底部另出现：`#嘉立创EDA CLI API AI硬件开发工具生态热身赛`。

本仓库按**活动页**写法在 README 顶部和视频模板中使用短话题。提交前请以活动页最新文案或主办方通知为准；如果主办方要求长话题，需要同时替换 README 和视频文案中的话题，确保完整保留、不改写。

## 5. 提交前检查清单

- [ ] `python3 -m pytest` 通过（本机 151 passed；无 EDA 147 passed + 4 skipped）
- [ ] `bash scripts/run_cases.sh` 三个案例结论与 README 一致
- [ ] 离线示例结论为 `fail total=8 violation=2 critical=1 unknown=2 pass=3`
- [ ] `margin-sentinel --version` 为 `0.4.0`
- [x] 至少一条真实厂商记录位于 `docs/vendor-runs/`，且 `ok=true`（DeepSeek `deepseek-chat`，2026-12-05）
- [ ] 视频标题或简介包含完整统一话题
- [ ] 视频在评审期间可公开查看
- [ ] 提交表单中的仓库 URL、视频 URL、项目简介与实际材料一致
- [ ] 报名信息由参赛者本人确认
