# 一块板，四个工况，两套额定值

[下载离线报告](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/bus.study.html) 后用浏览器打开。它包含全部数据，无需联网或启动服务。选中 **C1 / 上限**，再点 **候选复验**。同一格从 104% 变成 65%，右侧列出输入电压、限值来源及计算依据。

这是合成直流网表。AUX 上的 U1 用来展示如何核对手册，和 BUS 上的器件没有供电关系。候选额定值是假设值，实际选型还要核对封装、温升、瞬态与具体料号。工具不写回原理图或 BOM。

## 从仓库根目录复现

Python 3.10 及以上，运行时只用标准库。以下单行命令适用于 PowerShell 和 Bash，Linux 可将 `python` 换成 `python3`。

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --study examples/study/plan.json --llm host --llm-responses docs/host-run/ip5306-responses.json --out demo/out
```

| 检查项 | 基准 36 V | 低输入 30 V | 升压 40 V | 上限 52 V | 候选在 52 V |
| --- | ---: | ---: | ---: | ---: | ---: |
| C1 耐压 50 V → 80 V | 72% | 60% | 80% 临界 | 104% 违规 | 65% |
| R1 功率 250 mW → 500 mW | 51.8% | 36% | 64% | 108.2% 违规 | 54.1% |
| D1 反向耐压 60 V → 80 V | 60% | 50% | 66.7% | 86.7% 临界 | 65% |

R1 的阻值保持 10 kΩ。52² / 10000 = 0.2704 W，原限值占用率为 108.16%。按默认 80% 临界线，应选严格大于 0.338 W 的功率等级才可能通过本项检查。可以把计划中的 0.5 改成 0.3 再运行，观察该项变成临界。

- **基准**的 9 项检查全部通过。原方案合并四个工况后为 2 项违规、1 项临界、6 项全程通过。候选复验 9 项全程通过。
- **缺少资料**时，去掉 `--llm host --llm-responses docs/host-run/ip5306-responses.json`。示例配置关闭了缓存，U1 没有耐压属性，候选结论变为 `incomplete`。恢复参数后复用历史宿主响应，不会调用在线模型。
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

1. 基准来自规则配置和 `--rail`。另列 1 至 32 个有名字的工况。各工况只覆盖自己的网络，一次可以改变多条轨。不会沿用上一工况的电压或推断电流。手动配置的工作电流保持不变。
2. 可省略 `candidate`。候选按唯一位号覆盖额定值，单位为 V、W、A。仅电阻检查功率，`current_rating_a` 只接受已有额定电流的器件。器件种类、限值类型、容差、拓扑、封装和阻值保持不变。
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
