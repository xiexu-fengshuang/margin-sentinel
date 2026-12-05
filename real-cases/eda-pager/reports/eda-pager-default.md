# 裕量哨兵审查报告：EDA-Pager

- 工程：`/data/shared/oshw-margin-agent/real-cases/eda-pager/EDA-Pager.eprj3`
- 生成时间：2026-12-05T04:08:22+00:00
- EDA 版本：JLCEDA Pro 4.1.126.e878aa07
- 规则配置：default（耐压/功率/电流阈值 80%）
- LLM 模式：none

## 结论

**需复核**：违规 0 项，临界 0 项，待确认 83 项，通过 12 项（共 95 项）。

已审查页面：Board1/P1

## 判定依据

| 规则 | 计算式 | 判定阈值 |
| --- | --- | --- |
| 耐压裕量 | \|最高引脚电压 − 最低引脚电压\| / 最大额定电压 | 绝对最大值：临界 80%，违规 100%；工作上限：>100% 违规 |
| 功率裕量 | U² / R / 额定功率（仅电阻） | 临界 80%，违规 100% |
| 电流裕量 | U / R 或配置 current_estimates / 额定电流 | 临界 80%，违规 100% |

本次限额来源统计：

| 来源 | 数量 |
| --- | --- |
| 器件属性 | 81 |
| 缺失 | 14 |

非通过项输入明细：

