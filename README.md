# 裕量哨兵（MarginSentinel）

`#嘉立创EDA AI生态热身赛`

**同样是 49 V，10 kΩ 电阻为什么会从临界变成越限？** 标称阻值时功率占用 96.0%，阻值下偏 5% 时升至 **101.1%**。

裕量哨兵读取嘉立创 EDA 专业版工程或网表，按设定的直流工况核算耐压、功率和电流裕量。它能把违规定位到图纸，核对模型引用的手册原文，并逐项试算哪些改动能消除违规。输入不足的检查保留待确认，投板前仍需工程师复核。

**[两分钟演示视频](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-contest.mp4)**　·　[目标验收表](docs/ACCEPTANCE.md)　·　[四个独立测试案例](docs/JUDGE_CASES.md)　·　[连续开发记录](https://github.com/xiexu-fengshuang/margin-sentinel/commits/main/)　·　[Codex 与 ngspice 实测](docs/CLOSED_LOOP.md)

**[下载项目 ZIP](https://github.com/xiexu-fengshuang/margin-sentinel/archive/refs/heads/main.zip)**，解压后按目的选择入口。

| 想验证什么 | 操作 | 预期结果 |
| --- | --- | --- |
| 无需安装，跟着视频操作 | 双击 `index.html`，点「动手复验」 | 可暂停查图，返回原处继续播放。内嵌中文字幕，有音效、无旁白 |
| [找出临界电容](docs/BANKS.md) | 打开 `demo/lab-notes.html`，看 H610 的 +5V_DUAL | 假设上浮 5%，十颗中五颗转入临界，均未超过额定值 |
| [看 Codex 如何权衡电压和功耗](docs/CLOSED_LOOP.md) | 在同一页对照 RA6E2 的 39% 和 47% | 相邻档不达标，选 39% 会让标称输入功率增至 2.33 倍 |
| [看公开工程分压支路](docs/DIVIDERS.md) | 打开 `demo/divider-lab.html`，点 220 kΩ 探测记录 | 解析计算与 ngspice 一致，最差角低于演示门槛 34.65 µV |
| 看 Agent 怎么选方案 | 打开 `demo/options.html`，切换「消除违规」和「全部通过」 | 52 V 下最少分别改 2 个和 3 个位号 |
| 一次复跑演示与实测 | 在根目录执行 `python scripts/quickcheck.py` | 核对六组案例、手册原文、MCP 调用、16 种改动组合和 260 个分压工况，最后显示 `OK` |

复跑只需 Python 3.10+，无需 EDA、模型账户或第三方 Python 包。[运行详细步骤](#用一条命令复现-v090) · [审查自己的图纸](#直接审查你的图纸) · [厂商 API 与 Codex](#厂商-api-模式与验证)

[![离线演示台，左边按章节播放，右边可拖动功率曲线查看越限点。点击下载两分钟参赛片。](demo/console-preview.png)](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-contest.mp4)

**试一下 0.1 V 的差别。** 在首页的 R1 功率曲线上拖到 48.7 V，按一次右方向键。电压升到 48.8 V，功率就会跨过 250 mW 额定线。曲线按 9.5 kΩ 计算，电压取自合成示例。

**跟着视频查图。** 播到第 26 秒，点「动手复验」。选中 C1 的上限工况，在同一刻度下对照原方案的 104% 和候选的 65%，再展开整页点选 R1。点「继续播放」回到暂停处。

**复核公开工程。** [下载四板审查记录](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/lab-notes.html)，浏览器离线打开。01:07 起看电容耐压。四板 642 颗符合条件的接地电容中，通过网名与供电引脚互证，可按假设试算的数量从 110 增至 **183**。电压幅值上浮 5% 时有 10 颗从通过转入临界。尚缺依据的 459 颗保留待确认。[统计口径与位号](docs/BANKS.md)

**复核模型的决定。** 01:23 起看固定 100 kΩ 下拉后的四条分压支路。Codex 根据 ngspice 的反馈选择下一档，两条保留原值，另外两条同时减小上下臂阻值。8 次调用、40 个直流工作点均可展开查看。程序另行穷举 48 个方案，核对四个选择。95% 是演示目标，外接引脚假设高阻，反馈环路未建模，结果不能直接用于改板。[原始记录与独立复算](docs/CLOSED_LOOP.md)

[视频字幕和逐段操作证据](demo/README.md)　·　[四板实测](docs/BOARD_BENCHMARK.md)　·　[Agent / MCP 接入](docs/MCP.md)

## USB_VBUS 真有 5 V 吗？

RA6E2 的原理图里，USB_VBUS 在 R2（15 kΩ）和 R5（30 kΩ）之间，还连着芯片和接口。假设输入 5 V、外接引脚高阻，空载中点约 **3.333 V**。再加 100 kΩ 下拉，就只剩 **3.030 V**。

[![单击下载离线分压仿真台。220 kΩ 下拉时，最差角比演示门槛低 34.65 µV。](demo/divider-preview.png)](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/divider-lab.html)

- **看模型怎样查证。** 给 Codex 四个公开工程的局部电路任务，每板有 12 档负载。它自主发起 [14 次 MCP 探测](docs/divider-agent.json)，找出最差公差角仍达到标称空载 95% 的最低候选档。程序穷举 48 个候选，并反算连续阻值下限，四个答案一致。
- **核对仿真。** 切换板名、公差和下拉阻值，展开电流与功耗。ngspice 47 独立计算了 260 个直流工况。离线运行 `python scripts/divider_lab.py` 可逐项核对记录。95% 是演示设定，局部等效电路未模拟芯片闭环或实物。
- **试自己的网表。** 在本机工作台展开「分压支路试算」。有外部引脚须先确认高阻假设。结果不写回正式报告。[操作、原始数据与重新仿真](docs/DIVIDERS.md)

## 三颗器件必须全换吗？

给 Codex 两份合成工况计划、三项候选和一个只读复算工具，让它自己选择要试的组合。实测中模型调用工具 **6 次**。程序另行穷举 **16 种组合**，核对每个回答是否试过、能否达标、有没有改动更少的方案。

| 点链接下载单文件对照页 | 消除违规，允许临界 | 全部通过 |
| --- | --- | --- |
| [上限 52 V](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/options.html) | C1 和 R1。D1 仍临界，耐压占用 86.7% | C1、D1、R1 |
| [上限 49 V，R1 公差 ±5%](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/options-corners.html) | 只改 R1。C1 和 D1 仍临界 | C1、D1、R1 |

试着撤回 C1，看看哪项违规重新出现。可下载选中的工况计划独立复算。所有目标都要求每个工况有明确结论。这里比较的是给定假设中改动最少的位号组合，未验证实际替代料号、价格或温升。

`python scripts/codex_trial.py` 可离线重放，预期显示 `OK offline replay`。[真实工具记录](docs/codex-trial.json) · [交互截图、算法与重跑方法](docs/OPTIONS.md)

## 直接审查你的图纸

**Windows 双击根目录的 [workbench.cmd](workbench.cmd)**。需要 Python 3.10+，无需安装其他 Python 包。也可在解压目录运行以下命令。

```shell
python -m margin_sentinel.cli workbench
```

- **从内置练习开始。** 点「用样例试一次」，依次点 48 V、49 V、52 V。R1 从临界变成违规，最后两只串联电容对中点的要求发生冲突。
- **已有网表。** 拖入嘉立创 EDA 的 `.enet`，按需选择 BOM 和配置。确认网络电压、写下依据，点复算后下载可独立重跑的 ZIP。处理过程留在本机。
- **已有工程。** 装有支持 CLI 的嘉立创 EDA 专业版 4.x 时，把 `.eprj3` 工程目录拖到启动脚本上。工具从副本导出图纸，展开检查即可[查看器件位置](demo/workbench-c1.png)。

![本机审查台操作演示。合成电路中，假设电压从 48 V 升至 49 V，R1 功率占用从 97.0% 升至 101.1%。52 V 时两只串联电容的中点电压约束冲突。](demo/workbench.gif)

点工作台的「待确认」可按原因或料号筛选，查看先补哪两条网络电压能让更多检查得到判定。下载包中的 `pending.json` 保留本次待查清单。能补齐输入的项数不等于通过数。

[使用说明与复跑步骤](docs/WORKBENCH.md)　·　[四板工作台实测](docs/workbench-benchmark.json)。浏览器初审、补录后共 6,420 行与重新扫描一致。单独试算分域电压建议时，可判定项数由 20 增至 110。电压均为假设，工作台不会自动采用建议。

## 从模型回答追到工程证据

**[OpenAI Codex 实测与离线复验](#厂商-api-模式与验证)**　从 IP5306 手册第 10 行核验 6 V，比较补入前后的实际判定。

**模型选了 VLOGIC，为什么先查 BUS？** [看 54 秒 Agent 无声短片](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-agent.mp4)，或[下载单文件实测页](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/agent.html)，点两条网络比较。两者都能让 4 项从待确认转为可判定。先补 VLOGIC 时 4 项通过，先补 BUS 时发现 **2 项违规**。本机 Qwen2.5 1.5B 实际回答三次，Python 宿主按预设次序调用 MCP 工具九次。模型未遵守同分约定的原回答也保留在[记录与复验步骤](docs/AGENT_SESSION.md)中。这是合成电路的假设工况。

**换个模型，还能完成同一次审查吗？** [下载四模型对照页](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/agents.html)，选择 LFM，切换两轮。第一轮有 3/4 完成。第二轮只在明确弃答后交换选项复核，4/4 完成。八次直接报数全部被拒绝。可逐条查阅 [25 次本机推理和 67 次 MCP 工具调用](docs/agent-runs/README.md)，以及十份手册样例里少问 98 次、少找到 1 项的取舍。

| 合成网表中的 R1 | 两端压差 | 电阻值 | 功率限值 | 功率占用 | 判定 |
| --- | ---: | ---: | ---: | ---: | --- |
| 标称阻值 | 49 V | 10 kΩ | 250 mW | 96.0% | 临界 |
| 阻值下偏 5% | 49 V | 9.5 kΩ | 250 mW | **101.1%** | 违规 |
| 假设提高额定功率 | 49 V | 9.5 kΩ | 500 mW | 50.5% | 通过 |

在边界 3，P = 49² / 9,500 ≈ 253 mW。反算这条功率规则的越限点，√(0.25 × 9,500) ≈ **48.734 V**。点击下图下载 HTML，打开后点选 R1 的不同组合并切换“候选复验”。[打开压差试算](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/thresholds.html)，把 BUS 从 49 V 改成 48 V，再点“只试压差”里的“违规线”对照。[公式与适用范围](docs/TRIAGE.md)

[![在电压与阻值的四组边界中，49 V 与 9.5 kΩ 的组合暴露了功率越限](demo/corners-preview.png)](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/corners.study.html)

**第二条电压选哪条？** [下载七电容示例](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/paired.html)，从原排序 A、B 切到 HI、LO。两条输入能覆盖的检查从 3 项增至 4 项。切换 11 V、8 V 和同电位三组假设，查看为什么同样的覆盖数会得到违规、临界或待确认。[命令与算法](docs/TRIAGE.md#只能核对两条电压时)

**没测中点，两只 10 V 电容能分担 24 V 吗？**　[下载串联电容实验](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/bridge.html)，拖动中点后再切换工况。在 24 V 下，按默认策略避免违规需要中点同时高于 14 V、低于 10 V，条件冲突。即使两项各自还待确认，也能证明至少一项会违规。降到 18 V 后，必要区间变为 8 V < MID < 10 V。四个公开工程中，2,308 项检查涉及 1,234 条未知网络，其中 900 条可推导出上下界，未发现同类冲突。[推导、退出码与局限](docs/BOUNDS.md)

**整器件检查通过，栅源电压也合格吗？**　[下载引脚实验](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/pins.study.html)后点 Q1 的“源极下移”。栅极 8 V、源极 −5 V，压差 13 V，超过 ±12 V 的栅源限值。点右侧的“整器件”对比同一工况的 26.7% 和 108.3%。这是合成的静态工况。另在 EDA-Pager 实机导出中核对 7 条引脚约束，原有 95 项结果一致。[手册出处与复验步骤](docs/PIN_LIMITS.md)

**同样报出 6 V，模型究竟选了哪一行？**　[下载手册复核台](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/model-lab.html)后点“同值不同脚”。Qwen 的 6 V 来自 TLV70033 使能脚一行，被原文核验拦截。切换“换序核验”可看到另一次实验选中第 3 行 VIN。四套本地模型前两轮共发起 304 次推理请求，包含 3 次截断。另有一次按需复问实验，86 次请求比全量换序少 98 次，新增采用 3 项、漏掉 4 项。打开「按需复问」可逐条看这 7 个变化。程序拦截了两次都被模型误认的 36 个干扰项。独立输入只有 10 份，规则本身也能找到其中全部 6 个有效值。[逐条回答、局限与复跑方法](docs/local-runs/README.md)

**只查一条网络。** `python -m margin_sentinel.cli triage --report demo/bridge.study.html --condition 降压 --net MID` 会给出上下界及对应的 C1、C2，`focus.view` 可直达本地证据页。MCP 支持同名 `net` 参数。大工程可用 `include_findings=false` 省略整板明细，再按网名查证。[精确查询](docs/BOUNDS.md)

## 用一条命令复现 v0.9.0

安装 Python 3.10 或更新版本，解压项目 ZIP，在含 `index.html` 的根目录打开终端。无需安装第三方包、EDA 或配置模型密钥。若系统用 `python3` 或 `py -3` 启动 Python，请相应替换命令中的 `python`。

```shell
python scripts/quickcheck.py
```

这条命令会用保存的工程导出和模型回复离线复跑下列案例。需要单独运行时，见[逐条命令、报告位置和异常恢复](docs/JUDGE_CASES.md)。

| 测试案例 | 预期结果 |
| --- | --- |
| 反查图纸中的 C1 | Board1 / P1，坐标 (650, 610)，原方案 104%，候选 65% |
| 检查电阻公差 | 49 V 时，R1 功率占用从 96.0% 升至 101.1%，假设改用 500 mW 后为 50.5% |
| 补录三路电压 | 9 项待确认变为 2 项违规、1 项临界、6 项通过 |
| 复核引脚间压差 | Q1 耐压通过，栅源压差 13 V，VGS 占用 108.3%，违规 |

预期显示 `1/6` 到 `6/6`、`+ Codex replay`、`+` 引脚实验、`+` 工作范围对照、`+` 中点电压推导、`+` 七电容组合、`+` MCP 会话、`+` 四模型对照、`+` 本地模型记录回放和 `OK`。脚本验证保存的图纸坐标、错误手册回答、正确手册回答、公差边界、离线补录和压差反算。模拟越限触发退出码 1 也是校验的一部分。打开 `demo/out/check/corners.study.html` 可逐项查看结果。

| 工程师要回答的问题 | 可复核的结果 |
| --- | --- |
| [4.45 V 没碰到 6 V 极限，怎么还违规？](docs/OPERATING.md) | [下载工作范围对照图](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/operating.study.html)。IP5306 充电输入耐压占用 74.2%，但比推荐工作下限低 200 mV。六个假设工况可逐行核对。 |
| [手册中出现过这个数字，就能用吗？](docs/DATASHEETS.md) | 故意把 IP5306 的 5.5 V 推荐上限标错，工具拒绝采用。宿主给出的 6 V 极限值可回溯至手册摘录第 10 行。 |
| [电压不全时先查什么？](docs/RECHECK.md) | 从影响范围大的网络开始，补齐三条示例电压。9 项待确认变成 2 项违规、1 项临界、6 项通过。 |
| [能处理多大的图纸？](docs/BOARD_BENCHMARK.md) | 4 个公开工程、71 页、2,225 个器件。实机抽查 8 次定位并回读选中对象。3,210 条检查里有 3,158 条初始待确认。图纸定位和电气判定分开统计。 |
| [缺少电压时，手册还能帮什么忙？](docs/WORKING_LIMITS.md) | 同一批网表补入 27 个已核对料号后，能反算压差阈值的检查从 1,708 条增至 2,371 条。新增的 663 条仍需核实电压。 |

## 从越限项定位到原理图

**[下载原理图联动报告 · v0.9](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/marginal.study.html)**　保存到本地后直接打开，无需安装 EDA。点击 C1 的“上限”格，查看原图中被圈出的电容。切换到“候选复验”，对比 52 V 下的 104% 与 65%。点击“查看整页”，再点 R1 的圆圈，查看同一工况下的电阻检查。此报告来自仓库的 `.eprj3` 样例。

[![52 V 工况下 C1 越限，原理图同步圈出电容，点击下载离线报告](demo/schematic-preview.png)](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/marginal.study.html)

用 Agent 查图时，可调用 `margin_sentinel_locate`。在仓库根目录运行 `python -m margin_sentinel.cli locate --report demo/marginal.study.json --ref C1` 可离线得到图页和坐标。[如何在 EDA 里选中并缩放](docs/STUDY.md#原理图定位)

**[下载合成网表交互报告](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/bus.study.html)** · [复现实验](docs/STUDY.md) · [历史视频 v0.7 · 无声字幕版](demo/margin-sentinel-demo.mp4) · [真实工程 EDA-Pager](docs/REAL_CASE.md) · [目标验收表](docs/ACCEPTANCE.md) · [MCP 接入](docs/MCP.md)

| 合成示例 · 原方案 | 30 V | 基准 36 V | 40 V | 52 V | 候选复验 · 52 V |
| --- | ---: | ---: | ---: | ---: | ---: |
| C1 耐压 | 60% | 72% | 80% 临界 | **104% 违规** | 65% |
| R1 功率 | 36% | 51.8% | 64% | **108.2% 违规** | 54.1% |
| D1 反向耐压 | 50% | 60% | 66.7% | **86.7% 临界** | 65% |

**单独复验上表的合成示例**　运行下方命令，打开 `demo/out/bus.study.html`，点选 C1 的“上限”格，再切换到“候选复验”。

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --study examples/study/plan.json --llm host --llm-responses docs/host-run/ip5306-bound.json --out demo/out
```

基准 9 项通过。原方案跨工况为 **2 项违规、1 项临界、6 项通过**，候选 9 项通过。去掉两个 `--llm` 相关参数，U1 缺少手册限值，候选变为数据不全。示例回放已存的宿主抽取结果，本次运行不访问模型服务。

> 仅校核列出的工况。候选只改动指定的额定值假设，不写回设计。缺少证据的项目单列待确认，实际选型和设计签核仍需工程师复核。

赛事信息：[AI驱动硬件开发工具生态热身赛](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)（[活动页面](https://activity.jlc-bbs.com/activity-detail/26120400562)列出的截止日期为 2027-02-12，评审公示 2027-03-01 至 03-08）。本仓库的提交材料映射见 [`docs/SUBMISSION.md`](docs/SUBMISSION.md)，逐项对照见 [`docs/EVENT_COMPLIANCE.md`](docs/EVENT_COMPLIANCE.md)。

## 安装后扫描单份网表

```bash
python3 -m pip install -e '.[dev]'
margin-sentinel scan --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv --out reports --report-name offline-demo
# → fail：违规 2 · 临界 1 · 通过 3 · 待确认 2（共 8 项）
```

| 项目 | 现状 |
| --- | --- |
| 接入方式 | CLI、Agent Skill（[`SKILL.md`](SKILL.md)）、MCP stdio 服务器（[`docs/MCP.md`](docs/MCP.md)） |
| 审查内容 | 耐压 / 功率 / 电流降额；无法判定的项单列「待人工确认」，不当作通过 |
| 模型接入 | [Codex CLI 实测](docs/VENDOR_RUN.md#codex-cli) · 19 个注册适配器 · 5 种 HTTP 协议（含 Responses） · [6 条历史 API 记录](docs/vendor-runs/SUMMARY.md) |
| 验证 | 本地 1,093 项测试通过（含 6 项 EDA 端到端）、3 个自建 `.eprj3` 案例、4 个公开工程的独立复验 |
| 边界 | 规则审查，不替代器件手册、热设计、EMC、安规与工程签核 |

## 已实测环境

| 项目 | 实测值 |
| --- | --- |
| 操作系统 | Ubuntu 22.04.5 LTS，x86_64 |
| 桌面 / 显示 | Xvfb `:1`（1920x1080x24），已安装 XFCE4；headless CLI 只需要可用的 X display |
| EDA | JLCEDA Pro `4.1.126.e878aa07`（Electron 36.3.1），Linux x64 |
| 安装位置 | `/opt/apps/lceda-pro`，命令 `/usr/local/bin/lceda-pro` |
| 运行用户 | 非 root 用户 `user`（uid 1000）；root 直接运行会被拒绝 |
| Python | 3.12.16，pytest 9.2.0 |
| Windows 实测 | Windows 11 x64、Python 3.12.10、JLCEDA Pro 4.1.128.eafc08c8，已通过真实工程导出和审查 |

### Windows 实时审查

使用[官方客户端](https://lceda.cn/page/download)中支持 CLI 的专业版。已验证 4.1.128，旧版 3.2.175 在本机只会启动桌面窗口。在仓库根目录运行以下 PowerShell 命令，把第一行替换成你实际的 **4.x** 可执行文件路径。

```powershell
$env:MARGIN_EDA_BINARY = 'D:\EDA\lceda-pro.exe'
$env:MARGIN_EDA_WORK_ROOT = "$HOME\Documents\LCEDA-Pro\projects"
python -m margin_sentinel.cli doctor --probe
python scripts/quickcheck.py --live
python -m margin_sentinel.cli scan --project cases/marginal/MarginMarginal1205033104.eprj3 --schematic --study demo/conditions.json --out demo/out --report-name marginal
```

工程目录请填写客户端允许访问的实际已有目录。多板工程用 `--board "板名"` 选择。`--schematic` 报告含原始图纸，勿用于需要脱敏的交付。

普通 `doctor` 查询当前状态，编辑器尚未启动时可能显示 `connected: false`。`--probe` 会建立临时无界面会话，要求连接成功且版本匹配，然后关闭会话。上述扫描会生成 `demo/out/marginal.study.html`，原工况为临界，52 V 工况违规，80 V 候选复验通过。

[查看演示视频与运行证据](demo/README.md) · [下载视频同款工程报告](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/marginal.study.html)

## 安装

### 1. lceda-pro

本环境使用的 Linux 包可以直接下载（无需登录）：

```bash
curl -L -o /tmp/lceda-pro-linux-x64-4.1.126.zip \
  https://image.lceda.cn/files/lceda-pro-linux-x64-4.1.126.zip

sudo mkdir -p /opt/apps/lceda-pro
sudo unzip -q /tmp/lceda-pro-linux-x64-4.1.126.zip -d /opt/apps/lceda-pro
sudo ln -sf /opt/apps/lceda-pro/lceda-pro /usr/local/bin/lceda-pro
```

没有使用包内 `install.sh`：它会提示重启桌面环境，在无人值守环境中不合适。手动解压 + 软链接即可。

Linux 的 headless 运行需要 X display 和非 root 用户。

```bash
# Xvfb（若尚无显示服务）
Xvfb :1 -screen 0 1920x1080x24 -ac +extension GLX +render -noreset -nolisten tcp &

# 以普通用户验证
sudo -u user -H env DISPLAY=:1 HOME=/home/user lceda-pro doctor
```

以 root 调用本工具时，`EdaClient` 会自动通过 `runuser -u user` 启动 `lceda-pro`；也可以直接用普通用户运行。

### 2. Python 包

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev]'
```

运行期只依赖 Python 标准库。PDF 手册抽取需要系统命令 `pdftotext`（`poppler-utils`）；扫描版 PDF 不做 OCR。

Windows（PowerShell）下安装方式相同，只是用 `py` 启动器代替 `python3`：

```powershell
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
py -3.12 -m pip install -e ".[dev]"
```

## 快速开始

```bash
# 环境自检
margin-sentinel doctor --probe

# 审查单个工程（默认加载 configs/default.json）
margin-sentinel scan \
  --project cases/normal/MarginNormal1205033104.eprj3 \
  --out reports \
  --report-name normal \
  --print-markdown

# 没有 EDA 环境：直接审查导出的网表 + BOM
margin-sentinel scan \
  --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv \
  --out reports \
  --report-name offline-demo \
  --print-markdown

# 重新生成三个参考报告
bash scripts/run_cases.sh

# 一键运行全部测试（自动确保 Xvfb 存在）
bash scripts/run_all.sh
```

Windows（PowerShell）上不需要 EDA，可以直接运行离线审查和全部非 e2e 测试：

```powershell
# 审查离线示例，并与 examples/offline/case.json 的预期结果比对（不一致时退出码 1）
py -3.12 scripts/run_offline.py --out reports-offline

# 运行测试（没有 lceda-pro 时 e2e 自动 skip，其余全部执行）
py -3.12 scripts/run_tests.py
```

`scripts/run_tests.py` 与 `bash scripts/run_all.sh` 等价，在 Linux 上同样会先确保 Xvfb 存在；`scripts/run_cases.sh` 需要打开真实工程，仍只在装有 `lceda-pro` 的 Linux 上可用。

`scan` 在以 root 运行时会先把工程复制到 `/home/user/margin-work/<name>-<随机后缀>` 再打开，以普通用户或 Windows 运行时则复制到系统临时目录下的 `margin-*/<name>-<随机后缀>`；两种方式都避免编辑器锁文件污染仓库，默认结束后删除临时目录，`--keep-work` 可保留。

常用参数：

| 参数 | 说明 |
| --- | --- |
| `--project` | 要审查的 `.eprj3` 工程目录；与 `--netlist` 二选一 |
| `--netlist` / `--bom` | 离线模式：已导出的 JLCEDA JSON 网表（`.enet`）和可选 BOM；不需要 lceda-pro |
| `--config` | 规则配置；省略时使用 `configs/default.json` |
| `--llm` | `none`（默认）/ `fixture` / `host` / [`codex` 和 `openai-responses`](#厂商-api-模式与验证)，或 `margin-sentinel vendors` 列出的任一厂商（19 个适配器） |
| `--llm-model` | 覆盖厂商默认模型；提交厂商验证记录时必须传精确名称/版本 |
| `--llm-base-url` | 覆盖厂商 API 根地址（OpenAI 兼容网关、自建代理） |
| `--llm-api-key-env` | 覆盖读取 API Key 的环境变量名 |
| `--rewrite-suggestions` | 允许适配器改写非通过项的整改建议 |
| `--llm-requests-out` | host 模式：写出待宿主模型处理的请求 JSON |
| `--llm-responses` | host 模式：读取宿主模型返回的响应 JSON |
| `--rail NET=VOLT` | 显式映射网络电压，可重复；支持 `$1N17=3.9` 这类自动网络名 |
| `--redact` | 省略完整器件表、网络引脚、未映射网络清单和配置中的 rail 映射，只保留结论/统计/findings（用于禁止转载的工程） |
| `--no-topology` | 关闭串联拓扑电流估算（等价于配置 `topology.enabled: false`），配置 `current_estimates` 仍然生效 |
| `--fail-on violation\|critical\|unknown\|incomplete` | CI 退出码策略，默认 `never`；`unknown` 与 `incomplete` 等价，均表示存在待确认项 |
| `--eda-user` / `--display` | 启动编辑器的 OS 用户与 X display，默认 `user` / `:1` |
| `--eda-binary` | 编辑器命令行可执行文件；默认按 `$MARGIN_EDA_BINARY` → `lceda-pro` → `easyeda-pro` 顺序解析 |

## Agent 接入（Skill / MCP）

本作品按 AI Agent 赛道提交，提供两种宿主接入方式，结论完全一致：

| 方式 | 入口 | 说明 |
| --- | --- | --- |
| Agent Skill | [`SKILL.md`](SKILL.md) | 宿主读取 `SKILL.md` 后自行拼 `margin-sentinel` 命令；含 host 模式提示词与错误处理表 |
| MCP 服务器 | [`docs/MCP.md`](docs/MCP.md) | 零依赖 stdio 服务器，暴露 `margin_sentinel_scan_netlist` / `margin_sentinel_scan_project` / `margin_sentinel_triage` / `margin_sentinel_recheck` / `margin_sentinel_locate` / `margin_sentinel_doctor` / `margin_sentinel_list_vendors` 七个工具 |

```bash
# MCP：打印工具定义 / 作为 stdio 服务器运行
python -m margin_sentinel.mcp_server --list-tools
python -m margin_sentinel.mcp_server        # 或安装后使用 margin-sentinel-mcp

# 列出已实现适配器的厂商、协议、默认模型与密钥环境变量
margin-sentinel vendors
```

MCP 服务器只用标准库，工具执行失败以 `isError` 结果返回（模型可读原因后重试），只有结构性错误才是 JSON-RPC 错误；`unknown`（待人工确认）在两种接入方式下都不会被当作通过。

## 离线审查（无需 lceda-pro）

`scan --netlist` 直接读取 lceda-pro 导出的 JLCEDA JSON 网表，可选合并 UTF-16LE BOM；规则、rail 映射、报告和 `--fail-on` 退出码与实时扫描完全一致，报告中的 EDA 版本标记为 `offline (no lceda-pro)`。这条路径用于 CI、演示和无法安装桌面版的评审环境，不替代真实工程验证。

```bash
margin-sentinel scan \
  --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv \
  --out reports --report-name offline-demo
```

`examples/offline/` 是手工构造的合成网表（器件均为 `TEST-*`，不是真实器件数据），预期结果：

```text
verdict=fail total=8 violation=2 critical=1 unknown=2 pass=3
D1 耐压 48/40 = 120.0% violation
R1 功率 2.304 W/0.1 W = 2304.0% violation
C1 耐压 40/50 = 80.0% critical
R3 耐压/功率 unknown（$1N5 未映射）
```

用真实工程导出网表后离线复跑：

```bash
# 1. 在有 lceda-pro 的机器上扫描并保留导出目录
margin-sentinel scan --project /path/to/MyBoard.eprj3 \
  --out reports --report-name myboard \
  --keep-work --work-root /tmp/margin-export

# 2. 取 /tmp/margin-export/<工程名>-<后缀>/exports/ 下的 *_netlist.enet 与 *_bom.csv
# 3. 在任意机器离线复核
margin-sentinel scan --netlist MyBoard_netlist.enet --bom MyBoard_bom.csv \
  --out reports --report-name myboard-offline
```

工程变更后必须重新导出；离线模式不会重新打开工程。细节见 [`examples/offline/README.md`](examples/offline/README.md)。

## 报告对比（CI 只报新增/恶化）

`scripts/diff_reports.py` 比较同一工程的两份 JSON 报告，只输出相对基线的变化。finding 优先按 `id` 匹配；缺少 `id` 时按 `(rule, designator, parameter)` 兜底，重复 `id` 或无法唯一兜底会直接报错而不是猜测。`generated_at`、绝对路径等运行元数据不参与比较；`config`/`project` 不一致会打印警告，但仍继续对比。

严重度排序使用 `margin_sentinel/rules.py` 的实际枚举：`unknown(0) < pass(1) < critical(2) < violation(3)`。变化分类：

- `new` / `resolved`：基线中不存在 / 当前已消失；
- `worsened` / `improved`：严重度排名升高 / 降低；
- `unknown_added`：任何非 `unknown` 变为 `unknown`（不确定性增加，不计为 `improved`，也不触发 `--fail-on-new`）；
- `unknown_resolved`：`unknown` 变为 `pass`；
- `unchanged`：严重度相同（终端只显示数量）。

```bash
# 生成当前报告（示例：离线网表）
margin-sentinel scan --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv --out reports --report-name current

# 人类可读摘要
python3 scripts/diff_reports.py reports/baseline.json reports/current.json

# CI：存在 new/worsened 时退出码 1；unknown_added 只醒目列出，不触发
python3 scripts/diff_reports.py reports/baseline.json reports/current.json \
  --fail-on-new --json-out reports/diff.json
```

退出码：`0` 无新增/恶化（或未启用 `--fail-on-new`）；`1` 启用了 `--fail-on-new` 且存在 `new`/`worsened`；`2` 输入/格式错误。CI 中的基线可以来自 main 分支 artifact，也可以是仓库内上一版参考报告：

```yaml
- name: Scan current
  run: margin-sentinel scan --netlist examples/offline/demo.enet --bom examples/offline/demo_bom.csv --out reports --report-name current
- name: Compare with baseline
  run: python3 scripts/diff_reports.py reports/baseline.json reports/current.json --fail-on-new --json-out reports/diff.json
```

## 处理流水线

1. `lceda-pro open --path <工程> --headless true` 打开工程会话。
2. `lceda-pro invoke --code-file margin_sentinel/js/export.js` 在编辑器 API 中执行导出：
   - 等待工程树就绪；
   - 对每个板/原理图页执行 `openDocument`、`waitForDocumentReady`、`waitForAllDocsConsistent`；
   - 调用 `sch_ManufactureData` 导出 `JLCEDA` JSON 网表（`.enet`）和 CSV BOM；
   - 未激活的页面拿不到有效网表/BOM，因此必须先激活文档。
3. 解析 `.enet` 的 `components[].props` 与 `pinInfoMap`，解析 BOM（UTF-16LE、Tab 分隔），按位号合并。
4. 归一化器件属性，按器件类型使用不同别名表：
   - 电容/电阻/电感：电容 `Voltage Rating` 等；电阻优先 `Operating Voltage (Max)` / `Max Working Voltage` 等连续工作电压，`Voltage-Supply(Max)` 次之，`Overload Voltage (Max)` 仅作提示；
   - MOSFET/二极管：`Drain Source Voltage (Vdss)`、`Reverse Voltage`、`Voltage - DC Reverse (Vr) (Max)`；
   - LED：仅使用反向耐压（`Reverse Voltage`/`Voltage - DC Reverse (Vr) (Max)`）；正向 `Vf` 是工作压降，不作为耐压额定值；
   - IC/模组：`Absolute Maximum Voltage`、`Supply Voltage (Max)`、`Voltage - Supply`；
   - 连接器/开关/保险丝/蜂鸣器：`Voltage Rating`、`Contact Current`、`Current Rating-Power` 等；
   - 支持 `4.65～5.5V`、`-0.3 ~ 6 V` 等区间写法，并区分绝对最大值与推荐工作上限；
   - 供应商料号：`Supplier Part` / `LCSC Part` / `LCSC` / `LCSC Part #`；厂商：`Manufacturer` / `Mfr` / `Brand`。BOM 优先，空值回退到网表属性。
5. 解析网络电压：`rails` 显式映射（含 `--rail`）→ GND 别名 → 网络名模式（`VCC_5V`、`3V3`、`VIN_40V` 等）。
6. 执行规则并生成报告。`待人工确认` 项会带上结构化原因（缺少额定值 / 网络未映射 / 引脚不足 / 电流无法推算），报告单列「无法判定原因」。

## 规则

默认阈值：`critical_at = 0.8`，`violation_at = 1.0`。

| 规则 | 计算 | 适用范围 | 无法判定时 |
| --- | --- | --- | --- |
| 耐压 | 两个已连接端子的两端负载（电阻/电容/电感/二极管/LED/蜂鸣器/保险丝/未识别 other）：引脚间最大电压差；连接器/开关等触点类、IC/模块/MOSFET（即使只连两脚）及已连接 3 脚及以上：最高引脚对地电压（按已连接引脚数，封装空置焊盘不计；连接器/开关按触点对地最高电位）；再除以最大额定电压 | 有耐压属性的器件 | 缺少耐压属性、存在未映射/未连接网络、已知引脚少于 2 个、同网/电位差为 0、多电源域超过单一限值或处于通过边界与 50% 下界之间 |
| 功率 | `P = U² / R` 与额定功率之比 | 可解析且 R > 0 的电阻 | 缺少功率/阻值、R ≤ 0、施加电压未知 |
| 电流 | `I = U / R`、配置 `current_estimates`，或唯一串联拓扑估算（LED + 单只限流电阻 / 两端电压已知的电阻）；与额定电流之比 | **仅当器件属性、`part_ratings` 或本地料号缓存提供额定电流时**才检查；LLM 抽取的 `current_rating_a` 不写入该字段 | 有额定电流但电压/阻值未知且无电流估计、R ≤ 0、拓扑不唯一或电压缺失 |

限值分两类：`absolute`（绝对最大值，按 80% 临界 / 100% 违规降额）和 `operating`（推荐工作上限，只在 >100% 时判违规，不套用 80% 降额）。连接器、开关、IC 的 `Voltage - Supply` 等按 `operating` 处理。

**可选的引脚间电压检查。** 配置 `pin_limits` 后，按位号、厂家、型号、供应商料号、封装及引脚号和名称核对手册。支持双向幅值、正向压差、相对另一引脚的上限和[工作范围上下限](docs/OPERATING.md)。整器件结果独立保留。见[配置与适用范围](docs/PIN_LIMITS.md)。

**稳态电阻耐压只使用适用的连续工作限值。** 只有过载电压时标记为待确认，功率检查独立执行。部分经核对的缓存记录还会按标称阻值与额定功率约束工作电压，见[电阻限值复核](docs/WORKING_LIMITS.md)。电源网络名中位于数字前的首个负号会保留，跨接 `+12V` 和 `-12V` 的两端器件按 24 V 计算。

**按电容种类设置更严格的耐压阈值（可选）。** 默认配置下所有电容都用 80% 这一条线。需要区分电容种类时，在配置里加入 `capacitor_derating`：

```json
"capacitor_derating": {
  "aluminum_electrolytic": {"critical_at": 0.7},
  "tantalum": {"critical_at": 0.5},
  "ceramic_class2": {"critical_at": 0.6}
}
```

| 种类键 | 识别依据 | 含义 |
| --- | --- | --- |
| `aluminum_electrolytic` | 类型/描述含「铝电解」「Aluminum/Aluminium」 | 铝电解电容 |
| `tantalum` | 类型/描述含「钽」「Tantalum」 | 钽电容 |
| `ceramic_class2` | 温度系数/介质/描述中出现独立介质代码：X5R、X6S、X7R、X7S、X7T、Y5V、Z5U 等 | 二类陶瓷电容（Class II MLCC） |

规则：

- 种类来自器件库的类型、描述、温度系数/介质字段，按固定顺序匹配；没有介质代码的「多层陶瓷电容」不会被归入二类陶瓷，保持通用阈值。C0G/NP0 等一类陶瓷也保持通用阈值。
- 某个种类只有**出现在配置中**才生效；未配置的种类不影响任何结论。
- 种类阈值只会让判定更严格：实际使用的临界阈值是 `min(severity.critical_at, 该种类 critical_at)`，配置一个比 80% 更宽松的值不会放宽判定。
- 只作用于 `absolute` 类限值；`operating` 类限值仍只在 >100% 时判违规。
- 生效时，finding 的 `basis` 写明「阈值 60%（二类陶瓷电容）」，`inputs` 中给出 `derating_profile` 与实际使用的 `voltage_critical_at`，整改建议按该阈值计算所需耐压。
- `critical_at` 必须大于 0 且不超过 `severity.violation_at`，否则配置加载时报错。

`configs/strict-derating.json` 是可直接使用的示例（在默认 rail 映射上加入上面三档阈值）：

```bash
margin-sentinel scan --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv \
  --config configs/strict-derating.json \
  --out reports --report-name offline-strict
```

示例中的 70% / 50% / 60% 只是常见的起始参考，不是标准值；请按你所依据的降额规范替换。仓库自带的示例电容是未标注介质的多层陶瓷电容，因此该配置不会改变 `examples/offline` 的参考结果。

多电源域器件只有一个额定值时，守卫只覆盖「通过边界 ~ 通过边界的 50%」这一段：绝对最大值默认是 40%–80%，工作上限是 50%–100%。低于下界的明确低应力按正常通过，避免把 5 V / 30 V 这类 IC 长期留在待确认。两个已连接端子的两端负载按引脚间压差计算；连接器/开关属于触点类，按触点对地最高电位；IC/模块/MOSFET 即使只连两脚也按对地最高电压；蜂鸣器、保险丝等两端负载仍按压差。封装引脚数不参与判断，空置焊盘不计。未识别的两端器件不会因为 `kind=other` 被按对地电压判得更激进。

串联拓扑电流估算（只读、保守）：

- **LED + 限流电阻**：仅当 `pinInfoMap` 保留 `A`/`K` 引脚名、LED 恰好与一只电阻共享中间网络、该中间网络只连接这两个引脚、且支路两端网络电压已知时，按 `I = (V_supply − V_return − Vf) / R` 估算。`Vf` 优先取 `Forward Voltage`/`Vf`/`正向电压` 等器件属性，区间取较低值以估算最大电流；缺失或无法解析时按 2 V 典型值假设。
- **电阻分压/串联回路**：仅当电阻两端网络电压都已知时，按 `I = |V1 − V2| / R` 估算该电阻自身电流；不推断分压中点的负载电流。
- 估算写入 `current_estimate_a`，来源为 `topology:led_series` / `topology:divider`，并带 `estimated: true` 与 `assumptions[]`。finding 的 `measured` 显示「（估算）」、`basis` 显示来源，JSON 顶层同时给出 `estimated` / `assumptions`。
- 配置 `current_estimates` 优先，拓扑只填补缺失值；没有额定电流的器件不生成 finding。
- 多路径、LED 并联旁路、开路、电压缺失、候选电阻不唯一、0Ω 电阻都不估算，电流 finding 保持 `current_stress_unavailable`。
- 电阻两端估算假设两端都是硬源。若其中一端由有源器件（GPIO、驱动器输出、被拉低的信号网）驱动，实际电流取决于该器件状态，可能明显高于估算值；上拉、下拉电阻属于这一类，需按最坏情况复核。
- 可用配置 `topology` 关闭：`{"enabled": false}` 关闭全部估算，`{"led_series": false}` 或 `{"divider": false}` 只关闭一类；命令行 `--no-topology` 等价于 `enabled: false`。关闭后的配置会写进报告的 `config` 段。

严重度：

- `violation`：比值 ≥ 1.0，标为「违规」；
- `critical`：0.8 ≤ 比值 < 1.0，标为「临界」；
- `pass`：比值 < 0.8；
- `unknown`：缺少字段或无法确定施加电压，标为「待确认」。

结论 `verdict` 分四值：`fail`（有违规）、`warn`（有临界）、`incomplete`（无违规/临界但有未知）、`pass`（全部可判定且通过）。`incomplete` 不等于风险，也不等于通过，必须人工补齐数据。

网络电压是**声明的上限**，不是实测值：`rails`/`--rail` 的显式映射优先，其次 GND 别名和网络名模式。不同引脚映射到同一电压、同一网络的两个引脚、0Ω 电阻都不会被当成 0 应力通过。

`configs/default.json` 示例：

```json
{
  "severity": {"violation_at": 1.0, "critical_at": 0.8},
  "rails": {"GND": 0.0, "VCC_5V": 5.0, "VIN_40V": 40.0, "VIN_48V": 48.0},
  "part_ratings": {},
  "capacitor_derating": {},
  "part_ratings_cache": {"dir": "data/part_ratings", "max_age_days": 365}
}
```

`part_ratings` 只补齐器件属性中缺失的额定值，不覆盖已有属性；来源会写入 `voltage_limit_source` / `power_limit_source` / `current_limit_source`，便于追溯。不要填入没有出处的数值。额定值优先级为：器件属性 > `part_ratings` > 本地料号缓存 > LLM/host 抽取，详见下一节。

## 离线料号额定值缓存

工具运行时**不联网抓取**。已经人工核对过的耐压/功率/电流额定值放在本地 `data/part_ratings/<供应商料号>.json`，`scan` 的在线工程与 `--netlist` 离线模式都会读取；CI 只使用仓库内这些本地 JSON，不依赖网络或厂商 API。

默认配置：

```json
{
  "part_ratings_cache": {
    "dir": "data/part_ratings",
    "max_age_days": 365
  }
}
```

`dir` 相对仓库根目录解析（也可写绝对路径）；`max_age_days` 为正整数，设为 `null` 可关闭过期检查；整个 `part_ratings_cache` 设为 `null` 可关闭缓存读取。

每个料号一个 JSON，字段固定：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `supplier_part` | string | 立创商城料号，必须与文件名（不含 `.json`）一致 |
| `voltage_max_v` | number \| null | 绝对最大耐压，单位 V |
| `power_w` | number \| null | 额定功率，单位 W |
| `current_rating_a` | number \| null | 额定电流，单位 A |
| `source_url` | string | 手册或公开器件页的直链，不能为空 |
| `fetched_at` | string | 取自来源的日期/时间，ISO 8601（如 `2026-12-05`） |
| `notes` | string \| null | 口径说明（哪个章节、哪个值不作为额定值等） |

示例 `data/part_ratings/C181692.json`：

```json
{
  "supplier_part": "C181692",
  "voltage_max_v": 6,
  "power_w": null,
  "current_rating_a": null,
  "source_url": "https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf",
  "fetched_at": "2026-12-05",
  "notes": "IP5306 第 6 节极限参数 VIN = -0.3 ~ 6 V，取绝对最大值；第 7 节 2.4 A 是推荐工作典型值，不作为额定电流。"
}
```

读取与校验规则：

- 文件名必须与 `supplier_part` 完全一致；三个额定值至少有一个非 `null`，且必须是大于 0 的有限数值；
- `source_url` 为空、`fetched_at` 不是 ISO 8601、超过 `max_age_days` 或 JSON 非法时，该条被**跳过**，原因写入报告 `warnings`，不会静默提供数值；
- 缓存命中时，某一字段只有在器件属性和 `part_ratings` 都没有提供时才生效，`limit_source` 记为 `cache:<料号>`（如 `cache:C181692`）；配置来源记为 `config:part_ratings[<料号>]`；
- 缓存中的电流额定值会参与电流判定；LLM/host 抽取的电流仍按前述门禁处理，不写入 `current_limit_a`。

导入/审计流程：

1. 从公开手册或立创商城器件页人工核对数值，填写真实 `source_url`、`fetched_at` 和口径 `notes`；不要根据型号猜值。
2. 以 `<supplier_part>.json` 保存到 `data/part_ratings/`，运行 `python3 -m pytest tests/test_part_cache.py` 校验格式。
3. 扫描后查看报告 `diagnostics.limit_source_counts` 的「料号缓存」计数，以及每条 finding 的 `limit_source` 是否精确到 `cache:<料号>`。
4. 超过有效期的条目应先重新核对来源再更新 `fetched_at`；无法核实就删除条目，让工具回到「待确认」。

BOM 料号列支持 `Supplier Part` / `LCSC Part` / `LCSC` / `LCSC Part #`，厂商列支持 `Manufacturer` / `Mfr` / `Brand`；BOM 优先，空值回退到网表属性中的同名列。当前仓库只收录夹具与真实工程已核对的两个料号：`C14663`（50 V，来自合成夹具，仅用于测试/演示）和 `C181692`（IP5306 6 V，来自公开手册摘录）。

## 电源轨电压草稿推断（只读）

`scripts/infer_rails.py` 从已导出的 `.enet` 网表生成候选电源轨电压，供工程师人工确认。它与[工作台](docs/WORKBENCH.md)共用只读推断模块。`scan` 和 `rules` 不会调用该模块。脚本可加 `--domain-hints`，额外识别 `+3V3_DUAL` 和 `+VCC1P05_PROC` 等分域电压标记。工作台默认把这些候选列出来，等待确认。

用法：

```bash
python3 scripts/infer_rails.py \
  --netlist examples/offline/demo.enet \
  --out /tmp/rails-draft.json \
  --config-snippet /tmp/rails-snippet.json
```

`--config` 可指定提供 `rail_name_patterns` 的规则配置（默认 `configs/default.json`）。省略 `--out` 时草稿打印到 stdout；`--config-snippet` 另写一份可直接粘贴的 `{"rails": {...}}` 草稿，内容**未经确认**，脚本会在 stderr 明确提示。

输出结构：

```json
{
  "schema_version": "1.0",
  "generated_at": "2026-12-07T09:48:00+00:00",
  "source_netlist": "examples/offline/demo.enet",
  "rails": {
    "3.3V": {
      "voltage_v": 3.3,
      "confidence": 0.95,
      "evidence": [
        {"source": "net_name", "confidence": 0.9, "detail": "..."},
        {
          "source": "component_output_voltage",
          "confidence": 0.95,
          "designator": "U2",
          "property": "Output Voltage",
          "pin": "5 (VOUT)",
          "detail": "U2 的 Output Voltage=3.3V；输出引脚 5 (VOUT) 连接到网络 3.3V"
        }
      ]
    }
  },
  "conflicts": [],
  "warnings": []
}
```

推断来源与置信度：

| 来源 | 条件 | 置信度 |
| --- | --- | --- |
| `domain_name` | 启用分域候选时，完整电压标记与允许的电源域组合。控制信号和含混缩写跳过 | 0.65 |
| `net_name` | 网络名匹配配置中的 `rail_name_patterns`，如 `3V3`、`VCC_12V`、`+5V` | 0.90 |
| `component_output_voltage` | 器件有 `Output Voltage` / `输出电压` / `Vout` 等属性，且能通过 `VOUT` / `OUT` / `OUTPUT` 引脚定位到唯一网络 | 0.95 |
| `power_symbol` | 导出物中保留电源符号（`#` 位号或 `Type` / `DeviceName` 标注电源符号）且带可解析电压属性 | 0.80 |

这些分值只表示证据来源的优先顺序，没有经过统计校准。输出属性需要给出单一电位，支持带符号电压，范围和布尔值会被拒绝。同一网络得到相同电压的多条证据会合并，`confidence` 取最高值；不同来源给出不同电压时，该网络只出现在 `conflicts` 中并从 `rails` 省略，不擅自选值。输出按网络名、冲突网络和 warnings 排序，便于 diff。

人工确认流程：

1. 用 lceda-pro 导出 `.enet`，或使用已有的离线网表；脚本不重新打开工程、不联网。
2. 运行 `infer_rails.py`，逐条检查 `evidence`：网络名是否符合原理图、属性是否确为输出轨、`pin` 是否真是输出引脚。
3. 对 `conflicts` 和 `warnings` 人工定性；多输出、引脚未连接、属性值无法解析的项不会被猜测。
4. 只把确认过的网络写进 `configs/<project>.json` 的 `rails`，再执行 `scan`。`--config-snippet` 只是草稿，不能直接当作已验证配置。
5. 扫描后对比候选前后的 `unknown` / `critical` 计数和 `limit_source`，确认推断没有制造假通过或误报。

已知边界：

- 只使用 `.enet` 实际存在的字段：网络名、`pinInfoMap` 的引脚名/网络、器件属性。真实 EDA-Pager 导出中引脚名可用（如 `VOUT`、`VIN`），且 U2 有 `Output Voltage=3.3V`；该导出没有电源符号元件，因此 `power_symbol` 分支只对后续导出中确实保留的符号生效。
- 网络名模式是命名约定，不是电气测量；`VBAT`、`USB5V`、`$1N*` 等不会仅凭名字推断。名称模式可能把非电源信号误判为电源轨，必须人工复核。
- `Output Voltage` 是器件标称输出，不等于绝对最大额定值；脚本不读取手册、BOM 或料号缓存，也不校验负载、电流、压降或热设计。
- 一个属性对应多个输出引脚网络时只给 warning，不自动拆分；`VOUT_SENSE`、差分 `OUTP/OUTN` 等非电源引脚不会匹配。
- 推断结果不改变 `scan` 默认行为。显式配置优先，未配置时仍按地网别名与原有网名模式识别，剩余未知电压保留待确认。工作台初审关闭后者，网名推测须先确认。

## 输出

每次审查生成一对文件：

- `reports/<name>.json`：机器可读结果；
- `reports/<name>.md`：中文 Markdown 报告。

JSON 关键字段：

```json
{
  "summary": {"total": 5, "by_severity": {"violation": 1, "critical": 1, "pass": 1, "unknown": 2}, "verdict": "fail"},
  "findings": [{
    "id": "power:<component_id>",
    "rule": "power",
    "designator": "R1",
    "part": "0603WAF1001T5E",
    "parameter": "额定功率",
    "measured": "2.3 W",
    "measured_source": "P = U²/R = 48 V² / 1000 Ω",
    "limit": "100 mW",
    "limit_source": "property Power(Watts)=100mW",
    "ratio": 23.04,
    "severity": "violation",
    "estimated": false,
    "assumptions": [],
    "basis": "估算功耗 2.3 W / 额定 100 mW = 2304.0%，阈值 80%",
    "suggestion": "达到违规阈值，建议选择额定功率严格大于 2.88 W 的器件……",
    "suggestion_source": "rule-template"
  }]
}
```

电流 finding 若由拓扑估算提供，`measured` 带「（估算）」，`basis` 带 `来源 topology:*`，`inputs` 给出 `current_estimate_source`、`estimated`、`assumptions` 与拓扑证据；报告脱敏时会移除拓扑网络名。

Markdown 报告固定包含：结论、**判定依据**（限值来源统计、限值类型、非通过项输入明细）、违规/临界项、待人工确认、通过项、**无法判定原因**（按原因分组，含 `$1Nx` 自动网络映射指引）、说明与限制。待确认项会逐条列出原因，不会混入通过项。

## 三个真实验证工程

工程均由 `scripts/build_cases.py` 通过编辑器 API 在 headless 环境中创建（器件、网络标号、导线都是真实 EDA 对象），再复制到 `cases/`：

| 案例 | 电路 | 预期 | 实测结论 |
| --- | --- | --- | --- |
| `normal` | 5V 轨，1k/10k 电阻，100nF 电容 | 全部通过 | `pass`；C1 耐压 10%，R1 功率 25%，R2 功率 2.5% |
| `marginal` | 40V 轨，50V 电容 | 80% 临界 | `warn`；C1 耐压 40/50 = 80.0%，`critical` |
| `violation` | 48V 轨，50V 电容，1k/100mW 电阻，一个悬空检测脚 | 违规 + 待确认 | `fail`；R1 功率 2304% `violation`，C1 耐压 96% `critical`，R3 两项 `unknown` |

实测摘要：

```text
normal     pass  total=5 violation=0 critical=0 unknown=0 pass=5
marginal   warn  total=5 violation=0 critical=1 unknown=0 pass=4
violation  fail  total=5 violation=1 critical=1 unknown=2 pass=1
```

`violation` 中的 R3 第二个引脚经导线形成一个自动命名网络 `$1N5`。由于没有配置该网络电压，耐压与功率两项都进入「待人工确认」，依据中明确写出 `pin 2 net $1N5 未配置 rail 电压`。

单独复跑某个案例（以 `marginal` 为例；`normal` / `violation` 替换目录与报告名即可）：

```bash
margin-sentinel scan \
  --project cases/marginal/MarginMarginal1205033104.eprj3 \
  --out reports --report-name marginal
```

一次生成三份报告用 `bash scripts/run_cases.sh`；预期结果见上表。`normal` 为 `pass`（5 项通过），`marginal` 为 `warn`（4 通过 + 1 临界），`violation` 为 `fail`（1 违规 + 1 临界 + 1 通过 + 2 待确认）。

当前三个工程中的库器件没有额定电流属性，因此端到端报告没有电流检查项；电流规则由 `tests/test_rules.py` 用显式额定电流的合成器件验证。

## 真实公开工程验证（EDA-Pager）

已对 [RA6E2、X86-PC、H610 和 EDA-Pager 四个公开工程](docs/BOARD_BENCHMARK.md)完成实机复验。下方保留 EDA-Pager 早期运行记录。当前版本的连续工作电压处理见[电阻限值复核](docs/WORKING_LIMITS.md)。

- 来源：[EDA-Pager寻呼机](https://oshwhub.com/course-examples/eda-pager)（OSHWHub，GPL 3.0，`allow_reprint=false`）。原始附件匿名下载，无需登录。
- 原始工程是 `.epro2`，通过官方编辑器 API `importProjectByProjectFile` 转为 `.eprj3`；转换脚本为 `scripts/import_project.js`，一键复现为 `scripts/fetch_real_case.sh`。
- 因平台禁止转载，仓库不提交上游原理图/PCB 源文件，只保留报告、配置和来源说明；下载与转换产物已被 `.gitignore` 排除。
- 工程规模：64 个元件、50 个网络、244 个已连接引脚、1 个原理图页；审查耗时约 10–11 s（含 headless 打开和导出）。

| 运行 | 配置 | 总项 | 违规 | 临界 | 通过 | 待确认 | verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 默认配置，无 rail 映射 | 95 | 0 | 0 | 11 | 84 | `incomplete` |
| B | `configs/eda-pager.json`（显式 rail + 别名） | 95 | 0 | 1 | 42 | 52 | `warn` |
| C | B + 宿主提取 IP5306 手册 | 95 | 0 | 1 | 42 | 52 | `warn` |

B 把 `$1Nx`、`USB5V`、`VBAT`、`3.3V`、`+3.9V` 等节点按原理图映射后，非零应力可判定项为 42 项（36 项耐压 + 6 项电阻功率）；但 26 个“两端映射到同一电压/同网”的项被判为 `zero_voltage_differential`，不再以 0 应力通过。B 的 52 个待确认 = 13 个缺耐压 + 26 个电位差为 0 + 12 个电流无法推算 + 1 个多电源域单一额定值可能低估应力（U2，`multi_rail_understated`）。U6（IP5306）的 6 V 绝对最大输入电压来自本地料号缓存 `cache:C181692`，5 V / 6 V = 83.3% 判为临界；C 的宿主抽取仍会记录手册提取结果，但缓存已提供耐压，抽取不再改变计数。缓存上线前（commit `fac3d2b`）B 为 0 临界/53 待确认、C 为 1 临界/52 待确认，U6 来源为 `llm extraction`；历史快照保留在该提交中。完整来源、下载/转换步骤、工程规模和问题清单见 [`docs/REAL_CASE.md`](docs/REAL_CASE.md)，报告已按 `allow_reprint=false` 脱敏，只保留结论、统计和 findings。

## LLM 适配器（厂商中立）

本地 GGUF 实测可通过 `python scripts/model_lab.py` 离线复验。它将两轮已保存的选择送回 `host` 接口，重建交互页并逐字核对。使用自己的权重时见[运行步骤](docs/local-runs/README.md)。本地实验与下方六条历史 API 记录分开统计。

本作品通过 `host` 模式或厂商 API 接入模型；规则计算本身不依赖模型，模型只做手册额定值抽取和整改建议改写。这样即使模型不可用，规则审查和「待人工确认」清单仍然完整输出，不会因模型故障伪造结论。

| 模式 | 行为 | 是否需要密钥 |
| --- | --- | --- |
| `none` | 只输出规则模板建议 | 否 |
| `fixture` | 读取 `fixtures/` 下的离线样本，来源标记 `llm-fixture` | 否 |
| `host` | 不调用模型；CLI 写请求 JSON，宿主 Agent 填响应 JSON | 否 |
| `codex` | 已登录的 Codex CLI 提取电压、功率及对应原文行 | 是 |
| `openai-responses` | OpenAI Responses API，显式指定模型 | 是 |
| 厂商模式（19 个） | 调用对应厂商 API；协议为 OpenAI 兼容 / Anthropic Messages / Gemini `generateContent` / Cohere v2 chat | 是（`ollama` 本地模式除外） |

厂商适配器由 `margin_sentinel/llm.py` 的注册表驱动：15 家模型厂商（OpenAI、DeepSeek、Anthropic、Google、xAI、阿里云百炼、Moonshot、智谱、MiniMax、百川、阶跃星辰、腾讯混元、讯飞星火、Mistral、Cohere）、3 家推理服务商（Groq、Together AI、硅基流动，托管开源权重模型，不计为模型厂商）和 1 个本地运行时（Ollama，免密钥）。完整清单、默认模型与密钥环境变量用 `margin-sentinel vendors` 查看，表格见 [`docs/VENDOR_RUN.md`](docs/VENDOR_RUN.md)。新增一个使用既有协议的厂商只需加一条注册表记录，不需要新代码。

**已实测与未实测必须分开看**：19 个适配器全部通过本地 mock HTTP 测试；真实 API 运行目前只有 6 条记录（见下文与 [`docs/vendor-runs/SUMMARY.md`](docs/vendor-runs/SUMMARY.md)），其余厂商需要提供密钥后用 `scripts/verify_matrix.py` 补跑。

LLM 只做两件事：从手册文本抽取额定值；改写整改建议。抽取结果只补齐缺失的电压/功率字段，不覆盖网表/配置/料号缓存中已有的值。**抽取来源的 `current_rating_a` 默认不参与判定**：即使模型返回数值，也只保留在 `llm.extractions[].values` 元数据中，并在 `rejected` 标注 `extraction_current_not_used`；只有 `source_section.current_rating_a` 指向「绝对最大额定值 / Absolute Maximum Ratings」及同义章节时才保留该数值，缺失或不匹配会置 `null` 并标注 `missing_source_section` / `section_not_absolute_maximum`，`limit_class` 声明为 `operating` 时标注 `limit_class_not_absolute_maximum`。额定电流仍以器件属性、配置 `part_ratings` 或本地料号缓存为准。抽取契约还要求 `source_section` / `limit_class` 字段；旧响应缺少这两个字段仍可解析（按缺失来源处理，电流值不采用）。`llm.extractions[].source` 记录来源，报告 JSON 的 `llm` 字段和 Markdown 头部记录实际使用的 `vendor` / `model` / `endpoint`，便于复现。

### host 模式工作流

```bash
# 第一遍：生成请求（不会调用任何模型）
margin-sentinel scan --project cases/violation/MarginViolation1205033104.eprj3 \
  --out reports --report-name violation \
  --llm host --llm-requests-out reports/llm-requests.json

# 宿主 Agent（Qoder / Claude Code / Codex 等）读取请求，
# 把模型返回写入 reports/llm-responses.json，键为请求 id：
# {
#   "datasheet:C14663": {"voltage_max_v": 50, "power_w": null,
#                        "current_rating_a": null,
#                        "source_section": {"voltage_max_v": "Absolute Maximum Ratings"},
#                        "limit_class": {"voltage_max_v": "absolute_max"},
#                        "evidence": "DC voltage 50 V", "confidence": 0.9},
#   "finding:power:R1": "更换为额定功率严格大于 2.88 W 的电阻。"
# }

# 第二遍：应用宿主响应并改写建议
margin-sentinel scan --project cases/violation/MarginViolation1205033104.eprj3 \
  --out reports --report-name violation \
  --llm host --llm-responses reports/llm-responses.json \
  --rewrite-suggestions
```

### 真实宿主运行记录（IP5306）

已用真实公开手册完成一次 host 模式闭环，而不是只跑合成 fixture：

- 下载立创商城公开的 IP5306 手册 PDF（10 页），用 `pdftotext -layout` 提取，截取第 6/7/8 节为 `fixtures/datasheets/C181692.txt`。
- CLI 生成 `datasheet:C181692` 请求；宿主读取后返回 `voltage_max_v = 6.0`（第 6 节绝对最大值），`power_w` / `current_rating_a` 返回 `null`，并附中文证据。
- 2026-12-05 首次运行时尚无料号缓存，应用抽取后 U6 由「缺耐压」待确认变为临界（5/6 = 83.3%），报告 `limit_source` 为 `llm extraction`，B → C 的待确认数从 53 降到 52。2026-12-07 加入 `data/part_ratings/C181692.json` 后重跑，B 已由 `cache:C181692` 判为临界，C 中抽取结果仍记录在 `llm.extractions`，但 `applied=[]`，B/C 计数均为 `0 violation / 1 critical / 42 pass / 52 unknown`；旧报告快照保留在 commit `fac3d2b`。
- 未调用任何外部模型 API。命令、请求/响应 JSON、哈希和前后计数见 [`docs/HOST_RUN.md`](docs/HOST_RUN.md)。

`fixture` 模式用于离线测试：样本文件明确标注 `SYNTHETIC FIXTURE — NOT A MANUFACTURER DATASHEET`，报告中的 `llm.mode` 为 `fixture`，不会伪装成真实模型输出。详细调用约定见 [`SKILL.md`](SKILL.md)。

### 厂商 API 模式与验证

#### OpenAI Codex 与 GPT

**四项 Codex 实测均可离线重放。** [固定负载选阻值](docs/CLOSED_LOOP.md)、[公开工程选负载](docs/DIVIDERS.md)与[合成案例选改动组合](docs/OPTIONS.md)使用只读 MCP 工具，由模型选择试算次序。下方例子用 Codex 从手册抽取限值。

**已实测 Codex CLI。** 在 Windows 的 ChatGPT 登录环境下，用 `codex-cli 0.180.0-alpha.5.1` 请求 `gpt-6.2-sol`。输入为 [IP5306 公开摘录](fixtures/datasheets/C181692.txt)。模型返回第 10 行的 6 V，程序核对章节、VIN 引脚和单位后才填入 U1。推荐上限 5.5 V 与典型负载 2.4 A 都没有当作极限值。[脱敏实测记录](docs/codex-run.json) · [详细验证说明](docs/VENDOR_RUN.md#codex-cli)

| 同一合成网表、同一候选方案 | 结果 |
| --- | --- |
| 不调用模型，也不提供 U1 限值 | 候选仍有 1 项待确认 |
| Codex 提供可核对的手册行 | 候选 9 项通过，原方案仍有 2 项违规、1 项临界、6 项通过 |

**无需登录即可复验。** 在项目根目录运行 `python scripts/verify_codex.py`，用保存的结果和同一份原文重算。预期出现 `OK offline replay`。该样例证明了接入和证据核对流程，无法据此推算通用准确率。

**重新调用 Codex。** 先安装 [Codex CLI](https://developers.openai.com/codex/cli/)，运行 `codex login status` 确认登录。实时命令会把匹配到的手册摘录交给 Codex，消耗所选账户额度。以下两个命令分别用于验证公开样例和生成完整报告，任选其一。

```shell
python scripts/verify_codex.py --live --model gpt-6.2-sol
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --study examples/study/plan.json --llm codex --llm-model gpt-6.2-sol --out demo/out/codex
```

**OpenAI API 密钥调用。** 有 API 访问权限时可选 `--llm openai-responses`，显式指定账户可用的模型。下例要求提前设置 `OPENAI_API_KEY`。该入口只完成模拟 HTTP 测试，尚未做付费 API 实测。原有 `--llm openai` 继续走 Chat Completions。Codex CLI、Responses API 和历史中转记录分开列出，均不重复计入厂商数。

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --llm openai-responses --llm-model YOUR_MODEL_ID --llm-api-key-env OPENAI_API_KEY --out demo/out/responses
```

#### 其他厂商与批量验证

```bash
export ANTHROPIC_API_KEY='...'
margin-sentinel scan --project ... \
  --llm anthropic \
  --llm-model claude-sonnet-4-5-20250929 \
  --rewrite-suggestions
```

`configs/default.json` 的 `llm` 段可设置 `model` / `base_url` / `api_key_env` / `max_tokens` / `user_agent`（HTTP User-Agent，默认 `margin-sentinel/<版本>`）；也支持厂商前缀键，如 `anthropic_model`、`anthropic_base_url`。仓库中不保存任何密钥。厂商错误详情在写入异常、报告或运行记录前会按已知格式脱敏（URL `key=`、`Authorization`/`x-api-key`、JSON `key`/`token` 字段、`key:`/`Key =`、`sk-`/`AIza` 前缀）；这表示“堵住已知回显路径”，不是对所有自定义网关错误体的通用秘密识别，使用非标准网关时仍需在公开报告前人工检查。

赛事要求“至少验证一家厂商，并注明模型名称及版本、测试样例、预期结果和运行命令”。本仓库提供一键验证脚本与真实手册样例：

```bash
export ANTHROPIC_API_KEY='...'
python3 scripts/verify_vendor.py --vendor anthropic --model claude-sonnet-4-5-20250929
```

脚本对 `fixtures/datasheets/C181692.txt`（IP5306 真实手册摘录）做一次抽取，校验 `voltage_max_v = 6.0`，并把厂商、精确模型、端点、协议、传输方式（`direct` / `relay` / `local`）、模型厂商、命令、手册哈希、耗时、原文证据和结果写入 `docs/vendor-runs/`。命令、样例与记录格式见 [`docs/VENDOR_RUN.md`](docs/VENDOR_RUN.md)。

要一次补齐多家厂商，用同一份样例跑矩阵：

```bash
python3 scripts/verify_matrix.py --dry-run          # 只列计划与缺失的密钥，不发请求
python3 scripts/verify_matrix.py                    # 跑所有已提供密钥的厂商，并重写 SUMMARY.md
python3 scripts/verify_matrix.py --only qwen,zhipu  # 只跑指定厂商
python3 scripts/verify_matrix.py --summarize-only   # 不发请求，只按现有记录重写汇总表
```

矩阵定义在 [`scripts/vendor_matrix.json`](scripts/vendor_matrix.json)（只写厂商、模型、端点与环境变量名，不含密钥）。汇总表 [`docs/vendor-runs/SUMMARY.md`](docs/vendor-runs/SUMMARY.md) 会区分直连、中转与本地，并列出尚未实测的厂商；中转记录若未显式标注 `--model-vendor`，表中显示"未标注"，不会按模型名猜厂商。

**真实厂商运行（2026-12-05）**：`docs/vendor-runs/` 已有 6 条 `ok=true` 记录，按接入方式分两类。厂商模式 3 条：DeepSeek `deepseek-chat` 直连通过，`voltage_max_v = 6.0`，耗时 1332.4 ms，记录 [`docs/vendor-runs/deepseek-deepseek-chat-20261205T083042Z.json`](docs/vendor-runs/deepseek-deepseek-chat-20261205T083042Z.json)；Anthropic `claude-sonnet-4.5` 经 `eazydata.org` 中转通过，耗时 6618.0 ms，记录 [`docs/vendor-runs/anthropic-claude-sonnet-4.5-20261205T113319Z.json`](docs/vendor-runs/anthropic-claude-sonnet-4.5-20261205T113319Z.json)；Google Gemini `gemini-3.1-pro` 经同一中转通过，耗时 18901.1 ms，记录 [`docs/vendor-runs/google-gemini-3.1-pro-20261205T113338Z.json`](docs/vendor-runs/google-gemini-3.1-pro-20261205T113338Z.json)。OpenAI 兼容入口 3 条：`--vendor openai` 经 `https://eazydata.org/v1` 分别调用模型 `grok-4.7`（xAI）、`gpt-5.6-terra`（OpenAI）、`glm-5`（智谱），均 `ok=true`，耗时 22886.2 / 17574.2 / 17946.5 ms，记录 [`openai-grok-4.7-...`](docs/vendor-runs/openai-grok-4.7-20261205T114245Z.json)、[`openai-gpt-5.6-terra-...`](docs/vendor-runs/openai-gpt-5.6-terra-20261205T114303Z.json)、[`openai-glm-5-...`](docs/vendor-runs/openai-glm-5-20261205T114321Z.json)。这 3 条记录的 `vendor` 字段为 `openai`，证明 OpenAI 兼容适配器与该中转入口可用，不等同于 xAI/智谱原生协议验证。六条记录的 `current_rating_a` 均返回 2.4 A，来自推荐工作条件的典型负载电流而非绝对最大值；`ok` 只校验电压，不校验 `evidence` 或电流。这 6 条记录是 legacy schema `1.0`（`extraction` 中没有 `source_section` / `limit_class`），未重跑；当前流水线不会把抽取电流写入 `current_limit_a`，额定电流只取器件属性或 `part_ratings`。`host` 模式已完成真实手册闭环，但按赛事口径不计厂商。

这 6 条旧记录没有 `transport` / `model_vendor` 字段：[`docs/vendor-runs/SUMMARY.md`](docs/vendor-runs/SUMMARY.md) 按记录里的 `endpoint` 主机推断传输方式（DeepSeek 为直连，其余 5 条为中转），模型厂商由 [`docs/vendor-runs/annotations.json`](docs/vendor-runs/annotations.json) 的人工标注补充；脚本新写出的记录为 schema `1.2`，直接带 `protocol` / `transport` / `model_vendor`。其余 15 个注册厂商目前只有 mock HTTP 测试，没有真实 API 运行记录。

> **数据外发提示**：`openai` / `deepseek` / `anthropic` / `google` 模式会把 finding 的完整 JSON（含位号、器件型号/料号、引脚网络名、电压/限值/计算依据）发送到对应厂商端点。含保密设计时请改用 `host` 模式（CLI 不访问网络，由宿主在本地处理），或先脱敏再调用。`fixture` / `host` 模式不会访问外部 API。

## 误报率统计（需工程师标注）

规则审查的结论必须由工程师复核。`scripts/false_positive_report.py` 把逐条复核变成可核对的数字：

1. `init` 从一个工程的一份或多份报告生成空白标注表（UTF-8 带 BOM 的 CSV，每条结论一行）；
2. 工程师为每行填写 `verdict`：`agree`（工具判定正确）、`disagree`（工具判定错误）或 `uncertain`（无法判断），并在 `note` 写明依据；工具漏报的问题以 `kind=missed` 的行补充；同一结论在不同报告下判定不同且需要区别对待时，用 `report` 列指定该行适用的报告；
3. `summarize` 把标注表与该工程的每份报告合并，输出 Markdown 和 JSON 统计。

```bash
python3 scripts/false_positive_report.py init \
  --report real-cases/eda-pager/reports/eda-pager-default.json \
  --report real-cases/eda-pager/reports/eda-pager-mapped.json \
  --report real-cases/eda-pager/reports/eda-pager-host.json \
  --out real-cases/eda-pager/labels/eda-pager.csv

# 工程师填写 verdict / note 之后：
python3 scripts/false_positive_report.py summarize \
  --labels real-cases/eda-pager/labels/eda-pager.csv \
  --report real-cases/eda-pager/reports/eda-pager-default.json \
  --report real-cases/eda-pager/reports/eda-pager-mapped.json \
  --report real-cases/eda-pager/reports/eda-pager-host.json \
  --out docs/false-positives/eda-pager.md \
  --json-out docs/false-positives/eda-pager.json \
  --require-complete
```

指标：**误报率** = 误报 /（确认 + 误报），只统计工具判为违规或临界的结论；另有「通过被推翻」「应能判定」（待确认但本可判定）和「漏报」。`--require-complete` 在仍有未标注结论时退出码 1；标注表有拼写错误、重复 id 或找不到的 id 时退出码 2。

**当前状态**：`real-cases/eda-pager/labels/eda-pager.csv`（95 行）已由工具作者依据 `docs/REAL_CASE.md` 的既有复核记录填为 `agree`，`reviewer` 列标为 `self`。`summarize` 检测到没有独立复核人签字时**不输出误报率百分比**（显示 `—`），只给绝对计数，并在产物顶部写明来源，见 [`docs/false-positives/eda-pager.md`](docs/false-positives/eda-pager.md)。要得到可引用的误报率，需由独立复核人对照原理图和器件手册重填 `verdict` 与 `reviewer`；在此之前，README 与提交材料不引用任何误报率百分比。完整步骤与新增工程的流程见 [`docs/FALSE_POSITIVE.md`](docs/FALSE_POSITIVE.md)。

新增真实工程时，在装有 `lceda-pro` 的 Linux 上运行一条命令即可完成扫描、导出、脱敏归档和标注表生成：

```bash
python3 scripts/add_real_case.py --project /path/to/Board.eprj3 --name board \
  --config configs/board.json
```

Windows 4.1.128 已验证原生无界面导出。旧版 3.2.175 可改用已导出的网表与 BOM。

## 赛事提交与复现

本仓库参加「AI驱动硬件开发工具生态热身赛」AI Agent 赛道，统一参赛话题为：

```text
#嘉立创EDA AI生态热身赛
```

[参赛片发布简介](demo/contest-description.txt)第一行保留完整话题。发布后须在公开视频页核对简介与播放状态。

| 赛事要求 | 本仓库对应 |
| --- | --- |
| GitHub 公开仓库、中文 README、目标验收表 | 本文件、[`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md) |
| 真实、连续的 Commit / PR 记录 | [按时间查看提交](https://github.com/xiexu-fengshuang/margin-sentinel/commits/main/)，或在 Git 克隆目录运行 `git log --reverse --oneline` |
| 至少 3 个可运行测试案例、安装步骤、命令、预期结果 | [四个独立离线案例与异常输入](docs/JUDGE_CASES.md)，另有三个自建 EDA 工程 `normal`、`marginal`、`violation` |
| 真实输入、操作过程、可核验输出、异常处理、功能与限制 | [参赛片逐段说明](demo/README.md)和[逐帧核对结果](demo/contest-evidence.json)。00:57 拒绝错误限值，01:37 仿真选档与功耗代价，01:53 已实现功能、限制与复验方法 |
| 至少验证一家模型厂商，注明模型版本、样例、预期、命令 | [`docs/VENDOR_RUN.md`](docs/VENDOR_RUN.md)、`scripts/verify_vendor.py`、`scripts/verify_matrix.py`、`docs/vendor-runs/`（6 条 `ok=true` 记录：DeepSeek 直连；Anthropic `claude-sonnet-4.5`、Gemini `gemini-3.1-pro` 与 3 条经 `eazydata.org` OpenAI 兼容入口的 `grok-4.7` / `gpt-5.6-terra` / `glm-5` 为中转；汇总见 [`docs/vendor-runs/SUMMARY.md`](docs/vendor-runs/SUMMARY.md)） |
| Agent 接入（Skill / Workflow / MCP） | [`SKILL.md`](SKILL.md)、[`docs/MCP.md`](docs/MCP.md)、`margin_sentinel/mcp_server.py`、`margin-sentinel vendors` |
| 统一话题 | 本 README 顶部与[视频简介](demo/contest-description.txt)第一行 |

完整提交清单和逐项状态见 [`docs/SUBMISSION.md`](docs/SUBMISSION.md) 与 [`docs/EVENT_COMPLIANCE.md`](docs/EVENT_COMPLIANCE.md)。赛事页面：<https://oshwhub.com/activities/ai-hardware-tool-ecosystem>。

## 测试与验收

```bash
# 全部测试（单元 + 三个真实工程的端到端审查）
bash scripts/run_all.sh

# 仅单元测试（不需要 lceda-pro / Xvfb）
python3 -m pytest -q -m 'not e2e'
```

```powershell
# Windows：同样的测试，用 py 启动器
py -3.12 scripts/run_tests.py
py -3.12 scripts/run_offline.py
```

2026-12-31 在 Windows 11 x64、Python 3.12.10、JLCEDA Pro 4.1.128 上执行 `python -m pytest -ra`，**1093 passed，无跳过**。其中 6 项在真实编辑器上执行。单独运行 `python -m pytest -m "not e2e"` 为 1087 passed, 6 deselected。

在本机运行与 CI 相同的七组界面检查，需要 Node.js 22、Chrome 和下面两项测试依赖。它们会核对参赛片章节、逐句字幕、每个实验的复验链接，以及浏览器中的输入和导出。普通用户使用离线包无需安装这些依赖。

```sh
npm install --prefix demo/out/test-ui --ignore-scripts --no-audit --no-fund jsdom@26.1.0 playwright-core@1.57.0
node scripts/test_ui.cjs
```

GitHub Actions 在 Ubuntu 和 Windows 的 Python 3.10 / 3.12 上测试无 EDA 路径。Windows 实机测试需显式设置 `MARGIN_EDA_BINARY`，Linux 需要命令行和显示服务。

验收对照见 [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md)。

## 目录结构

```text
margin-sentinel/
├── README.md
├── SKILL.md                     # Agent 宿主调用说明、提示词、错误处理
├── pyproject.toml
├── configs/
│   ├── default.json             # 默认规则配置
│   ├── eda-pager.json           # 真实工程 rail 映射（含 $1Nx）
│   └── strict-derating.json     # 示例：按电容种类设置更严格的耐压阈值
├── margin_sentinel/
│   ├── cli.py                   # margin-sentinel scan / doctor / vendors
│   ├── config.py                # 配置加载与校验
│   ├── eda.py                   # lceda-pro / easyeda-pro CLI 封装、工程复制
│   ├── js/export.js             # 编辑器内导出脚本（网表 + BOM）
│   ├── netlist.py               # .enet / UTF-16 BOM 解析
│   ├── normalize.py             # 属性别名、单位解析
│   ├── part_cache.py            # 离线料号额定值缓存加载与校验
│   ├── rules.py                 # 耐压 / 功率 / 电流规则
│   ├── topology.py              # 唯一串联回路的电流估算（LED / 分压）
│   ├── options.py               # 候选位号组合与最少改动比较
│   ├── llm.py                   # 注册表、Codex CLI 和 HTTP 适配器入口
│   ├── mcp_server.py            # MCP stdio 服务器（7 个工具，零依赖）
│   ├── pipeline.py              # 端到端与离线流水线
│   └── report.py                # JSON + Markdown 报告
├── cases/
│   ├── normal/                  # 真实 .eprj3 + case.json
│   ├── marginal/
│   └── violation/
├── examples/offline/            # 合成 .enet + BOM，无 EDA 环境可运行
├── data/part_ratings/           # 本地料号额定值缓存（JSON，运行时只读）
├── fixtures/                    # 离线 LLM 样本与手册摘录
├── real-cases/eda-pager/        # 真实公开工程（源文件不入库）与报告
├── demo/                        # 演示视频脚本、录制说明、发布文案
├── docs/
│   ├── REAL_CASE.md             # 真实工程来源、规模、结论与修复记录
│   ├── FALSE_POSITIVE.md        # 误报率统计口径、标注步骤与新增工程流程
│   ├── HOST_RUN.md              # 宿主 LLM 模式真实运行存档
│   ├── VENDOR_RUN.md            # 厂商验证命令、注册表与记录格式
│   ├── MCP.md                   # MCP 服务器：启动、宿主配置、工具与错误语义
│   ├── SUBMISSION.md            # 赛事提交清单
│   ├── EVENT_COMPLIANCE.md      # 赛事要求逐项对照
│   ├── ACCEPTANCE.md            # 验收对照
│   └── vendor-runs/             # 真实厂商运行记录、annotations.json 与自动生成的 SUMMARY.md
├── reports/                     # 三个案例的参考输出
├── scripts/
│   ├── build_case.js            # 通过编辑器 API 创建案例
│   ├── build_cases.py           # 批量创建三个工程
│   ├── import_project.js        # .epro2/.eprj2 官方导入为 .eprj3
│   ├── fetch_real_case.sh       # 下载并转换真实公开工程
│   ├── verify_vendor.py         # 单个厂商 API 验证与记录
│   ├── verify_matrix.py         # 按矩阵批量验证并生成 docs/vendor-runs/SUMMARY.md
│   ├── vendor_matrix.json       # 验证矩阵（厂商、模型、端点、环境变量名；不含密钥）
│   ├── diff_reports.py          # 报告对比（新增/恶化门禁）
│   ├── infer_rails.py           # 从 .enet 推断电源轨电压草稿（只读）
│   ├── run_cases.sh             # 重新生成参考报告（需要 lceda-pro，仅 Linux）
│   ├── run_all.sh               # 一键测试（bash，自动确保 Xvfb）
│   ├── run_tests.py             # 一键测试（Linux 自动确保 Xvfb；Windows 通过 MARGIN_EDA_BINARY 启用 e2e）
│   ├── false_positive_report.py # 生成标注表并按工程师标注统计误报率（跨平台）
│   └── add_real_case.py         # 一条命令完成真实工程的扫描、导出、脱敏归档与标注表（需 lceda-pro）
└── tests/                       # 单元 + 端到端 + 离线 + 厂商 mock + MCP 协议
```

## 已知限制

1. **扫描按板隔离。** 客户端需打开并激活正确的文档。每板导出一份完整网表和 BOM，图纸定位另逐页核对文档及图元。多板项目一次选择一板，导出异常应先查看错误和警告。
2. **T 型连接需要 junction。** 自动生成的导线如果只是端点相交而未放置 junction，电气连接可能不符合预期。`scripts/build_case.js` 生成的工程虽已用导出的网表验证网络名，但版图/布线仍需在 GUI 中目视复核。
3. **自动网络名不会自动有电压。** 如 `$1N5`、`$1N17` 这类网络必须写入 `rails` 或通过 `--rail` 映射，否则相关检查为「待确认」。映射值来自人工/配置，工具不会从原理图拓扑自动推断电源轨。
4. **Linux 下的 headless 条件。** 必须有 X display（如 Xvfb）、必须以非 root 用户运行；`--no-sandbox` 不被 CLI 接受；没有 DISPLAY 会报 `SPAWN_OWNER_TIMEOUT` / `GLDisplayEGL::Initialize failed`。Windows 已用专业版 4.1.128 验证无头导出。若本机版本无法运行 CLI，可离线读取已导出的 `.enet` 与 BOM。
5. **BOM 编码。** 编辑器落盘的 CSV 是 UTF-16LE 带 BOM、Tab 分隔；本工具也能按 NUL 字节识别无 BOM 的 UTF-16LE/BE，但 Excel/其他脚本直接按 UTF-8 读会乱码。
6. **网表类型。** 实测 `JLCEDA`（JSON）、`Protel2`、`PADS` 可导出；`EASYEDA`、`ALLEGRO`、`JLCEDA_PRO` 返回 `null`。
7. **规则范围有限。** 覆盖直流耐压、指定引脚间压差、电阻功率和有可靠电流依据的额定电流；没有热设计、浪涌、EMC、寿命、降额曲线、多引脚器件内部功耗等检查。电容只做耐压，不做纹波电流。MOSFET 等器件的 `Pd` 会被解析进额定值字段，但功率规则当前只对电阻计算，不构成该器件的功耗判定。
8. **额定值来自器件库/配置/料号缓存，可能缺失或过时。** 工具不会猜；缺失即「待确认」。缓存的 `fetched_at` 超过 `max_age_days` 会被跳过并给出警告；使用 `part_ratings`、缓存或手册抽取时都必须能给出出处。
9. **手册抽取依赖可复制文本。** 扫描版 PDF 需要 OCR；`pdftotext` 失败会作为警告，不会伪造抽取结果。
10. **案例是自动生成的测试电路。** 已通过导出的网表验证连接关系，但没有做人工原理图审美/布线评审；它们用于验证审查流水线，不代表可直接投产的设计。
11. **公开样本有边界。** 四板实测验证了导出、位号、图纸和假设输入下的复算。没有逐位号实测电压或专业签核，也没有测得工业设计上的误报率。
12. **`.epro2` 依赖编辑器 API 转换。** 旧格式不能直接 `open`，必须通过 `importProjectByProjectFile` 转为 `.eprj3`；该 API 的可用性随编辑器版本变化。
13. **模型提供候选，工程师核实适用性。** 工具校验数值、量纲、可识别的章节及可用的响应摘要。无法保证每项参数适用于指定引脚、工况与器件版本。`confidence` 不参与判定，模型给出的电流不直接用于审查。
14. **不替代签核。** 报告是规则计算结果，临界/待确认项必须由工程师结合手册、工况和降额标准复核。
15. **零电位差与多电源域是保守判定。** 同网两脚、不同网络但映射到同一电压、0Ω 电阻都会判 `unknown`。两个已连接端子的两端负载（电阻/电容/电感/二极管/LED/蜂鸣器/保险丝/未识别 other）按引脚间压差计算；连接器/开关等触点类按触点对地最高电位；IC/模块/MOSFET 即使只连两脚也按对地最高电压，避免 GND 未画进网表时压差掩盖对地过压；已连接 3 脚及以上也按对地最高电压；其余按已连接引脚数（封装空置引脚不计），不看识别类型，避免未识别的两端器件被误判得更激进。蜂鸣器、保险丝是两端负载，仍按压差。四脚 Kelvin 接法（4 脚连到 2 个网络）会因「已连接 3 脚及以上按对地」规则计算，可能高估应力；这是已知边界，需人工复核。对 IC/模块/MOSFET 等可能按引脚分域降额的多电源域器件，只有一个额定值且最高电位超过额定值时判 `unknown`（`multi_rail_ambiguous`）；比值处于通过边界与下界（边界×50%）之间时判 `unknown`（`multi_rail_understated`），避免用较高电位域的共同限值把较低电位引脚“假通过”；低于下界的明确低应力按正常通过，避免 unknown 随 IC 数量膨胀。这些情况需要人工补充工作电流、压降或按引脚/按域限值。
16. **公开真实工程报告已脱敏。** `real-cases/eda-pager/reports/` 只保留结论、统计和 findings，省略 64 个器件明细、50 个网络的引脚连接、未映射网络清单及配置中的 rail 映射（B/C 为 48 条网络电压）；因此不能从仓库重建上游原理图。
17. **测试数量取决于环境。** 1,087 项不依赖编辑器，另 6 项需要可用的 EDA CLI。
18. **离线模式只读导出物。** `--netlist` 不重新打开工程，也没有 lceda-pro 版本、页面和导出警告；工程变更后必须重新导出网表/BOM，否则报告会过期。
19. **HTTP 实测记录共 6 条，注册适配器有 19 个。** [Codex CLI 实测](docs/codex-run.json)单独列出。 2026-12-05 用 `verify_vendor.py` 对 IP5306 手册摘录完成 6 条 `ok=true` 记录：DeepSeek `deepseek-chat` 直连（1332.4 ms）；Anthropic `claude-sonnet-4.5` 与 Google Gemini `gemini-3.1-pro` 经 `eazydata.org` 中转（6618.0 / 18901.1 ms）；`--vendor openai` 经 `eazydata.org/v1` 调用 `grok-4.7`（xAI）、`gpt-5.6-terra`（OpenAI）、`glm-5`（智谱）（22886.2 / 17574.2 / 17946.5 ms），这 3 条只验证 OpenAI 兼容适配器与该中转入口，不代表 xAI/智谱原生协议已验证。六条记录均为 legacy schema `1.0` 且未重跑：`current_rating_a` 均返回 2.4 A（推荐工作条件的典型负载电流），没有 `source_section` / `limit_class`；脚本新记录为 `1.2`，带 `protocol` / `transport` / `model_vendor`，但抽取电流仍不参与判定，`ok` 只看电压。其余 15 个注册厂商（含 Cohere 原生协议与 Ollama 本地模式）目前只有本地 mock HTTP 测试，**没有真实 API 运行记录**，需提供密钥后用 `scripts/verify_matrix.py` 补跑；`host` 模式不算厂商 API 验证。
20. **版本与复现范围。** v0.9.0 演示含真实工程导出、合成网表、故意构造的错误回答和保存的宿主回复。Wheel 包含默认配置、选定的缓存和摘录。完整案例、视频和复验脚本请从仓库下载。
21. **模型数值核对。** IC 和模块的模型耐压候选还要匹配明确的供电行，以及单一正电源与零电位参考。数字引脚名仅支持对地近似，特殊命名可能无法识别。[供电适用条件](docs/DATASHEETS.md)。 扫描时，模型补入的耐压和功率必须在手册文本中匹配到同量纲数值，显式声明为工作条件或其他类型的值不采用。匹配行号只能帮助定位，仍需确认引脚和适用条件。多行、单位分列等情况可能匹配失败，详见[复验说明](docs/STUDY.md)。

## License

MIT，见 [LICENSE](LICENSE)。Copyright (c) 2026 xiexu-fengshuang.
