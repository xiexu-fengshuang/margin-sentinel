# 两脚各自对地都不高，为什么还会越限？

[下载交互报告](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/pins.study.html)后用浏览器打开。搜索 `VGS`，点“源极下移”，再点右侧的“整器件”。两次查看使用同一组电压。

| 工况 | 计算 | 结论 |
| --- | --- | --- |
| Q1 源极下移 | 栅极 8 V，源极 −5 V，漏极 6 V。整器件用最大对地电压 8 V 除以 30 V | 整器件为 26.7%。栅源压差 13 V，达到 12 V 上限的 **108.3%**。漏源压差 11 V，占 36.7% |
| Q1 栅极负偏 | 栅极 −8 V，源极 5 V | 栅源压差 −13 V，双向限值同样越限 |
| Q1 源极抬升 | 栅极 13 V，源极 3 V | 栅源压差 10 V，占 83.3%，判为临界 |
| U2 基准 | 输出 3.3 V，输入 5 V | 输出减输入为 −1.7 V，未触及输出相对输入的上限。下限另查 |
| U2 输入掉电 | 假设输入降至 0 V，输出仍为 3.3 V | 输出比输入高 3.3 V，超过手册允许的 0.3 V。建议检查供电顺序与回灌路径 |
| U2 输出负偏 | 地为 0 V，输出 −0.4 V | 地减输出为 0.4 V，触及输出下限 |

这是[独立构造的网表](../examples/pins/bench.enet)和[六种静态假设](../examples/pins/plan.json)（含基准）。它们用于验证规则，未测量实物，也不代表下文公开工程有这些故障。`1100%` 是 3.3 V 相对 0.3 V 的比例，无法据此估算回灌电流、持续时间或损坏程度。

## 离线重跑

在仓库根目录运行，Python 3.10 及以上即可，无需编辑器、模型或网络。

```shell
python -m margin_sentinel.cli scan --netlist examples/pins/bench.enet --config examples/pins/config.json --study examples/pins/plan.json --report-name pins --out demo/out/pins --fail-on violation
```

预期返回 `ok=true` 和退出码 1。基准有 8 项通过，U2 的整器件单一工作上限仍待确认。工况汇总按检查项去重，得到 3 项违规、3 项待确认和 3 项全程通过。栅源正负越限在工况矩阵里各有一格，汇总只计一项。相反极性、缺少网络电压及端子未连接都可以用 `python -m pytest tests/test_pin_limits.py` 复验。

## 追溯到器件和手册

