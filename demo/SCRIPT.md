# 演示视频分镜、旁白与录制说明

- 文件：`demo/margin-sentinel-demo.mp4`
- 规格：1280×720，25 fps，H.264，无音轨；`ffprobe` 实测 203.08 秒（3:23），1,823,349 字节
- 录制现场：独立 Xvfb `:21` + `xterm` + `ffmpeg x11grab`；终端命令全部真实执行，未剪辑、未替换输出
- 生成部分：11 秒标题卡、12 秒结尾卡由 `ffmpeg` 生成；字幕由实际章节时间戳生成后压制
- 发布话题：标题或简介须完整保留 `#嘉立创EDA AI生态热身赛`；模板见 [`docs/SUBMISSION.md`](../docs/SUBMISSION.md) 第 4 节
- 版本说明：本文件对应已录制视频；录制时测试数为 119，v0.5.0 当前为 321（CI `321 passed, 4 deselected`）。视频中的真实工程片段为录制时输出（95 项、43 通过、1 临界、51 待确认）；当前版本因新增多电源域守卫及 50% 下界为 42 通过 / 52 待确认（Q1 16.7% 按正常通过，U2 76.9% 仍待确认）。视频未包含新增的离线网表模式、离线料号额定值缓存、电源轨草稿推断、串联拓扑电流估算、厂商适配器与 LLM 抽取电流门禁演示；如需在视频中展示，按本文件重新录制。视频中的 119 项测试、43/51 计数及 host 片段均为历史快照；抽取电流退出判定不改变真实工程计数（IP5306 抽取电流原本为 `null`）。料号缓存上线后，B 的 1 个临界改由 `cache:C181692` 提供，B/C 仍为 42 通过 / 52 待确认，因此不重录视频。串联拓扑估算在 EDA-Pager 覆盖 0 条，电流待确认仍为 13 项。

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

- **已实现**：headless `.eprj3` 网表/BOM 导出、离线网表审查、耐压/功率/电流降额、rail 映射、多电源域守卫、唯一 LED-电阻串联与已知端电压电阻分压的电流估算（标 `estimated`/`assumptions`）、JSON + Markdown 报告、脱敏、7 种 LLM 模式、host 模式真实手册闭环、LLM 抽取来源校验与电流默认不参与判定、CI。
- **现有限制**：规则审查不替代器件手册、热设计、EMC、安规和工程签核；公开工程报告已脱敏；真实 API 记录共 6 条（厂商模式：DeepSeek `deepseek-chat` 直连，Anthropic `claude-sonnet-4.5`、Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转；OpenAI 兼容入口：`grok-4.7`、`gpt-5.6-terra`、`glm-5` 经 `eazydata.org/v1`，`vendor=openai`，不代表对应厂商原生协议），其中 5 条经中转；完整限制见 `README.md`「已知限制」节。
- **复现方法**：`git clone` 后 `python3 -m pip install -e '.[dev]'`，运行 `python3 -m pytest`、`bash scripts/run_cases.sh` 和离线示例；视频重录用 `bash demo/record.sh`。命令与预期见本文件末尾和 `README.md`。

## 时间轴

| 时间 | 段落 | 画面内容 | 中文字幕（旁白文字稿） |
| --- | --- | --- | --- |
| 0:00–0:11 | 标题卡 | 产品名与一句话定位 | 裕量哨兵 MarginSentinel / 原理图电气安全裕量审查 Agent |
| 0:11–0:23 | 开场 | 终端逐行说明录制环境 | 本视频在独立 Xvfb :21 中真实录制；命令实际执行，终端输出未经剪辑 |
| 0:23–0:36 | 环境自检 | `margin-sentinel doctor --display :21` 返回 `connected: true`、`versionMatch: true` | 第一步：确认 JLCEDA Pro CLI 连接；doctor 返回 connected=true，版本匹配 |
| 0:36–1:26 | 三个案例 | 实际运行 `scripts/run_cases.sh`，再展示关键项 | 三个可复现案例；normal 全部通过，marginal 80% 临界；violation：R1 功率 2304%，C1 耐压 96%；所有数字直接取自 JSON |
| 1:26–1:55 | 真实工程 | 真实执行 `scan --redact`，展示 95 项、43 通过、1 临界、51 待确认 | 真实公开工程 EDA-Pager；64 个元件、50 个网络，不展示上游源文件；IP5306 5 V / 6 V = 83.3% 判临界；另有 51 项待确认，未被静默判为通过 |
| 1:55–2:41 | 宿主模式 | 从 IP5306 手册 PDF 提取文本，展示宿主返回的 6 V 与证据，再执行 CLI 应用 | 宿主模式：模型在 Agent 侧，CLI 不调外部 API；宿主返回 6 V 和原文证据；CLI 校验并应用；power/current 无依据则保持 null |
| 2:41–3:09 | 输出与仓库 | 列出三份案例报告与真实报告，显示 `git remote` 和仓库地址 | 输出 JSON + Markdown 报告；公开仓库可复现；119 项测试通过，真实工程结论可复核 |
| 3:11–3:23 | 结尾卡 | 结论语与 GitHub 地址 | 用真实数据，做可复核的裕量审查；GitHub: github.com/xiexu-fengshuang/margin-sentinel |

## 实际执行的命令

完整驱动见 `demo/run_demo.sh`，关键命令如下（视频中为可读的多行显示，Shell 实际按单行执行）：

```bash
margin-sentinel doctor --display :21

bash scripts/run_cases.sh 2>&1 \
  | grep --line-buffered -E '"(verdict|total|violation|critical|unknown|pass)"'
python3 demo/summarize_cases.py

python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports \
  --report-name eda-pager-host \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --llm-requests-out docs/host-run/ip5306-requests.json \
  --redact \
  --display :21
python3 demo/show_real.py

pdftotext -layout docs/host-run/IP5306_datasheet.pdf - \
  | sed -n '/6 极限参数/,+9p'
cat docs/host-run/ip5306-responses.json

mkdir -p /tmp/margin-demo-host && python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out /tmp/margin-demo-host \
  --report-name host \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --display :21
python3 demo/show_host.py /tmp/margin-demo-host/host.json

ls -lh reports/normal.md reports/marginal.md reports/violation.md \
  real-cases/eda-pager/reports/eda-pager-host.md
git remote get-url origin
```

## 录制与复现

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev]'
bash demo/record.sh
```

脚本先启动/复用 Xvfb `:21`，录制 `demo/out/terminal.mp4`，再生成标题卡、结尾卡、字幕并压制为最终 MP4。
依赖、环境变量和产物检查见 `demo/README.md`。

## 真实性说明

- 终端画面来自 `ffmpeg -f x11grab` 对 `:21` 的实时抓屏，`demo/out/terminal.mp4` 是未加标题卡/字幕的原片。
- 命令输出直接来自当次运行；案例报告在 `reports/`，真实工程报告在 `real-cases/eda-pager/reports/`，可逐项核对。
- 视频不展示、不附带 EDA-Pager 的上游原理图/PCB/工程文件；真实报告使用 `--redact`。
- 标题卡和结尾卡是唯一生成的画面；没有虚拟配音、没有后期篡改命令或输出。
- 演示只说明流程与可复核性，不构成对任何设计的工程签核。
