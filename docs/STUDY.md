# 一块板，四个工况，两套额定值

[下载离线报告](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/bus.study.html) 后用浏览器打开。它包含全部数据，无需联网或启动服务。选中 **C1 / 上限**，再点 **候选复验**。同一格从 104% 变成 65%，右侧列出输入电压、限值来源及计算依据。

这是合成直流网表。AUX 上的 U1 用来展示如何核对手册，和 BUS 上的器件没有供电关系。候选额定值是假设值，实际选型还要核对封装、温升、瞬态与具体料号。工具不写回原理图或 BOM。

## 电压与电阻公差同时变化

[下载边界复验报告](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/corners.study.html) 后打开。点 R1 的“标称阻值”格，再点上方 49 V 与 9.5 kΩ 对应的格子。两次输入都为 49 V，结论却不同。

| 合成网表 R1 | 45 V | 49 V |
| --- | ---: | ---: |
| 9.5 kΩ，−5% | 85.3% 临界 | **101.1% 违规** |
| 10.5 kΩ，+5% | 77.1% 通过 | 91.5% 临界 |

同一电阻按 10 kΩ 标称阻值计算，49² / 10000 = 240.1 mW，占 250 mW 的 96.04%。阻值落到 9.5 kΩ，功耗约 252.74 mW。换成 500 mW 的候选功率等级后，同一点占用约 50.5%。示例中 ±5% 由计划指定。

```shell
python -m margin_sentinel.cli recheck --report demo/bus.study.html --study examples/study/corners.json --out demo/out --fail-on violation
```

退出码 1。`study.corners.additional_violations` 是只在边界组合中越限、基准和已命名工况都未越限的检查项数。`examples` 最多列出前五项。临界和未知另行统计。当前例子中，基准 9 项通过，四个边界组合带来 1 项新增违规。

[计划文件](../examples/study/corners.json)中的 `corners.rails` 为各网络独立的 [低值, 高值]，单位 V。`corners.resistors` 按唯一位号指定对称百分比，`5` 表示 ±5%，也可用 `"property"` 读取明确标注的对称公差。电阻标称值、原额定值与来源保留在快照中。每个边界按本工况的实际试算阻值重新计算功率和拓扑电流，配置指定的电流仍优先。

```json
{
  "corners": {
    "rails": {"VIN_40V": [36, 52]},
    "resistors": {"R1": "property", "R2": "property"}
  }
}
```

上面的计划可直接配合 `demo/marginal.study.html` 复算。自建工程中两只 100 kΩ 电阻都有 ±1% 的属性，组合数为 2 × 2 × 2 = 8。缺少明确公差、位号冲突、阻值无效都会在执行前报错。

- 选择 1 至 5 个独立变量，展开所有端点组合。基准固定保留，另计的具名工况与组合总数不超过 32。具名工况和边界各自从基准出发。没有独立变量时仍可只用 `conditions`。
- 只计算列出的点。内部点、变量相关性、实际容差分布、温度漂移或开关瞬态可能改变结果。多个组合都通过，也不能据此宣布整个连续区间安全。
- [反算压差阈值](TRIAGE.md) · [补录未知网络并复算](RECHECK.md) · [使用自己的手册](DATASHEETS.md) · [四个公开工程的定位与复算基准](BOARD_BENCHMARK.md)

## 原理图定位

[原理图联动示例](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/marginal.study.html)来自仓库的 marginal 工程。下载 HTML 后双击打开。选中 C1 的上限格，聚焦图显示电容所在支路。点“查看整页”，选择 R1 或 R2 的圆圈即可反查当前工况下该器件的首条检查。切换器件会清空搜索与筛选。计算使用的候选值不会覆盖图纸上的原始标注。

在仓库根目录可直接查询随附的 [JSON](../demo/marginal.study.json)，无需安装 EDA。

```shell
python -m margin_sentinel.cli locate --report demo/marginal.study.json --ref C1
```

应返回 `live=false`、`Board1 / P1`、X 650、Y 610。要为自己的工程生成报告，先配置支持 CLI 的 EDA，再按下例替换路径与工况文件。省略 `--study` 时只计算基准工况。

```shell
python -m margin_sentinel.cli scan --project cases/marginal/MarginMarginal1205033104.eprj3 --study demo/conditions.json --schematic --out demo/out --report-name marginal
```

**要在编辑器中定位**，需另有已打开该工程的 EDA 会话。扫描用的临时副本会话已经关闭。用对应版本的 EDA CLI 执行 `session list` 核对会话，将下方 SESSION_ID 换为实际值。HTML 自身不会连接编辑器。

```shell
python -m margin_sentinel.cli locate --report demo/out/marginal.study.json --ref C1 --session SESSION_ID
```

大工程打开后可能仍在加载。程序在 90 秒内等待工程树与图页就绪。已加载的工程名称不匹配时，会在切换图页前停止。

本地工程的运行时 UUID 可能随副本路径改变。定位按工程名、原理图及图页 UUID、位号、器件唯一 ID、图元 ID 和坐标核对。它会激活图页、清除上一次选择、按图元 ID 选择并缩放，回读选中 ID 和视口后才返回 `live=true`。不保存设计，不关闭传入的会话。定位只确认位置，改值、换料或改线后要重新扫描才能确认电气结果。

**图纸保密**　`--schematic` 仅适用于 `--project`，与 `--redact` 互斥。HTML 与 JSON 都可能含完整图纸、标注和网络信息。仅分享有权公开的工程。单次嵌入的 SVG 原始数据上限为 16 MiB。多页 ZIP 按原理图名、序号、页名共同匹配，无法确认时只返回坐标并提示原因。

### 多板、多页与分单元器件

