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

## 由复核清单继续核实的 27 个料号

2026-12-15，按公开工程中重复出现的缺项核对立创商城产品页和同系列[厚声厚膜片阻原厂手册，第 4、5 页](https://datasheet.lcsc.com/datasheet/pdf/0a975aaa49b7c97f38a963127be4a823.pdf#page=5)。第 7 节给出不同封装的电压上限，第 9 节要求结合额定功率和标称阻值。这批记录保留完整型号和阻值匹配条件，只接受不高于表中功率的正额定功率。工作电压计算取表中电压上限与 √(P × R) 的较小值。功率与电流留空，缺少功率时不采用记录。

例如 [C25744](https://www.lcsc.com/product-detail/C25744.html) 标称 10 kΩ，取 62.5 mW 时工作电压上限为 25 V。不能直接用该封装的 50 V 电压上限，也不能用更高的过载值。每项来源和日期可在[离线记录](../data/part_ratings)中核对。

| 料号 / 来源 | 完整型号 | 标称值 | 最大适用功率 | 封装工作电压上限 |
| --- | --- | ---: | ---: | ---: |
| [C25744](https://www.lcsc.com/product-detail/C25744.html) | `0402WGF1002TCE` | 10kΩ | 62.5mW | 50V |
| [C11702](https://www.lcsc.com/product-detail/C11702.html) | `0402WGF1001TCE` | 1kΩ | 62.5mW | 50V |
| [C22939](https://www.lcsc.com/product-detail/C22939.html) | `0603WAF220KT5E` | 2.2Ω | 100mW | 75V |
| [C25741](https://www.lcsc.com/product-detail/C25741.html) | `0402WGF1003TCE` | 100kΩ | 62.5mW | 50V |
| [C25879](https://www.lcsc.com/product-detail/C25879.html) | `0402WGF2201TCE` | 2.2kΩ | 62.5mW | 50V |
| [C25900](https://www.lcsc.com/product-detail/C25900.html) | `0402WGF4701TCE` | 4.7kΩ | 62.5mW | 50V |
| [C25133](https://www.lcsc.com/product-detail/C25133.html) | `0402WGF750JTCE` | 75Ω | 62.5mW | 50V |
| [C25076](https://www.lcsc.com/product-detail/C25076.html) | `0402WGF1000TCE` | 100Ω | 62.5mW | 50V |
| [C25120](https://www.lcsc.com/product-detail/C25120.html) | `0402WGF499JTCE` | 49.9Ω | 62.5mW | 50V |
| [C25117](https://www.lcsc.com/product-detail/C25117.html) | `0402WGF4700TCE` | 470Ω | 62.5mW | 50V |
| [C25087](https://www.lcsc.com/product-detail/C25087.html) | `0402WGF2000TCE` | 200Ω | 62.5mW | 50V |
| [C25092](https://www.lcsc.com/product-detail/C25092.html) | `0402WGF220JTCE` | 22Ω | 62.5mW | 50V |
| [C25104](https://www.lcsc.com/product-detail/C25104.html) | `0402WGF3300TCE` | 330Ω | 62.5mW | 50V |
| [C25768](https://www.lcsc.com/product-detail/C25768.html) | `0402WGF2202TCE` | 22kΩ | 62.5mW | 50V |
| [C25905](https://www.lcsc.com/product-detail/C25905.html) | `0402WGF5101TCE` | 5.1kΩ | 62.5mW | 50V |
| [C25764](https://www.lcsc.com/product-detail/C25764.html) | `0402WGF2003TCE` | 200kΩ | 62.5mW | 50V |
| [C25765](https://www.lcsc.com/product-detail/C25765.html) | `0402WGF2002TCE` | 20kΩ | 62.5mW | 50V |
| [C25756](https://www.lcsc.com/product-detail/C25756.html) | `0402WGF1502TCE` | 15kΩ | 62.5mW | 50V |
| [C25798](https://www.lcsc.com/product-detail/C25798.html) | `0402WGF7502TCE` | 75kΩ | 62.5mW | 50V |
| [C25790](https://www.lcsc.com/product-detail/C25790.html) | `0402WGF4703TCE` | 470kΩ | 62.5mW | 50V |
| [C26083](https://www.lcsc.com/product-detail/C26083.html) | `0402WGF1004TCE` | 1MΩ | 62.5mW | 50V |
| [C25082](https://www.lcsc.com/product-detail/C25082.html) | `0402WGF1500TCE` | 150Ω | 62.5mW | 50V |
| [C25890](https://www.lcsc.com/product-detail/C25890.html) | `0402WGF3301TCE` | 3.3kΩ | 62.5mW | 50V |
| [C11692](https://www.lcsc.com/product-detail/C11692.html) | `0402WGF1242TCE` | 12.4kΩ | 62.5mW | 50V |
| [C25077](https://www.lcsc.com/product-detail/C25077.html) | `0402WGF100JTCE` | 10Ω | 62.5mW | 50V |
| [C25752](https://www.lcsc.com/product-detail/C25752.html) | `0402WGF1202TCE` | 12kΩ | 62.5mW | 50V |
| [C25918](https://www.lcsc.com/product-detail/C25918.html) | `0402WGF7501TCE` | 7.5kΩ | 62.5mW | 50V |

[四板对照](BOARD_BENCHMARK.md)在同一份网表和 BOM 上核对新增资料前后的变化。缺少网络电压的项目即使有了限值也继续待确认。

## 适用范围

这条公式仅对显式带有 `working_voltage_rule` 的匹配缓存记录启用。独立功率检查仍执行。缓存过期、型号冲突或功率超出范围时跳过该条记录。候选额定值假设不验证真实替代料。未覆盖环境温度降额、实际散热和脉冲条件，实际选料需结合具体数据表复核。

运行 `python -m pytest tests/test_working_limits.py` 可复验工作电压、过载、分立器件分类、负电源轨、双极性供电和缓存匹配边界。
