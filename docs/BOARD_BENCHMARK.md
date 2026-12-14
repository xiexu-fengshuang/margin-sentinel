# 四个公开工程的实机复验

2026-12-15（北京时间），Windows、Python 3.12.10、JLCEDA Pro 4.1.128.eafc08c8，裕量哨兵 0.9.0。测试分别验证工程导出、图纸定位和补录后的规则计算。见[原始汇总](board-benchmark.json)、[执行脚本](../scripts/benchmark_boards.py)和[汇总一致性测试](../tests/test_board_workflows.py)。

## 1　能否找到正确的器件

| 公开工程 | 原理图页 / SVG 预览 | 器件 / 可定位位号 | 图纸符号 | 分单元器件 | 实机选中回读 | 首次扫描 | 离线复算中位数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RA6E2 · 地奇星RA6E2 | 1 / 1 | 35 / 35 | 38 | 1 | 2 / 2 | 23.391 s | 0.014 s |
| X86-PC | 35 / 35 | 1,066 / 1,066 | 1,100 | 4 | 2 / 2 | 101.708 s | 0.494 s |
| H610 | 34 / 34 | 1,060 / 1,060 | 1,094 | 4 | 2 / 2 | 111.918 s | 0.502 s |
| EDA-Pager | 1 / 1 | 64 / 64 | 64 | 0 | 2 / 2 | 12.043 s | 0.027 s |
| 合计 | 71 / 71 | 2,225 / 2,225 | 2,296 | 9 | 8 / 8 | | |

每个工程都从副本导出网表、BOM、图纸和坐标。一个器件可能有多个分单元符号。脚本检查位号数量、预览数量、全部符号坐标是否落在对应 SVG 范围内，并拒绝带有扫描警告的结果。再打开新副本，每板实机抽查两个位置，优先覆盖分单元及较远图页，核对当前文档、选中对象与视口。**8 次抽样验证不代表逐个操作了 2,296 个符号**。图纸覆盖率也不能用来代表电气判断的准确率。

首次扫描计时包含打开工程副本、导出、图纸处理、规则计算与报告生成，不含下载、源格式转换与之后的定位抽查。复算读取已有 JSON 快照，检查摘要、应用电压输入、重算并写出报告，不重新导出或调用模型。每板复算三次，三次报告数据摘要相同。硬件、缓存状态和工作负载会影响时间，两个栏目测量不同任务。

## 2　缺资料时能判断多少

| 公开工程 | 检查数 | 通过 / 临界 / 违规 | 初始待确认 | 仅用于复现实验的电压假设 | 补录后待确认 | 转为可判断 |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| RA6E2 | 44 | 9 / 0 / 0 | 35 | `USB_VBUS=5` | 34 | 1 |
| X86-PC | 1,537 | 0 / 0 / 0 | 1,537 | `+VCCCORE=1` | 1,490 | 47 |
| H610 | 1,534 | 0 / 0 / 0 | 1,534 | `+VCCCORE=1` | 1,485 | 49 |
| EDA-Pager | 95 | 42 / 1 / 0 | 52 | `+5V=5.2` | 50 | 2 |
| 合计 | 3,210 | 51 / 1 / 0 | 3,158 | | 3,059 | 99 |

前三板使用默认配置，EDA-Pager 使用[已记录电压假设的配置](../configs/eda-pager.json)。实验只在各自快照上增加或覆盖表中一条电压，**未测量实物，也没有确认这就是原设计工作电压**。这 99 条在假设下均变为通过，没有新增违规。原始工程没有改动。要把这些判断用于设计评审，必须先确认供电、负载、工作模式与限值。

初次扫描的 3,158 条待确认中，2,415 条首先缺网络电压，161 条仅有过载电压，355 条缺耐压额定值，107 条缺可用电流应力。余下涉及零欧姆器件、零电位差、阻值或功率缺失、多电源域等。这里按程序报告的主要原因计数。补上一条输入后，同一检查可能显露另一个缺项。参见[怎样补电压](RECHECK.md)和[怎样核实连续工作限值](WORKING_LIMITS.md)。所有无法判断的项目仍计入待确认。

