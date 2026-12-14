# 电阻限值复核

## 哪些值可用于直流判定

`Overload Voltage (Max)`、`Max Overload Voltage` 表示过载条件。缺少连续工作限值时，程序保留 `overload_voltage_v` 供人工核查，耐压检查记为 `unknown / overload_only`。即使手册抽取返回了正确的数字，电阻条目若来自标注脉冲、浪涌或过载的行或段落，也不会自动填入。

这个区分来自实际手册。[UNI-ROYAL 厚膜片阻系列资料](https://datasheet.lcsc.com/lcsc/2206010216_UNI-ROYAL-Uniroyal-Elec-0805W8F1002T5E_C17414.pdf#page=5)第 7 节分别列出了 0805 的 150 V 工作电压上限和 300 V 过载电压。第 9 节还要求根据阻值与功率限制连续工作电压。对满足下表约束的缓存记录，按 `min(150 V, √(P × R))` 计算，P 为工程声明的额定功率，R 为标称阻值。

## EDA-Pager 上的回归

2026-12-14 用 JLCEDA Pro 4.1.128 重新导入公开工程，按 `configs/eda-pager.json` 的电压假设进行审查。以下 4 个料号原先均使用库属性中的过载字段。缓存按供应商料号、制造商完整型号和标称阻值共同匹配，这批记录仅接受大于 0 且不超过 125 mW 的工程额定功率。记录没有为缺少功率的元件补猜功率。

| 工程位号 | 料号与型号 | 标称阻值 | 工程额定功率 | 连续电压计算上限 |
| --- | --- | ---: | ---: | ---: |
| R7、R18 | [C17414 · 0805W8F1002T5E](https://www.lcsc.com/product-detail/C17414.html) | 10 kΩ | 125 mW | 35.36 V |
| R3 | [C4328 · 0805W8F2002T5E](https://www.lcsc.com/product-detail/C4328.html) | 20 kΩ | 125 mW | 50 V |
| R5 | [C17606 · 0805W8F200KT5E](https://www.lcsc.com/product-detail/C17606.html) | 2 Ω | 125 mW | 0.50 V |
| R6 | [C28319 · 0805W8F500LT5E](https://www.lcsc.com/product-detail/C28319.html) | 0.5 Ω | 125 mW | 0.25 V |

R18 与 R3 分别按 3.3 V、3.9 V 计算，结果仍为通过。R5、R6、R7 的实际压降缺乏依据，仍需人工确认。全板得到 1 项临界、42 项通过、52 项待确认。旧版公开报告保留其原始输出，不能用其中的过载字段作为连续工作依据。

## 适用范围

这条公式仅对显式带有 `working_voltage_rule` 的匹配缓存记录启用。独立功率检查仍执行。缓存过期、型号冲突或功率超出范围时跳过该条记录。候选额定值假设不验证真实替代料。未覆盖环境温度降额、实际散热和脉冲条件，实际选料需结合具体数据表复核。

运行 `python -m pytest tests/test_working_limits.py` 可复验工作电压、过载、分立器件分类、负电源轨、双极性供电和缓存匹配边界。