- 一次只审查一块板。工程内有多块带原理图的板时，用 `--board "板名"` 或 MCP 的 `board` 选择，缺省会列出可选项。各板单独导出，防止同一位号或同名网络串用。未指定报告名时，输出名自动包含板名与短摘要。
- 同一原理图只导出一次整板网表、物料表与图纸，按页回读符号坐标。统计中 `targets` 是匹配的器件数，`symbols` 是可定位符号数，`previews` 是带预览的页数。
- 一个 U1 可能拆分为多个符号。查 `--ref U1` 会列出各个单元的位置。查看原图可用下拉框选单元，在编辑器里定位须加 `--unit "单元名"`。每个单元必须属于同一个电气器件并具有唯一单元名，位号冲突和身份不确定时不自动定位。

## 从仓库根目录复现

Python 3.10 及以上，运行时只用标准库。以下单行命令适用于 PowerShell 和 Bash，Linux 可将 `python` 换成 `python3`。

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --study examples/study/plan.json --llm host --llm-responses docs/host-run/ip5306-bound.json --out demo/out
```

| 检查项 | 基准 36 V | 低输入 30 V | 升压 40 V | 上限 52 V | 候选在 52 V |
| --- | ---: | ---: | ---: | ---: | ---: |
| C1 耐压 50 V → 80 V | 72% | 60% | 80% 临界 | 104% 违规 | 65% |
| R1 功率 250 mW → 500 mW | 51.8% | 36% | 64% | 108.2% 违规 | 54.1% |
| D1 反向耐压 60 V → 80 V | 60% | 50% | 66.7% | 86.7% 临界 | 65% |

R1 的阻值保持 10 kΩ。52² / 10000 = 0.2704 W，原限值占用率为 108.16%。按默认 80% 临界线，应选严格大于 0.338 W 的功率等级才可能通过本项检查。可以把计划中的 0.5 改成 0.3 再运行，观察该项变成临界。

- **基准**的 9 项检查全部通过。原方案合并四个工况后为 2 项违规、1 项临界、6 项全程通过。候选复验 9 项全程通过。
- **缺少资料**时，去掉 `--llm host --llm-responses docs/host-run/ip5306-bound.json`。示例配置关闭了缓存，U1 没有耐压属性，候选结论变为 `incomplete`。恢复参数后复用历史宿主响应，不会调用在线模型。
- **自动化拦截**时，给完整命令追加 `--fail-on violation`，退出码为 1。假设换料不会消除原方案的违规。默认成功运行退出 0，输入错误退出 2。
- **核对证据**时，展开“手册抽取记录”。[IP5306 摘录](../fixtures/datasheets/C181692.txt)中有 6 V 与 5.5 V 两个上限。宿主选择第 6 节 VIN 极限值 6 V，工具记录匹配数量和单位的行号及文本 SHA-256。只匹配数量和单位无法证明引脚、章节或测试条件适用。显式标为 operating / other 的模型值以及找不到对应数量的值不会填入绝对额定值。多行表格、单位单列和 OCR 错误可能造成漏匹配，需人工复核。

## 用自己的工程

将 `--netlist` 换成实际网表路径，或在已配置 EDA CLI 的 Windows / Linux 上使用 `--project xxx.eprj3`。用自己的配置和工况计划，移除示例响应。先确认网名及电源范围，避免把演示值套到真实板上。

```json
{
  "conditions": {
    "低输入": {"BUS": 30},
    "升压": {"BUS": 40},
    "上限": {"BUS": 52}
  },
  "candidate": {
    "C1": {"voltage_max_v": 80},
    "D1": {"voltage_max_v": 80},
    "R1": {"power_w": 0.5}
  }
}
```

1. 基准来自规则配置和 `--rail`。可另列具名工况或枚举独立边界，合计 1 至 32 组。各工况只覆盖自己的网络，一次可以改变多条轨。不会沿用上一工况的电压或推断电流。手动配置的工作电流保持不变。
2. 可省略 `candidate`。候选按唯一位号覆盖额定值，单位为 V、W、A。仅电阻检查功率，`current_rating_a` 只接受已有额定电流的器件。候选不会改变器件种类、限值类型、拓扑、封装或标称阻值。原方案与候选使用相同的工况及公差组合。
3. 网表导出和手册抽取在工况循环外完成。每一列独立运行原有拓扑估算与降额规则。只覆盖显式列出的直流工况，不搜索连续区间，也不做瞬态仿真。报告含网名与手册证据，和 `--redact` 互斥。
4. 匹配键为检查规则与器件 ID。汇总按违规、临界、待确认、通过的顺序取最严重项，同级取占用率较高的一项。单项在不同工况下可以同时存在违规和未知，`unknown_in` 保留全部未知工况，`unresolved_checks` 独立计数，不能直接和违规项数相加。检查集为空时返回数据不全。

## 输出与自动测试

| 位置 | 含义 |
| --- | --- |
| CLI / MCP 返回的 `summary`、`verdict` | 原方案跨工况最坏结论。基准另存于 `baseline`，候选见 `study.candidate` |
| `bus.json`、`bus.md` | 保留原方案基准明细，并附工况汇总 |
| `bus.study.json` | `original` 和可选的 `candidate` 各含逐列 `runs`、最坏项 `envelope`、汇总 `summary` |
| `bus.study.html` | 单文件交互报告，含计划摘要、计算依据和模型取值记录 |

```shell
python -m pytest tests/test_study.py tests/test_rating_trace.py tests/test_review_boundaries.py
```

可选的前端测试需要 Node.js 和 jsdom。在运行本页第一条命令后执行 `npm install --no-save --package-lock=false --ignore-scripts jsdom@26.1.0` 和 `node scripts/test_study_ui.cjs`。持续集成另将生成的 HTML 与仓库内的示例逐字比对。