### 同一份网表，补入手册记录有何变化

本轮用相同的导出网表、BOM 和配置分别运行两套料号库。对照组由 `scripts/benchmark_boards.py` 的 `EARLIER` 明确列出 6 条记录。另一组包含新增的 [27 条完整型号及阻值受约束的记录](WORKING_LIMITS.md)。相同位号的检查按内部标识逐项对比。统计为加入表中电压实验之前的结果。[如何读懂反算阈值](TRIAGE.md)

| 工程 | 仅有过载值，原库 → 新库 | 有限值但仍缺电压 | 可反算的检查，原库 → 新库 | 当前可反算的网络对 |
| --- | ---: | ---: | ---: | ---: |
| RA6E2 | 8 → 2 | 6 | 23 → 29 | 16 |
| X86-PC | 420 → 109 | 311 | 794 → 1,105 | 571 |
| H610 | 396 → 50 | 346 | 837 → 1,183 | 602 |
| EDA-Pager | 0 → 0 | 0 | 54 → 54 | 27 |
| 合计 | 824 → 161 | 663 | 1,708 → 2,371 | 1,216 |

这 663 项只改变了待确认原因。它们都有可追溯的电压限值，却没有已知的实际压差。新增资料没有增加通过数。每板记录的 `ratings_comparison.next_reason` 可核对后续缺项，`cache_sha256` 用于检查本次料号库内容。未反算的 839 项中包含不能用两端电阻或电容模型表示的检查。

## 3　如何复现

先在本地安装支持 CLI 的专业版。以下为仓库根目录下的 PowerShell 命令。把两个环境变量改成自己的可执行文件和客户端允许访问的已有工程目录。程序会在该目录下创建临时子目录，测试结束后回收自己的副本并关闭自己的会话。

```powershell
$env:MARGIN_EDA_BINARY = 'D:\EDA\lceda-pro.exe'
$env:MARGIN_EDA_WORK_ROOT = "$HOME\Documents\LCEDA-Pro\projects"
python -m margin_sentinel.cli doctor --probe
git clone --filter=blob:none --sparse https://github.com/easyeda/easyeda-viewer.git real-cases/downloads/easyeda-viewer
git -C real-cases/downloads/easyeda-viewer sparse-checkout set samples/RA6E2-eprj3 samples/X86-PC-eprj3 samples/H610-eprj3
git -C real-cases/downloads/easyeda-viewer checkout --detach 6afb7258e8e46bd636240e8113a48a883f9488f8
python scripts/benchmark_boards.py --work-root "$env:MARGIN_EDA_WORK_ROOT" --output demo/out/three-boards.json
```

- 使用 [EasyEDA Viewer 样例固定提交](https://github.com/easyeda/easyeda-viewer/tree/6afb7258e8e46bd636240e8113a48a883f9488f8/samples)。已有检出时跳过克隆步骤。脚本检查提交与样例目录的 Git 状态。只测一板可加 `--case X86-PC`。RA6E2 由脚本显式指定板名。
- 第四板来自 [EDA-Pager 寻呼机](https://oshwhub.com/course-examples/eda-pager)，作者 JasonYANG170。[附件来源与许可](REAL_CASE.md#1-来源与许可)。将[原始附件](https://image.lceda.cn/oshwhub/project/attachments/767338361df04355b444ff52186ffc18.zip)保存为 `real-cases/downloads/eda-pager.zip`。执行下方命令可一次完成四板复测。脚本核对附件 SHA-256，仅提取目标工程内容并在临时目录转换。若使用 `--pager` 传入自己的已转换目录，结果不包含原附件的校验声明。

```powershell
python scripts/benchmark_boards.py --work-root "$env:MARGIN_EDA_WORK_ROOT" --pager-archive real-cases/downloads/eda-pager.zip --output demo/out/board-benchmark.json
```

原理图报告含完整图纸。仓库为本次测试发布统计、时间、输入与配置摘要，不附上游源工程、上游图纸、网表或完整交互报告。CI 无编辑器时只核对已有汇总与离线逻辑。需要验证实时导出时请运行上面的命令。
