# 提交清单（SUBMISSION）

> 截至 2026-12-31。仓库：<https://github.com/xiexu-fengshuang/margin-sentinel>（public）。

赛事：[AI驱动硬件开发工具生态热身赛](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)，AI Agent 赛道。[活动说明](https://activity.jlc-bbs.com/activity-detail/26120400562)列出的截止日期为 **2027-02-12**；评审公示：2027-03-01 至 03-08。统一参赛话题：`#嘉立创EDA AI生态热身赛`（README 与视频简介均原样保留）。

**建议提交[两分钟参赛版](../demo/margin-sentinel-contest.mp4)**，配套[封面](../demo/contest-cover.png)、[字幕](../demo/contest.srt)和[逐段复核说明](../demo/README.md)。23 句中文字幕已嵌入画面，无需额外叠加。已完整解码并逐帧核对 3,000 帧。参赛版含操作音效，无旁白和配乐，静音也能完整观看。

评委下载源码后，解压并打开根目录 `index.html`。第 26 秒可从「动手复验」进入图纸核对 C1，第 62 秒可进入原文行核对，第 73 秒可核对 H610 的临界电压，第 97 秒可检查 RA6E2 的选档。首页也能离线拖动电压试算。

[v0.9.0 无声视频](../demo/margin-sentinel-v0.9.mp4)共 110 秒，2026-12-15 用 FFmpeg 完整解码。下载仓库 ZIP 并解压，打开根目录 `index.html` 可按章节播放。工程导出、宿主回放和故意构造的错误输入分别标注。

[54 秒 Agent 短片](../demo/margin-sentinel-agent.mp4)补充展示本机模型的实际回答和 MCP 复验。2026-12-20 已完整解码 1,350 帧。三部片均可在 `index.html` 展开字幕逐句回看。

## 1. 已具备

| 项目 | 状态 | 证据 |
| --- | --- | --- |
| 公开 GitHub 仓库 | 完成 | GitHub 返回 `visibility=public`，[查看源码](../margin_sentinel/) · [完整提交记录](https://github.com/xiexu-fengshuang/margin-sentinel/commits/main/) |
| README（安装、使用、规则、限制） | 完成 | `README.md`，含实测环境、CLI 用法、离线模式、厂商验证、赛事映射、21 条限制 |
| 统一参赛话题 | 已写入仓库，发布页待核 | [README](../README.md) 顶部、[视频简介](../demo/contest-description.txt)第一行 |
| 验收表 | 完成 | `docs/ACCEPTANCE.md`，A0–A104 |
| 三个可复现案例 | 完成 | `cases/normal`、`cases/marginal`、`cases/violation`；`bash scripts/run_cases.sh` |
| 离线评审 | 完成 | [四条独立案例命令、预期值、异常恢复](JUDGE_CASES.md)，另可用 `python scripts/quickcheck.py` 一次复验 |
| 离线 BOM 案例 | 完成 | `examples/offline/`，无 EDA 环境可运行，预期 `fail 8/2/1/2/3` |
| 真实公开工程验证 | 完成 | [四板对照](BOARD_BENCHMARK.md)。71 页，2,225 个位号，8 次实机抽查，3,210 条检查，3,158 条初始待确认。公开汇总不含上游图纸 |
| 宿主 LLM 模式真实手册运行 | 完成 | `docs/HOST_RUN.md`；IP5306 5 V / 6 V = 83.3% → 临界 |
| 模型与工具调用复验 | 完成 | [本机 Qwen 与 MCP 联调](AGENT_SESSION.md)，含一次未按同分约定排序的真实回答、一次预期拒绝的错配补录和三个单独的输入实验 |
| 换模型与弃答复核 | 完成 | [对照页](../demo/agents.html)与[八次会话记录](agent-runs/README.md)，25 次本机推理、67 次工具调用。另以 86 次推理单独核查十份手册输入 |
| 四套权重本地对照 | 完成 | [304 次请求](local-runs/README.md)，含 3 次输出截断。打开 [手册复核台](../demo/model-lab.html)可按行检查模型误选和程序拦截。与厂商 API 验证分开统计 |
| LLM 抽取证据门禁 | 完成 | `source_section` / `limit_class` 契约；抽取电流默认只作元数据、不参与判定；电流缺章节或来自非绝对最大额定值章节时拒绝，耐压和功率核对原文数值、单位和可识别章节；`tests/test_llm.py` |
| 离线料号额定值缓存 | 完成 | `data/part_ratings/<料号>.json`，带来源与抓取时间；优先级 属性 > `part_ratings` > 缓存 > LLM；`limit_source=cache:<料号>`；非法/过期跳过并告警；`tests/test_part_cache.py` |
| 电源轨电压草稿推断 | 完成 | `scripts/infer_rails.py` 从 `.enet` 网络名/输出属性/电源符号生成带证据和置信度的草稿；冲突不取值、引脚不明确不猜；只读，需人工确认后写入配置；`tests/test_infer_rails.py` |
| 串联拓扑电流估算 | 完成 | `margin_sentinel/topology.py`：唯一 LED + 限流电阻串联、两端电压已知的电阻分压才估算；来源记 `topology:led_series` / `topology:divider`，带 `estimated` 与 `assumptions`；配置 `current_estimates` 优先；多路径/开路/电压缺失不猜；`tests/test_topology.py` |
| 接地电容分组试算 | 完成 | [四板 642 颗电容](BANKS.md)，引脚互证后可试算 183 颗。10 颗在 +5% 假设下转入临界 |
| 固定负载选阻值 | 完成 | [八次仿真与独立穷举](CLOSED_LOOP.md)，40 个实际 ngspice 工作点，240 个独立解析工作点。[离线回放](../demo/lab-notes.html) |
| 公开工程的分压支路 | 完成 | [工作台与仿真台](DIVIDERS.md)，四板提取、14 次 Codex 自主探测、48 档穷举与 260 个 ngspice 直流工况。独立于参赛片，未做实物测量 |
| 候选改动与自主工具调用 | 完成 | [六次试算](OPTIONS.md)，两组工况下消除违规分别只需调整两个和一个位号。模型自主选取试算组合，程序核对四个目标的最少改动数。该项为视频之外的补充实验 |
| OpenAI Codex 与 GPT | CLI 实测通过，Responses 仅模拟 | [实测与命令](VENDOR_RUN.md#codex-cli)。请求 `gpt-6.2-sol` 核对 IP5306 手册，`python scripts/verify_codex.py` 无需账户即可回放。该记录独立于下列 6 条 HTTP 实测 |
| 四家厂商适配器 + mock 测试 | 完成 | `tests/test_vendors.py`；`openai` / `deepseek` / `anthropic` / `google` |
| 真实厂商运行记录 | 完成 | 6 条 `ok=true`（2026-12-05）：厂商模式 DeepSeek `deepseek-chat` 直连；Anthropic `claude-sonnet-4.5`、Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；另有 3 条经 `eazydata.org/v1` OpenAI 兼容入口的记录（`vendor=openai`，模型 `grok-4.7`、`gpt-5.6-terra`、`glm-5`）；见 `docs/vendor-runs/` 与自动生成的 `docs/vendor-runs/SUMMARY.md` |
| 厂商注册表与批量验证 | 完成（适配器）/ 待补跑（真实运行） | `margin_sentinel/llm.py` 注册表（19 个适配器、4 种协议）、`margin-sentinel vendors`、`scripts/verify_matrix.py`、`scripts/vendor_matrix.json`、`docs/vendor-runs/annotations.json`；15 家模型厂商中仅 DeepSeek / Anthropic / Google 有真实运行记录，其余需密钥后补跑 |
| 本机审查台 | 完成 | [启动与操作](WORKBENCH.md)，Windows 双击 `workbench.cmd`。支持导入网表、从工程副本反查图纸、按网名和输出属性核对电压、按缺项筛选和导出待确认清单、下载可复算的审查记录。四板浏览器复验共对比 6,420 行 |
| 双网络补录与对照 | 完成 | [七电容实验](TRIAGE.md#只能核对两条电压时)核对 8 次独立复算。四板共 1,497 项恰缺两条电压，穷举 386,389 种组合核对最大覆盖数 |
| 输入工作范围与极限 | 完成 | [六工况对照](OPERATING.md)。合成示例中 4.45 V 耐压通过，充电工作下限仍差 200 mV。工作条件由人工按手册配置 |
| 原理图联动 | 完成 | [v0.9.0 报告](../demo/marginal.study.html) 支持风险与图纸双向查询。[定位说明](STUDY.md#原理图定位)包含 CLI、已有 EDA 会话和保密限制 |
| MCP 服务器 | 完成 | `margin_sentinel/mcp_server.py`（零依赖 stdio，7 个工具）、`margin-sentinel-mcp`、`docs/MCP.md`、`tests/test_mcp_server.py`、`tests/test_triage.py` |
| 厂商验证脚本与记录格式 | 完成 | `scripts/verify_vendor.py`、`docs/VENDOR_RUN.md`、`docs/vendor-runs/README.md` |
| 单元 + 端到端 + 离线测试 | 完成 | Windows 1,093 项通过，含 6 项真实 EDA 端到端。独立运行非 e2e 为 1087 passed, 6 deselected |
| GitHub Actions | 按提交复跑 | [工作流记录](https://github.com/xiexu-fengshuang/margin-sentinel/actions/workflows/ci.yml)覆盖 Windows、Ubuntu 及 Python 3.10 / 3.12。结果以提交 SHA 对应的四个任务为准 |
| 版本统一 | 完成 | `pyproject.toml`、`margin_sentinel/__init__.py`、`margin-sentinel --version` 均为 `0.9.0` |
| 演示视频 | 完成 | [参赛版](../demo/margin-sentinel-contest.mp4)，120 秒、23 段字幕，AAC 立体声音效。保留[原工程演示](../demo/margin-sentinel-v0.9.mp4)，110 秒、19 段字幕。另有 [54 秒实测](../demo/margin-sentinel-agent.mp4)和 [11 段字幕](../demo/agent.srt)。均为 1080p、25 fps |
| 分镜 / 字幕 / 复现说明 | 完成 | [按章节核对](../demo/README.md) · [参赛片字幕](../demo/contest.srt) · [逐帧核验](../demo/contest-evidence.json) · [工程演示六组运行记录](../demo/walkthrough-evidence.json) |
| 报告脱敏 | 完成 | 三份真实报告使用 `--redact`；不包含上游 64 器件 / 50 网络明细 |
| 明确“不替代签核” | 完成 | README 首段与限制 14；报告 Markdown 也有提示 |

## 2. 发布前核对与补充材料

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 真实厂商 API 运行 | 已完成（6 条） | 2026-12-05 对 IP5306 手册摘录均 `ok=true`、`voltage_max_v=6.0`。厂商模式 3 条：DeepSeek `deepseek-chat` 直连（1332.4 ms）；Anthropic `claude-sonnet-4.5`（6618.0 ms）与 Google Gemini `gemini-3.1-pro`（18901.1 ms）经 `eazydata.org` 中转。OpenAI 兼容入口 3 条：`grok-4.7`（xAI）、`gpt-5.6-terra`（OpenAI）、`glm-5`（智谱）经 `eazydata.org/v1`，`vendor=openai`，耗时 22886.2 / 17574.2 / 17946.5 ms。记录见 `docs/vendor-runs/` |
| 其余厂商的真实 API 记录 | 待办（可选扩展验证） | 19 个适配器中还有 15 家没有真实运行记录；提供对应密钥后运行 `python3 scripts/verify_matrix.py`（先 `--dry-run` 看缺哪些密钥），补跑后提交新记录并刷新 `docs/vendor-runs/SUMMARY.md`、README 与 `docs/EVENT_COMPLIANCE.md`。中转调用别家模型时用 `--model-vendor` 标注模型厂商 |
| 视频发布及可见性 | 未发布 | 使用两分钟参赛版，按下方第 4 节核对公开播放页及简介中的 `#嘉立创EDA AI生态热身赛` |
| 报名 / 参赛者信息 | 待办 | 需要用户提供并确认，工具不代填 |
| 实际提交表单 | 待办 | 使用公开仓库地址和作品介绍，视频 URL 需在发布完成后填写 |
| LICENSE | 完成 | MIT，`LICENSE`，Copyright (c) 2026 xiexu-fengshuang |
| 未知中点的约束冲突 | 完成 | [拖动滑块对照四组合成工况](../demo/bridge.html)，[核对推导](BOUNDS.md)。离线复验 176 个正向取值，试算不补写网络 |
| 引脚间电压复核 | 完成 | [合成工况和 EDA-Pager 独立对照](PIN_LIMITS.md)，单独报告新增的 7 项，不改变四板基线 |
| 压差与公差复核 | 完成 | [压差清单](TRIAGE.md)与[边界复验](STUDY.md)可通过 CLI 或 MCP 调用。未覆盖的检查和输入假设单独说明 |
| 多家模型厂商实测 | 完成（6 条，含 5 条中转） | 厂商模式：DeepSeek 直连；Anthropic / Google Gemini 经 `eazydata.org` 中转。OpenAI 兼容入口：`grok-4.7`、`gpt-5.6-terra`、`glm-5` 经 `eazydata.org/v1`（`vendor=openai`，只验证兼容适配器与中转入口，不代表 xAI/智谱原生协议） |

## 3. 提交时的表述边界

建议在简介/视频说明中使用以下口径，避免过度承诺：

- “面向 JLCEDA Pro `.eprj3` 的原理图电气裕量审查工具，输出 JSON + Markdown 报告。”
- “真实工程 EDA-Pager：95 个审查项，42 项通过，1 项临界，52 项待确认；临界项为 IP5306 输入 5 V / 6 V = 83.3%。”
- “同网、零电位差、0Ω、多电源域单限值等无法可靠判定的情况标为 `unknown`，不当作通过。”
- “规则审查，不替代器件手册、热设计、EMC、安规和工程签核。”
- “公开报告已脱敏，不分发上游工程文件。”

不要使用：

- “自动完成硬件设计签核”“保证设计安全”“零漏报”；
- “已支持所有 EDA / 所有器件”；
- “四家厂商均已实测通过”“全部为厂商直连”“xAI / 智谱等厂商原生协议已实测通过”（6 条记录中 5 条经 `eazydata.org` 中转，3 条 OpenAI 兼容记录的 `vendor` 为 `openai`）；
- “19 家厂商均已实测通过”——目前只有 6 条真实运行记录，其余适配器仅通过本地 mock HTTP 测试；

## 4. 演示视频发布文案

使用[两分钟版标题](../demo/README.md#参赛版发布文案)与[可直接复制的完整简介](../demo/contest-description.txt)。简介第一行须保留 `#嘉立创EDA AI生态热身赛`。只在标题里写话题无法保证简介符合要求。

1. 上传 [120 秒 MP4](../demo/margin-sentinel-contest.mp4)，选用[配套封面](../demo/contest-cover.png)。画面内已有字幕。
2. 等平台完成转码。在未登录窗口打开正式播放页，展开简介逐字核对话题。确认能从头播放，跳到 00:57 核对误答拦截，再到 01:53 检查功能、适用限制和命令是否清晰。
3. 将正式播放页链接填入作品表单，核对公开仓库、赛道和参赛者信息。保留回执，评审期间保持可见。GitHub 上的 MP4 是源文件，不能证明平台已发布。

## 5. LICENSE

已采用 **MIT**，全文见 [`LICENSE`](../LICENSE)，版权行为 `Copyright (c) 2026 xiexu-fengshuang`。
`pyproject.toml` 使用 SPDX 标识 `license = "MIT"` 并声明 `license-files = ["LICENSE"]`。

注意：本仓库不包含 EDA-Pager 的上游工程文件；若未来引入第三方代码/数据，需单独核对其许可证，不能仅凭本仓库的 LICENSE 覆盖。

## 6. 提交前复跑

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev]'
python3 scripts/quickcheck.py
python3 -m pytest -m "not e2e"    # 期望 1087 passed, 6 deselected
bash scripts/run_cases.sh         # normal / marginal / violation
python3 -m margin_sentinel.cli scan \
  --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv \
  --out reports --report-name offline-demo   # 期望 fail, total=8
margin-sentinel --version         # 0.9.0
python3 -m margin_sentinel.mcp_server --list-tools   # 7 个工具
python3 scripts/verify_matrix.py --summarize-only    # 刷新 docs/vendor-runs/SUMMARY.md
ffprobe -v error -show_entries format=duration,size:stream=codec_name,sample_rate,channels \
  -of default=noprint_wrappers=1 demo/margin-sentinel-contest.mp4
```

公开工程另按[四板复验](BOARD_BENCHMARK.md)准备上游输入。仅复验视频示例时运行 `python scripts/quickcheck.py` 即可。