| 料号与封装 | 核对依据 | 声明的限制 |
| --- | --- | --- |
| [C347475](https://www.lcsc.com/product-detail/C347475.html) · 友台 AO3400A，SOT-23 | [UMW 2024 年 11 月版第 1 页，第 3、4 节](https://www.umw-ic.com/static/pdf/25760775cb8854b1a26dfb10132b9140.pdf#page=1)，环境温度 25 °C | G、S、D 分别为 1、2、3 脚。栅源 ±12 V，漏源正向 30 V |
| [C427602](https://www.lcsc.com/product-detail/C427602.html) · 南京微盟 ME6217C33M5G，SOT23-5 | [ME6217 V02 第 2 页，ME6217CXX 引脚表和极限参数](https://datasheet.lcsc.com/lcsc/1912111437_MICRONE-Nanjing-Micro-One-Elec-ME6217C33M5G_C427602.pdf#page=2) | VIN、VSS、CE、NC、VOUT 分别为 1 至 5 脚。输入极限 7 V。输出和 CE 均不得低于 VSS − 0.3 V 或高于 VIN + 0.3 V |

这是人工核对后录入的[配置](../examples/pins/config.json)。程序只将来源保存为文本，不自动下载。手册中的开启阈值、推荐输入范围和额定值需分别核对。换用不同厂家的同名器件时必须重查手册。

## 给自己的工程添加规则

1. 从目标板的报告取得位号和器件信息。只将 `pin_limits` 节放入自己的配置，保留本板电压映射。不要沿用示例电位。
2. 每个位号只允许对应一个器件。`supplier_part`、`manufacturer`、`part`、`footprint` 必须与源数据匹配。原生网表可能用 `Footprint` 表示库编号，名称取 `FootprintName` 和 BOM。手册链接或文件标记填在 `source`，版本、页码、章节和适用条件写在 `section`。
3. `limits` 键为字母开头的短名称。`positive`、`negative` 都是 `["编号","引脚名"]`。按前者电位减后者电位计算。单侧或幅度检查的 `max_v` 使用大于零的伏特数。区间检查使用两个带符号的电压边界。位号、物料、引脚或配置不一致会停止扫描。`checks.voltage` 不能关闭。
4. 保留所有工作状态下可能同时出现的电位，特别是浮动参考、上掉电次序与负电源。可用 `--study` 或 `recheck` 逐一比较，也可通过 MCP 传入相同配置。每条 `pin_voltage` 记录保留独立标识、适用方向、原始压差和判定应力。

| `mode` | 比较方式，记 δ 为所选电位差 | 使用示例 |
| --- | --- | --- |
| `magnitude` | 取绝对值，对正负两侧使用相同幅度上限 | 双向栅源额定值 |
| `forward` | 使用正向压差。反向判待确认 | N 沟道 MOS 管的正向漏源额定值 |
| `upper` | 取 `max(0, δ)`，单独检查一个方向。下限需另设反向一条，可以用不同的参考脚 | VOUT − VIN 与 VSS − VOUT 分别限制在 0.3 V 内 |
| `operating` | 比较 `min_v ≤ δ ≤ max_v`，报告两侧余量和最近边界 | IP5306 充电输入 4.65–5.5 V |

区间以外判违规，端点没有余量，工具标为临界。区间内部为通过。两个边界均需来自适用于当前工作模式的手册条目。见[六组工况与复现方法](OPERATING.md)。

前三种模式默认 80% 进入临界，达到 100% 便触发违规。`magnitude` 和 `forward` 在声明压差为零时保守地保留待确认。`upper` 允许在电位已知且相等时给出该方向未触线的结论。输入无从确定时不填零。只改变候选整器件额定值不会放宽引脚限值。即使所有引脚规则通过，整器件检查和缺失项仍独立保留。

## EDA-Pager 实机对照

2026-12-18 使用 JLCEDA Pro 4.1.128 重新导入 [EDA-Pager 公开附件](https://oshwhub.com/course-examples/eda-pager)。采用[原工程电压假设](../configs/eda-pager.json)，单独增加上述两颗器件的 7 项限制。用同一次导出的器件快照复算并逐项对照。

| 对照组 | 违规 | 临界 | 待确认 | 通过 | 总数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原检查 | 0 | 1 | 52 | 42 | 95 |
| 加入引脚检查 | 0 | 1 | 52 | 49 | 102 |

原 95 项内容一致。实机选中 Q1 和 U2，两次均回读图元和视口。新增的 7 项只适用于这里的输入假设，未纳入[四板基线](BOARD_BENCHMARK.md)。[实测摘要](pin-benchmark.json)不包含上游图纸、坐标或网表。

复验需自行取得上游附件。按[四板复验说明](BOARD_BENCHMARK.md)准备 ZIP 和编辑器。只在授权的 EDA 工作目录下处理临时副本。示例中的路径需换为本机目录。

```powershell
python scripts/verify_pins.py --archive real-cases/downloads/eda-pager.zip --work-root "$env:USERPROFILE/Documents/LCEDA-Pro/projects"
```

脚本核对压缩包摘要、工程身份、引脚方向、原检查及两次选中结果，成功后输出统计。请保留上游许可要求，勿将完整工程、网表或带图纸的报告纳入公开仓库。
