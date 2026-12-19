# 4.45 V 没有触及 6 V 极限，为什么还要复核？

[下载单文件演示](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/operating.study.html)，用浏览器打开，点下方对照图的“压降过大”。输入只有 4.45 V，耐压检查显示 **74.2% 通过**，同一工况的充电输入却低于推荐下限 **200 mV**。再点“过高”，5.6 V 高于推荐上限 100 mV，距离绝对上限仍有 400 mV。

## 证据与范围

[英集芯 IP5306 V1.3 手册第 2 页](https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf#page=2)将 1 脚定义为充电输入，散热焊盘接地。[第 4 页第 6、7 节](https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf#page=4)分别列出输入极限和推荐工作条件。料号见[立创商城 C181692](https://item.szlcsc.com/193089.html)。

- **电气极限。** 复用[既有宿主回答](host-run/ip5306-bound.json)及其原文摘要，在[输入摘录](../fixtures/datasheets/C181692.txt)第 10 行找到 6 V。程序只把这个值用于正向耐压上限检查。摘录历史页码见[勘误](DATASHEETS.md)。
- **推荐工作范围。** 人工把充电输入的 4.65–5.5 V 明确写入[配置](../examples/operating/config.json)，比较 VIN 相对 PowerPAD 的有符号压差。模型不能自行改变这两个边界。
- **工况。** [合成网表](../examples/operating/bench.enet)只保留本实验用到的两个端子。`EP` 是这个样例为散热焊盘指定的标识。真实符号必须使用工程导出中的编号和名称。[六种静态电位](../examples/operating/plan.json)包括配置中的基准，均为假设。没有对实物充电或测量。

| VIN 相对参考地 | 6 V 耐压检查 | 工作范围检查 | 距最近边界 |
| --- | --- | --- | ---: |
| 5.00 V | 83.3% 临界 | 通过 | 350 mV |
| 4.45 V | 74.2% 通过 | 低于下限 | −200 mV |
| 4.65 V | 77.5% 通过 | 下限临界 | 0 mV |
| 5.50 V | 91.7% 临界 | 上限临界 | 0 mV |
| 5.60 V | 93.3% 临界 | 高于上限 | −100 mV |
| 6.10 V | 101.7% 违规 | 高于上限 | −600 mV |

**不要把工作范围违规解释为已经损坏器件。** 这表示该充电输入工况超出手册推荐条件。实际还需检查电压跌落、工作状态、器件版本、温度和时序。若关闭输入属于设计允许的状态，应将充电工况与未接适配器的工况分开评估。这里没有覆盖静态极限下限、动态负载、电池保护、热设计和其他引脚。

## 复现

从仓库或完整离线包的根目录运行 `python scripts/quickcheck.py`。单独复现本实验可运行

```shell
python -m margin_sentinel.cli scan --netlist examples/operating/bench.enet --config examples/operating/config.json --study examples/operating/plan.json --llm host --llm-responses docs/host-run/ip5306-bound.json --report-name operating --out demo/out/operating --fail-on violation
```

命令应输出 `ok=true`，按跨工况的原方案返回退出码 `1`。基准两项为 1 临界、1 通过。汇总按检查项取最严重工况，两项都曾违规。打开 `demo/out/operating/operating.study.html` 可逐格核对，图中圆点只表示给定的离散工况。绿色带表示推荐范围。虚线仅在能把手册供电上限对应到同一对端子、所有工况的参考均为零且整器件均可判定时显示。

## 用于自己的电路

依照[引脚限值配置](PIN_LIMITS.md)核对料号、型号、厂家、封装和引脚身份。在相应器件的 `limits` 中增加显式条目，填写适用引脚和手册数值。例如本样例使用

```json
{
  "VIN": {
    "positive": ["1", "VIN"],
    "negative": ["EP", "PowerPAD"],
    "mode": "operating",
    "min_v": 4.65,
    "max_v": 5.5
  }
}
```

上下限必须是有限数值且下限严格小于上限。允许带符号的区间。电压单位为伏。记压差为 δ，程序计算 `lower_margin_v = δ − min_v`、`upper_margin_v = max_v − δ`，取较小者为 `margin_v`。正数表示仍有余量，负数表示越界。**恰好等于端点仍在闭区间内，工具标为临界以提醒零余量。** 这是本工具的提示策略。工作区间不套用单一极限的百分比降额线。

报告的 `pin_voltage` 项保存 `limit_class=operating`、`inputs.signed_v`、两侧余量及最近边界。由于没有单一适用的百分比，`ratio` 留空，`ratio_text` 显示电压差。是否缺少依据请依据 `severity` 和 `unknown_reason` 判断。有缺项时不填零。离线复算和候选方案保留原始手册约束，候选整器件上限的变化不会改写工作区间。