| 位号 | 规则 | 输入 | 限额 | 判定 |
| --- | --- | --- | --- | --- |
| 1 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net $1N33", "pin 2 net $1N36"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| 2 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net $1N36", "pin 2 net $1N33"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| 3 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net $1N33", "pin 2 net $1N34"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| 4 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net $1N34", "pin 2 net $1N33"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| B+1 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net VBAT"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| B-1 | 耐压裕量 | {"pins": {"GND": 0.0}} | 缺失 | 待确认（缺少最大额定电压属性） |
| BUZZER1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net SPK+"]} | 5 V | 待确认（网络电压未映射） |
| C12 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net MCU_RST"]} | 100 V | 待确认（网络电压未映射） |
| C3 | 耐压裕量 | {"pins": {"+3.9V": 3.9}, "unmapped_nets": ["pin 1 net $1N17"]} | 50 V | 待确认（网络电压未映射） |
| C4 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net $1N20", "pin 2 net $1N19"]} | 100 V | 待确认（网络电压未映射） |
| C5 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net USB5V"]} | 25 V | 待确认（网络电压未映射） |
| C6 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net $1N45"]} | 25 V | 待确认（网络电压未映射） |
| C7 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net $1N35"]} | 25 V | 待确认（网络电压未映射） |
| C8 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net VBAT"]} | 25 V | 待确认（网络电压未映射） |
| CARD1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin C1 net USIM0_PWR", "pin C2 net USIM0_RESET", "pin C3 net USIM0_CLK", "pin C7 net USIM0_DATA"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| L1 | 电流裕量 | {"current_estimate_a": null, "pins": {"+3.9V": 3.9}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net $1N19"]} | 2.8 A | 待确认（网络电压未映射） |
| L1 | 耐压裕量 | {"pins": {"+3.9V": 3.9}, "unmapped_nets": ["pin 1 net $1N19"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| L2 | 电流裕量 | {"current_estimate_a": null, "pins": {}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net $1N44", "pin 2 net VBAT"]} | 6 A | 待确认（网络电压未映射） |
| L2 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net $1N44", "pin 2 net VBAT"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| PW1 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net $1N32", "pin 2 net $1N32"]} | 50 mA | 待确认（网络电压未映射） |
| PW1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net $1N32", "pin 2 net $1N32"]} | 12 V | 待确认（网络电压未映射） |
| Q1 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net BLK", "pin 3 net LEDK"]} | 5.8 A | 待确认（网络电压未映射） |
| Q1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net BLK", "pin 3 net LEDK"]} | 30 V | 待确认（网络电压未映射） |
| R1 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 2 net $1N7"]} | 125 mW | 待确认（网络电压未映射） |
| R1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net $1N7"]} | 150 V | 待确认（网络电压未映射） |
| R10 | 功率裕量 | {"pins": {"3.3V": 3.3}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 1 net MCU_RST"]} | 125 mW | 待确认（网络电压未映射） |
| R10 | 耐压裕量 | {"pins": {"3.3V": 3.3}, "unmapped_nets": ["pin 1 net MCU_RST"]} | 150 V | 待确认（网络电压未映射） |
| R11 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 5100.0, "unmapped_nets": ["pin 2 net $1N67"]} | 125 mW | 待确认（网络电压未映射） |
| R11 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net $1N67"]} | 150 V | 待确认（网络电压未映射） |
| R12 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 5100.0, "unmapped_nets": ["pin 2 net $1N65"]} | 125 mW | 待确认（网络电压未映射） |
| R12 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net $1N65"]} | 150 V | 待确认（网络电压未映射） |
| R13 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 5100.0, "unmapped_nets": ["pin 2 net $1N140"]} | 125 mW | 待确认（网络电压未映射） |
| R13 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net $1N140"]} | 150 V | 待确认（网络电压未映射） |
| R14 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 5100.0, "unmapped_nets": ["pin 2 net $1N138"]} | 125 mW | 待确认（网络电压未映射） |
| R14 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net $1N138"]} | 150 V | 待确认（网络电压未映射） |
| R15 | 功率裕量 | {"pins": {"3.3V": 3.3}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 1 net BT_MID"]} | 125 mW | 待确认（网络电压未映射） |
| R15 | 耐压裕量 | {"pins": {"3.3V": 3.3}, "unmapped_nets": ["pin 1 net BT_MID"]} | 150 V | 待确认（网络电压未映射） |
| R16 | 功率裕量 | {"pins": {"3.3V": 3.3}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 1 net BT_LIFT"]} | 125 mW | 待确认（网络电压未映射） |
| R16 | 耐压裕量 | {"pins": {"3.3V": 3.3}, "unmapped_nets": ["pin 1 net BT_LIFT"]} | 150 V | 待确认（网络电压未映射） |
| R17 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 4700.0, "unmapped_nets": ["pin 1 net $1N167"]} | 125 mW | 待确认（网络电压未映射） |
| R17 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net $1N167"]} | 150 V | 待确认（网络电压未映射） |
| R18 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 2 net BLK"]} | 125 mW | 待确认（网络电压未映射） |
| R18 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net BLK"]} | 150 V | 待确认（网络电压未映射） |
| R2 | 功率裕量 | {"pins": {"+5V": 5.0}, "resistance_ohm": 100000.0, "unmapped_nets": ["pin 2 net $1N22"]} | 125 mW | 待确认（网络电压未映射） |
| R2 | 耐压裕量 | {"pins": {"+5V": 5.0}, "unmapped_nets": ["pin 2 net $1N22"]} | 150 V | 待确认（网络电压未映射） |
| R3 | 功率裕量 | {"pins": {"GND": 0.0}, "resistance_ohm": 20000.0, "unmapped_nets": ["pin 2 net $1N17"]} | 125 mW | 待确认（网络电压未映射） |
| R3 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net $1N17"]} | 150 V | 待确认（网络电压未映射） |
| R4 | 功率裕量 | {"pins": {"+3.9V": 3.9}, "resistance_ohm": 82000.0, "unmapped_nets": ["pin 1 net $1N17"]} | 125 mW | 待确认（网络电压未映射） |
| R4 | 耐压裕量 | {"pins": {"+3.9V": 3.9}, "unmapped_nets": ["pin 1 net $1N17"]} | 150 V | 待确认（网络电压未映射） |
| R5 | 功率裕量 | {"pins": {}, "resistance_ohm": 2.0, "unmapped_nets": ["pin 1 net USB5V", "pin 2 net $1N45"]} | 125 mW | 待确认（网络电压未映射） |
| R5 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net USB5V", "pin 2 net $1N45"]} | 150 V | 待确认（网络电压未映射） |
| R6 | 功率裕量 | {"pins": {}, "resistance_ohm": 0.5, "unmapped_nets": ["pin 1 net VBAT", "pin 2 net $1N35"]} | 125 mW | 待确认（网络电压未映射） |
| R6 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net VBAT", "pin 2 net $1N35"]} | 150 V | 待确认（网络电压未映射） |
| R7 | 功率裕量 | {"pins": {}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 1 net $1N37", "pin 2 net $1N32"]} | 125 mW | 待确认（网络电压未映射） |
| R7 | 耐压裕量 | {"pins": {}, "unmapped_nets": ["pin 1 net $1N37", "pin 2 net $1N32"]} | 150 V | 待确认（网络电压未映射） |
| R8 | 功率裕量 | {"pins": {"3.3V": 3.3}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 2 net $1N88"]} | 125 mW | 待确认（网络电压未映射） |
| R8 | 耐压裕量 | {"pins": {"3.3V": 3.3}, "unmapped_nets": ["pin 2 net $1N88"]} | 150 V | 待确认（网络电压未映射） |
| R9 | 功率裕量 | {"pins": {"3.3V": 3.3}, "resistance_ohm": 10000.0, "unmapped_nets": ["pin 1 net BT_RIGHT"]} | 125 mW | 待确认（网络电压未映射） |
| R9 | 耐压裕量 | {"pins": {"3.3V": 3.3}, "unmapped_nets": ["pin 1 net BT_RIGHT"]} | 150 V | 待确认（网络电压未映射） |
| RF1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net LET_ANT"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| SW1 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net BT_RIGHT", "pin 2 net BT_RIGHT"]} | 50 mA | 待确认（网络电压未映射） |
| SW1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net BT_RIGHT", "pin 2 net BT_RIGHT"]} | 12 V | 待确认（网络电压未映射） |
| SW2 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net BT_MID", "pin 2 net BT_MID"]} | 50 mA | 待确认（网络电压未映射） |
| SW2 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net BT_MID", "pin 2 net BT_MID"]} | 12 V | 待确认（网络电压未映射） |
| SW3 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net BT_LIFT", "pin 2 net BT_LIFT"]} | 50 mA | 待确认（网络电压未映射） |
| SW3 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net BT_LIFT", "pin 2 net BT_LIFT"]} | 12 V | 待确认（网络电压未映射） |
| SW5 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net MCU_RST", "pin 2 net MCU_RST"]} | 50 mA | 待确认（网络电压未映射） |
| SW5 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net MCU_RST", "pin 2 net MCU_RST"]} | 12 V | 待确认（网络电压未映射） |
| SW6 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net MCU_BOOT", "pin 2 net MCU_BOOT"]} | 50 mA | 待确认（网络电压未映射） |
| SW6 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net MCU_BOOT", "pin 2 net MCU_BOOT"]} | 12 V | 待确认（网络电压未映射） |
| SW7 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net LTE_RST", "pin 2 net LTE_RST"]} | 50 mA | 待确认（网络电压未映射） |
| SW7 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net LTE_RST", "pin 2 net LTE_RST"]} | 12 V | 待确认（网络电压未映射） |
| SW8 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 1 net LTE_BOOT", "pin 2 net LTE_BOOT"]} | 50 mA | 待确认（网络电压未映射） |
| SW8 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 1 net LTE_BOOT", "pin 2 net LTE_BOOT"]} | 12 V | 待确认（网络电压未映射） |
| U1 | 耐压裕量 | {"pins": {"+5V": 5.0, "GND": 0.0}, "unmapped_nets": ["pin 4 net LCD_CS", "pin 5 net LCD_MOSI", "pin 6 net LCD_SCK", "pin 15 net $1N7", "pin 16 net RST", "pin 18 net LEDK"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| U3 | 耐压裕量 | {"pins": {"+3.9V": 3.9, "GND": 0.0}, "unmapped_nets": ["pin 7 net $1N167", "pin 11 net USIM0_DATA", "pin 12 net USIM0_RESET", "pin 13 net USIM0_CLK", "pin 14 net USIM0_PWR", "pin 15 net LTE_RST", "pin 17 net MCU_TX", "pin 18 net MCU_RX", "pin 35 net LET_ANT", "pin 59 net 4G_USB_D+", "pin 60 net 4G_USB_D-", "pin 82 net LTE_BOOT"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| U4 | 耐压裕量 | {"pins": {"+5V": 5.0, "GND": 0.0}, "unmapped_nets": ["pin 2 net $1N19", "pin 4 net $1N17", "pin 5 net $1N22", "pin 6 net $1N20"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| U5 | 耐压裕量 | {"pins": {"3.3V": 3.3, "GND": 0.0}, "unmapped_nets": ["pin 2 net MCU_RST", "pin 3 net LCD_SCK", "pin 4 net SPK+", "pin 5 net LCD_MOSI", "pin 6 net LCD_CS", "pin 7 net $1N88", "pin 8 net MCU_BOOT", "pin 11 net MCU_RX", "pin 12 net MCU_TX", "pin 13 net MCU_USB_D-", "pin 14 net MCU_USB_D+", "pin 15 net BLK", "pin 16 net BT_RIGHT", "pin 17 net BT_MID", "pin 18 net BT_LIFT"]} | 3.6 V | 待确认（网络电压未映射） |
| U6 | 耐压裕量 | {"pins": {"+5V": 5.0, "GND": 0.0}, "unmapped_nets": ["pin 1 net USB5V", "pin 2 net $1N36", "pin 3 net $1N34", "pin 4 net $1N33", "pin 5 net $1N37", "pin 6 net $1N35", "pin 7 net $1N44"]} | 缺失 | 待确认（缺少最大额定电压属性） |
| USB1 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 2 net USB5V", "pin 4 net $1N65", "pin 5 net MCU_USB_D-", "pin 6 net MCU_USB_D+", "pin 7 net MCU_USB_D-", "pin 8 net MCU_USB_D+", "pin 10 net $1N67", "pin 11 net USB5V"]} | 3 A | 待确认（网络电压未映射） |
| USB1 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net USB5V", "pin 4 net $1N65", "pin 5 net MCU_USB_D-", "pin 6 net MCU_USB_D+", "pin 7 net MCU_USB_D-", "pin 8 net MCU_USB_D+", "pin 10 net $1N67", "pin 11 net USB5V"]} | 5 V | 待确认（网络电压未映射） |
| USB2 | 电流裕量 | {"current_estimate_a": null, "pins": {"GND": 0.0}, "resistance_ohm": null, "unmapped_nets": ["pin 2 net USB5V", "pin 4 net $1N138", "pin 5 net 4G_USB_D-", "pin 6 net 4G_USB_D+", "pin 7 net 4G_USB_D-", "pin 8 net 4G_USB_D+", "pin 10 net $1N140", "pin 11 net USB5V"]} | 3 A | 待确认（网络电压未映射） |
| USB2 | 耐压裕量 | {"pins": {"GND": 0.0}, "unmapped_nets": ["pin 2 net USB5V", "pin 4 net $1N138", "pin 5 net 4G_USB_D-", "pin 6 net 4G_USB_D+", "pin 7 net 4G_USB_D-", "pin 8 net 4G_USB_D+", "pin 10 net $1N140", "pin 11 net USB5V"]} | 5 V | 待确认（网络电压未映射） |

## 违规 / 临界项

无。

## 无法判定原因

| 原因 | 数量 | 涉及位号 | 处理建议 |
| --- | --- | --- | --- |
| 网络电压未映射 | 69 | BUZZER1、C12、C3、C4、C5、C6、C7、C8… | 用 `--rail NET=VOLT` 或配置 `rails` 映射网络；`$1Nx` 自动网络名需按原理图确定电压上限。 |
| 缺少最大额定电压属性 | 14 | 1、2、3、4、B+1、B-1、CARD1、L1… | 补充器件耐压属性，或用 host LLM 从手册抽取 voltage_max_v。 |

### 未映射网络（含自动网络名）

| 网络 | 出现次数 | 涉及位号 |
| --- | --- | --- |
| `$1N138` | 4 | R14、USB2 |
| `$1N140` | 4 | R13、USB2 |
| `$1N167` | 3 | R17、U3 |
| `$1N17` | 6 | C3、R3、R4、U4 |
| `$1N19` | 4 | C4、L1、U4 |
| `$1N20` | 2 | C4、U4 |
| `$1N22` | 3 | R2、U4 |
| `$1N32` | 6 | PW1、R7 |
| `$1N33` | 5 | 1、2、3、4、U6 |
| `$1N34` | 3 | 3、4、U6 |
| `$1N35` | 4 | C7、R6、U6 |
| `$1N36` | 3 | 1、2、U6 |
| `$1N37` | 3 | R7、U6 |
| `$1N44` | 3 | L2、U6 |
| `$1N45` | 3 | C6、R5 |
| `$1N65` | 4 | R12、USB1 |
| `$1N67` | 4 | R11、USB1 |
| `$1N7` | 3 | R1、U1 |
| `$1N88` | 3 | R8、U5 |
| `4G_USB_D+` | 5 | U3、USB2 |
| `4G_USB_D-` | 5 | U3、USB2 |
| `BLK` | 5 | Q1、R18、U5 |
| `BT_LIFT` | 7 | R16、SW3、U5 |
| `BT_MID` | 7 | R15、SW2、U5 |
| `BT_RIGHT` | 7 | R9、SW1、U5 |
| `LCD_CS` | 2 | U1、U5 |
| `LCD_MOSI` | 2 | U1、U5 |
| `LCD_SCK` | 2 | U1、U5 |
| `LEDK` | 3 | Q1、U1 |
| `LET_ANT` | 2 | RF1、U3 |
| `LTE_BOOT` | 5 | SW8、U3 |
| `LTE_RST` | 5 | SW7、U3 |
| `MCU_BOOT` | 5 | SW6、U5 |
| `MCU_RST` | 8 | C12、R10、SW5、U5 |
| `MCU_RX` | 2 | U3、U5 |
| `MCU_TX` | 2 | U3、U5 |
| `MCU_USB_D+` | 5 | U5、USB1 |
| `MCU_USB_D-` | 5 | U5、USB1 |
| `RST` | 1 | U1 |
| `SPK+` | 2 | BUZZER1、U5 |
| `USB5V` | 12 | C5、R5、U6、USB1、USB2 |
| `USIM0_CLK` | 2 | CARD1、U3 |
| `USIM0_DATA` | 2 | CARD1、U3 |
| `USIM0_PWR` | 2 | CARD1、U3 |
| `USIM0_RESET` | 2 | CARD1、U3 |
| `VBAT` | 6 | B+1、C8、L2、R6 |

`$1Nx` 是 EDA 自动生成的网络名，无法从名称推断电压。请按原理图确定该节点的电压上限，再用 `--rail '$1N17=3.9'` 或配置 `rails` 映射；不要猜测。

## 待人工确认

以下项目缺少字段或无法确定施加电压，未静默放过：

| 位号 | 器件 | 检查项 | 实测/推断 | 限额 | 裕量 | 级别 | 依据 | 建议 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 19-217/GHC-YR1S2/6T | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| 2 | 19-217/GHC-YR1S2/6T | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| 3 | 19-217/GHC-YR1S2/6T | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| 4 | 19-217/GHC-YR1S2/6T | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| B+1 | 49fe0734e4cba70c | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| B-1 | 49fe0734e4cba70c | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| BUZZER1 | 2.7kHz QMB-09B-03 | 耐压裕量 | 无法判定 | 5 V | — | 待确认 | pin 1 net SPK+ 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| C12 | 100nF CL21B104KCFNNNE | 耐压裕量 | 无法判定 | 100 V | — | 待确认 | pin 2 net MCU_RST 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| C3 | 1nF CL21B102KBCNNNC | 耐压裕量 | 无法判定 | 50 V | — | 待确认 | pin 1 net $1N17 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| C4 | 100nF CL21B104KCFNNNE | 耐压裕量 | 无法判定 | 100 V | — | 待确认 | pin 1 net $1N20；pin 2 net $1N19 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| C5 | 10uF CL21A106KAYNNNE | 耐压裕量 | 无法判定 | 25 V | — | 待确认 | pin 1 net USB5V 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| C6 | 10uF CL21A106KAYNNNE | 耐压裕量 | 无法判定 | 25 V | — | 待确认 | pin 1 net $1N45 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| C7 | 22uF CL21A226MAQNNNE | 耐压裕量 | 无法判定 | 25 V | — | 待确认 | pin 1 net $1N35 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| C8 | 22uF CL21A226MAQNNNE | 耐压裕量 | 无法判定 | 25 V | — | 待确认 | pin 1 net VBAT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| CARD1 | SMN-303 | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| L1 | 4.7uH FXL0420-4R7-M | 电流裕量 | 无法判定 | 2.8 A | — | 待确认 | pin 1 net $1N19 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| L1 | 4.7uH FXL0420-4R7-M | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| L2 | 1uH FXL0420-1R0-M | 电流裕量 | 无法判定 | 6 A | — | 待确认 | pin 1 net $1N44；pin 2 net VBAT 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| L2 | 1uH FXL0420-1R0-M | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| PW1 | TS665CJ | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net $1N32；pin 2 net $1N32 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| PW1 | TS665CJ | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net $1N32；pin 2 net $1N32 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| Q1 | AO3400A | 电流裕量 | 无法判定 | 5.8 A | — | 待确认 | pin 1 net BLK；pin 3 net LEDK 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| Q1 | AO3400A | 耐压裕量 | 无法判定 | 30 V | — | 待确认 | pin 1 net BLK；pin 3 net LEDK 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R1 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N7 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R1 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N7 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R10 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net MCU_RST 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R10 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net MCU_RST 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R11 | 5.1kΩ 0805W8F5101T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N67 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R11 | 5.1kΩ 0805W8F5101T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N67 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R12 | 5.1kΩ 0805W8F5101T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N65 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R12 | 5.1kΩ 0805W8F5101T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N65 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R13 | 5.1kΩ 0805W8F5101T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N140 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R13 | 5.1kΩ 0805W8F5101T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N140 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R14 | 5.1kΩ 0805W8F5101T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N138 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R14 | 5.1kΩ 0805W8F5101T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N138 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R15 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net BT_MID 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R15 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net BT_MID 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R16 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net BT_LIFT 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R16 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net BT_LIFT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R17 | 4.7kΩ FRC0805J472 TS | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net $1N167 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R17 | 4.7kΩ FRC0805J472 TS | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net $1N167 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R18 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net BLK 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R18 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net BLK 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R2 | 100kΩ 0805W8F1003T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N22 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R2 | 100kΩ 0805W8F1003T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N22 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R3 | 20kΩ 0805W8F2002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N17 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R3 | 20kΩ 0805W8F2002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N17 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R4 | 82kΩ 0805W8F8202T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net $1N17 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R4 | 82kΩ 0805W8F8202T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net $1N17 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R5 | 2Ω 0805W8F200KT5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net USB5V；pin 2 net $1N45 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R5 | 2Ω 0805W8F200KT5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net USB5V；pin 2 net $1N45 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R6 | 500mΩ 0805W8F500LT5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net VBAT；pin 2 net $1N35 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R6 | 500mΩ 0805W8F500LT5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net VBAT；pin 2 net $1N35 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R7 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net $1N37；pin 2 net $1N32 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R7 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net $1N37；pin 2 net $1N32 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R8 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 2 net $1N88 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R8 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 2 net $1N88 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| R9 | 10kΩ 0805W8F1002T5E | 功率裕量 | 无法判定 | 125 mW | — | 待确认 | pin 1 net BT_RIGHT 未配置 rail 电压 | 补充网络电压映射或电阻值后复核。 |
| R9 | 10kΩ 0805W8F1002T5E | 耐压裕量 | 无法判定 | 150 V | — | 待确认 | pin 1 net BT_RIGHT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| RF1 | BWIPX-1-001E | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| SW1 | KH-6X6X9H-TJ | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net BT_RIGHT；pin 2 net BT_RIGHT 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| SW1 | KH-6X6X9H-TJ | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net BT_RIGHT；pin 2 net BT_RIGHT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| SW2 | KH-6X6X9H-TJ | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net BT_MID；pin 2 net BT_MID 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| SW2 | KH-6X6X9H-TJ | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net BT_MID；pin 2 net BT_MID 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| SW3 | KH-6X6X9H-TJ | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net BT_LIFT；pin 2 net BT_LIFT 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| SW3 | KH-6X6X9H-TJ | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net BT_LIFT；pin 2 net BT_LIFT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| SW5 | TS3425BA | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net MCU_RST；pin 2 net MCU_RST 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| SW5 | TS3425BA | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net MCU_RST；pin 2 net MCU_RST 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| SW6 | TS3425BA | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net MCU_BOOT；pin 2 net MCU_BOOT 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| SW6 | TS3425BA | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net MCU_BOOT；pin 2 net MCU_BOOT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| SW7 | TS3425BA | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net LTE_RST；pin 2 net LTE_RST 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| SW7 | TS3425BA | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net LTE_RST；pin 2 net LTE_RST 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| SW8 | TS3425BA | 电流裕量 | 无法判定 | 50 mA | — | 待确认 | pin 1 net LTE_BOOT；pin 2 net LTE_BOOT 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| SW8 | TS3425BA | 耐压裕量 | 无法判定 | 12 V | — | 待确认 | pin 1 net LTE_BOOT；pin 2 net LTE_BOOT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| U1 | eceea6fd129e195e | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| U3 | ML307C-DC-CN | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| U4 | JW5359MSOTB#TR | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| U5 | 2.4GHz ESP32-C3-WROOM-02-N4 | 耐压裕量 | 无法判定 | 3.6 V | — | 待确认 | pin 2 net MCU_RST；pin 3 net LCD_SCK；pin 4 net SPK+；pin 5 net LCD_MOSI；pin 6 net LCD_CS；pin 7 net $1N88；pin 8 net MCU_BOOT；pin 11 net MCU_RX；pin 12 net MCU_TX；pin 13 net MCU_USB_D-；pin 14 net MCU_USB_D+；pin 15 net BLK；pin 16 net BT_RIGHT；pin 17 net BT_MID；pin 18 net BT_LIFT 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| U6 | IP5306 | 耐压裕量 | 未知 | 缺失 | — | 待确认 | 器件缺少最大额定电压属性，无法计算耐压裕量。 | 补充器件耐压属性，或提供手册文本由 LLM 抽取后复核。 |
| USB1 | TYPE-C 16PIN 2MD(073) | 电流裕量 | 无法判定 | 3 A | — | 待确认 | pin 2 net USB5V；pin 4 net $1N65；pin 5 net MCU_USB_D-；pin 6 net MCU_USB_D+；pin 7 net MCU_USB_D-；pin 8 net MCU_USB_D+；pin 10 net $1N67；pin 11 net USB5V 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| USB1 | TYPE-C 16PIN 2MD(073) | 耐压裕量 | 无法判定 | 5 V | — | 待确认 | pin 2 net USB5V；pin 4 net $1N65；pin 5 net MCU_USB_D-；pin 6 net MCU_USB_D+；pin 7 net MCU_USB_D-；pin 8 net MCU_USB_D+；pin 10 net $1N67；pin 11 net USB5V 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |
| USB2 | TYPE-C 16PIN 2MD(073) | 电流裕量 | 无法判定 | 3 A | — | 待确认 | pin 2 net USB5V；pin 4 net $1N138；pin 5 net 4G_USB_D-；pin 6 net 4G_USB_D+；pin 7 net 4G_USB_D-；pin 8 net 4G_USB_D+；pin 10 net $1N140；pin 11 net USB5V 未配置 rail 电压 | 提供该器件的工作电流估算（config current_estimates）或补充电阻值后复核。 |
| USB2 | TYPE-C 16PIN 2MD(073) | 耐压裕量 | 无法判定 | 5 V | — | 待确认 | pin 2 net USB5V；pin 4 net $1N138；pin 5 net 4G_USB_D-；pin 6 net 4G_USB_D+；pin 7 net 4G_USB_D-；pin 8 net 4G_USB_D+；pin 10 net $1N140；pin 11 net USB5V 未配置 rail 电压 | 补充网络电压映射或器件引脚连接信息后复核。 |

## 通过项

| 位号 | 器件 | 检查项 | 实测/推断 | 限额 | 裕量 | 级别 | 依据 | 建议 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 22uF CGA0805X5R226M350MT | 耐压裕量 | 5 V | 35 V | 14.3% | 通过 | 施加电压 5 V / 额定 35 V = 14.3%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C10 | 22uF CL21A226MAQNNNE | 耐压裕量 | 5 V | 25 V | 20.0% | 通过 | 施加电压 5 V / 额定 25 V = 20.0%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C11 | 22uF CL21A226MAQNNNE | 耐压裕量 | 5 V | 25 V | 20.0% | 通过 | 施加电压 5 V / 额定 25 V = 20.0%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C13 | 100nF CL21B104KCFNNNE | 耐压裕量 | 3.9 V | 100 V | 3.9% | 通过 | 施加电压 3.9 V / 额定 100 V = 3.9%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C14 | 10uF CL21A106KAYNNNE | 耐压裕量 | 3.3 V | 25 V | 13.2% | 通过 | 施加电压 3.3 V / 额定 25 V = 13.2%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C15 | 10uF CL21A106KAYNNNE | 耐压裕量 | 5 V | 25 V | 20.0% | 通过 | 施加电压 5 V / 额定 25 V = 20.0%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C16 | 100nF FCC0805B104K500DT | 耐压裕量 | 5 V | 50 V | 10.0% | 通过 | 施加电压 5 V / 额定 50 V = 10.0%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C17 | 100nF FCC0805B104K500DT | 耐压裕量 | 3.3 V | 50 V | 6.6% | 通过 | 施加电压 3.3 V / 额定 50 V = 6.6%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C18 | 100nF CL21B104KCFNNNE | 耐压裕量 | 3.3 V | 100 V | 3.3% | 通过 | 施加电压 3.3 V / 额定 100 V = 3.3%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C2 | 22uF CGA0805X5R226M350MT | 耐压裕量 | 3.9 V | 35 V | 11.1% | 通过 | 施加电压 3.9 V / 额定 35 V = 11.1%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| C9 | 22uF CL21A226MAQNNNE | 耐压裕量 | 5 V | 25 V | 20.0% | 通过 | 施加电压 5 V / 额定 25 V = 20.0%，阈值 80% | 无需整改；建议在高温或批次波动场景下复核降额。 |
| U2 | ME6217C33M5G | 耐压裕量 | 5 V | 6.5 V | 76.9% | 通过 | 施加电压 5 V / 额定 6.5 V = 76.9%，工作电压上限，超出 100% 才判违规 | 无需整改；建议在高温或批次波动场景下复核降额。 |

## 说明与限制

- 网络电压来自 `rails` 显式映射、`--rail` 或网络名解析（如 `VCC_5V`、`+3.9V`）；未映射网络按“无法判定”处理。
- 器件限额按器件类型从不同属性名读取（电容 `Voltage Rating`、电阻 `Overload Voltage (Max)`、MOSFET `Vdss`、电感 `Rated Current` 等）。
- 绝对最大值按 80% 降额；`Voltage - Supply` 等工作上限只检查是否超出 100%，避免把 3.3V 供电的 3.6V 上限误报为临界。
- 功率按 `P = U²/R` 估算，仅对可解析阻值的电阻执行；电流按 `I = U/R` 或 `current_estimates` 估算。
- 网表/BOM 由 lceda-pro headless 导出；导出仅对已打开并激活的页面有效。
- 本报告是规则计算结果，不替代器件手册与工程评审；待确认项必须人工复核。
