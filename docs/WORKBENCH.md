# 本机审查台

想用自己的网表复核电压、功率和电流，可以从这里开始。需要 Python 3.10 或更高版本。工作台复用 `scan`、`recheck` 和 `triage`，不需要安装额外的 Python 包，也不调用在线模型。[Agent 与模型实测](AGENT_SESSION.md)可单独复验。

## 一分钟试用

下载仓库 ZIP 并完整解压。在 Windows 上双击根目录的 `workbench.cmd`。也可以在根目录运行下方命令。

```shell
python -m margin_sentinel.cli workbench
```

可以先用右侧「元件 / 电路图」切换实物外观示意与局部电路。点「用样例试一次」开始。这是一份[合成网表](../margin_sentinel/workbench.enet)。R1 已取 10 kΩ 下偏 5% 的 9.5 kΩ。按顺序点 48 V、49 V、52 V，每次只改变 BUS。以下结果假设其余电压仍留空。

| 工况 | 违规 | 临界 | 待确认 | 通过 | 可以核实的变化 |
| --- | ---: | ---: | ---: | ---: | --- |
| 初审 | 0 | 0 | 7 | 0 | GND 按 0 V 处理，+3V3 的建议尚未采用 |
| 48 V | 0 | 3 | 3 | 1 | R1 功率占用约 97.0% |
| 49 V | 1 | 2 | 3 | 1 | R1 功率占用约 101.1%，中点须满足 24 V < MID < 25 V |
| 52 V | 2 | 1 | 3 | 1 | C1 也越限。C3、C4 各自仍缺电压，但至少有一只会越限 |

最后一行的两只 25 V 串联电容要求 MID 同时大于 27 V 且小于 25 V。两项必要条件无法同时成立。即使能确定存在冲突，也没有依据给其中某一只下结论，工具保留两项待确认。点击「压差与缺项」可以查阅对应的约束路径。

## 快速核对

- 点顶部「违规」「临界」「待确认」或「通过」筛选检查明细。图形和文字同时标示等级。点「清除筛选」恢复全部检查。
- 在工作台或交互报告中按 `/` 跳到搜索框，光标在搜索框时按 `Esc` 还原列表。小屏幕上可在「核对电压」和「检查明细」之间跳转。
- 在交互报告的工况矩阵中选择一个数值，用方向键逐格查看依据。上方「临界」数字统计最坏工况为临界的项，筛选框里的「有临界」包含在其他工况下越限的项。

## 导入工作文件

| 已有材料 | 使用方式 |
| --- | --- |
| 嘉立创 EDA 的 JSON 网表 | 选择一个 UTF-8 编码的 `.enet`，也可拖入页面。可附带同一版本的 BOM 和配置 JSON，每个文件上限 16 MiB |
| Windows 本地网表 | 将 `.enet` 文件拖到 `workbench.cmd` 上，或者按下方命令同时传入 BOM |
| 嘉立创 EDA 专业版工程 | 在安装了支持 CLI 的 4.x 客户端的电脑上，将完整的 `.eprj3` 工程目录拖到启动脚本上。工程内的同名元数据文件也可以拖入，须保留配套目录 |
| 多板工程 | 通过命令行加 `--board` 和准确板名。使用带空格的路径或板名时请加引号 |

```shell
python -m margin_sentinel.cli workbench examples/offline/demo.enet --bom examples/offline/demo_bom.csv
```

试一下 `VIN_48V`。初审中 8 项待确认。网名暗示 48 V，但 R1 的 1 kΩ 与 100 mW 限值要求压差小于 10 V。工作台会在补录前给出提示。核对后，逐一填入 `VIN_48V=48`、`VCC_5V=5`、`VIN_40V=40`，再点「按已填电压复算」，预期 2 项违规、1 项临界、2 项待确认、3 项通过。每个数值都是本例的假设。

BOM 需含 `Designator` 列，使用制表符分隔。程序会拒绝无匹配位号的 BOM。重名位号可能出现在不同版本的工程中，仍须核对导出来源。重复的 JSON 字段会被拒绝。

配置支持 `name`、`description`、`severity`、`checks`、`rails`、`part_ratings`、`current_estimates`、`capacitor_derating`、`pin_limits`、`topology`。可禁用料号缓存或保留默认缓存。工作台不接受自定义缓存路径、启用模型的配置或自定义正则表达式。需要这些选项时请在可信环境中使用 [CLI](../README.md)。

## 从工程副本回查图纸

下面的命令从自建工程读入一页原理图。嘉立创 EDA 专业版 4.1.128 已实测，旧版 3.2.175 不适用。如电脑装有多个客户端，可通过 `--eda-binary` 或环境变量 `MARGIN_EDA_BINARY` 指定 4.x 程序。

```shell
python -m margin_sentinel.cli workbench cases/marginal/MarginMarginal1205033104.eprj3
```

程序通过编辑器获取本地工程根目录，也可用 `--work-root` 或 `MARGIN_EDA_WORK_ROOT` 指定编辑器允许写入的已有目录。在临时副本上等待文档一致后导出网表、BOM、图页与坐标，随后关闭本次创建的会话并清理副本。工程路径只能在启动时提供，网页接口不接受任意本机路径。

1. 首次进入，5 项都缺电压。将 `VIN_40V` 填为 40 V，点击复算。C1 为 80%，临界。
2. 改为 52 V 再复算。展开 C1，点击「定位 C1 原理图」。C1 为 104%，违规。可切换整页和局部，分单元器件可以切换符号。预览缺失时只显示已有的图页和坐标。
3. 图上仍写着 VIN_40V。补录只改变工况假设，图纸保持导出时的样子。工程修改后，需要重新运行命令。

![在自建嘉立创 EDA 工程中定位到 C1，假设施加 52 V 时占用 104%](../demo/workbench-c1.png)

## 如何判断补录结果

- 未加载配置时，工作台仅按既有地网别名识别 0 V。带负电源的设计请核实 VSS 等参考电位。配置显式给出的电压优先，手工补录可覆盖初审值。清空补录和备注后复算可恢复该网的初审值。
- 初审关闭按网名自动取值，区别于 `scan` 的默认配置。每次复算从同一份初审快照重新计算全部已提交的补录。点击「只看变化」可按判定等级对照初审。补齐缺项也可能暴露新的违规。
- 建议来自电源网名、明确的器件输出属性或电源符号。分域候选要求匹配完整的电压标记和允许的域名，例如 `+3V3_DUAL`、`+5V_STBY` 和 `+VCC1P05_PROC`。不按数字片段猜测 `V12MOS`、`+VDD2_EDGECAP` 或控制信号 `+3V3_AUX_PGD`。`1.8V–5.5V` 是一个范围，无法据此选定输出值。来源冲突时保留不同证据，由你手填。
- 上下界只覆盖一部分可以反算的规则。单条建议超界时列出限制路径上的位号。没有提示也不能确认电压正确，多个单独可行的候选合在一起仍可能冲突。试算电压和备注不构成测量证明。
- 阈值和数值显示有舍入。等于绝对违规线的检查按违规处理。额外的推荐工作范围使用各自的闭区间。零压差等保守规则见[说明](../README.md)。

## 下载与复验

「交互报告」保存当前单文件 HTML。「下载复验包」保存初审报告、复算结果、压差清单、配置、输入备注和校验摘要。仅在补录后才有 `inputs.json` 与 `updated.study.*`。解压后可在安装了同版本裕量哨兵的环境中运行下方命令。

```shell
python -m margin_sentinel.cli recheck --report base.study.json --inputs inputs.json --out replay
```

把结果中的 `review_sha256` 与 `evidence.json` 对照。也可以在仓库根目录执行，替换两个输入文件路径。实际复验不需要再次启动 EDA 或连接模型。SHA-256 用于检查内容是否一致，不能证明材料来源。

服务只监听本机 127.0.0.1 的随机端口。可用 `--no-browser` 只打印本机链接。请勿分享链接。浏览器通过回环地址把选中的文件交给本机 Python，计算时会使用临时目录，正常完成后清理。下载的文件由你保留，包含网名、器件、输入假设、备注，工程模式还包含完整图页。请按设计资料管理。

点击「结束会话」或在启动终端按 Ctrl+C 退出。只关闭标签页时，服务会在 30 分钟未收到有效请求后退出。网页中尚未复算的修改不会自动保存。

## 四板交叉验证

[实测汇总](workbench-benchmark.json)由[实机脚本](../scripts/benchmark_workbench.py)和[浏览器脚本](../scripts/benchmark_workbench.cjs)共同生成。Windows、Python 3.12.10、嘉立创 EDA 4.1.128 和 Chrome 159。仅使用重新导出的公开工程网表与 BOM。工作台和参照扫描都从关闭网名自动取值、未加载项目电压配置的状态开始。与[四板原始基线](BOARD_BENCHMARK.md)的初始条件不同。

| 工程 | 图页 | 器件 | 初审待确认 | 单条假设后可判定 | 基础建议数 → 扩展建议数 | 假设采用时可判定项数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| RA6E2 | 1 | 35 | 44 | 1 | 2 → 2 | 9 → 9 |
| X86-PC | 35 | 1,066 | 1,537 | 47 | 0 → 8 | 0 → 46 |
| H610 | 34 | 1,060 | 1,534 | 49 | 1 → 9 | 0 → 44 |
| EDA-Pager | 1 | 64 | 95 | 6 | 3 → 3 | 11 → 11 |
| 合计 | 71 | 2,225 | 3,210 | 103 | 6 → 22 | 20 → 110 |

**浏览器与独立扫描**　每板在 Chrome 里选择真实导出文件，初审后补一条假设，分别为 USB_VBUS 5 V、+VCCCORE 1 V、+VCCCORE 1 V、+5V 5.2 V。逐页对比补录前后共 6,420 行的位号、规则、等级、应力、限值和占用率。全部与从网表重新运行的 CLI 一致。四份浏览器下载包全部按摘要验证并重算，完整报告相同。两条路径共享规则引擎，这项测试验证传输、界面与复算的一致性。

**候选电压对照**　脚本另外从相同初审独立试算两次。先假设采用所有无冲突的基础建议，再假设采用所有无冲突的扩展建议。可判定检查从 20 项增加到 110 项，仍有 3,100 项待确认。这两次试算都没有新增违规。没有实际测量，也没有验证网名候选的正确率。两块大板属于相近的电脑主板，不能推断其他板型上的收益。产品界面不会批量接受这些候选。表中两种实验相互独立，数量不能相加。

### 开发者复跑

[按四板复验说明准备固定提交与公开附件](BOARD_BENCHMARK.md)。将环境变量换成本机实际路径。首次安装测试依赖需要网络。使用工作台本身无需 Node.js。

```powershell
npm install --prefix demo/out/test-ui --ignore-scripts --no-audit --no-fund playwright-core@1.57.0
$env:NODE_PATH = (Resolve-Path demo/out/test-ui/node_modules).Path
$env:CHROME_PATH = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
node scripts/test_workbench_ui.cjs
$env:MARGIN_EDA_BINARY = 'D:\EDA\lceda-pro.exe'
$env:MARGIN_EDA_WORK_ROOT = "$HOME\Documents\LCEDA-Pro\projects"
node scripts/test_workbench_project.cjs
python scripts/benchmark_workbench.py --work-root "$env:MARGIN_EDA_WORK_ROOT" --output demo/out/workbench-benchmark.json
```

第一个浏览器测试只使用仓库样例。第二个测试核对 C1 的两次定位和源工程文件摘要。最后一个脚本只写出公开工程的汇总统计。

### 重录工作台动图

[README 的六步动图](../demo/workbench.gif)由 [录制脚本](../demo/record_workbench.cjs)在本机启动工作台并用 Chrome 操作内置练习生成。脚本核对初审待确认数、两次功率占用和中点冲突，再实际下载复验包。字幕和点击框在录制时叠加，画面停留时间按阅读需要设置。

沿用上面的 Node.js 和 Chrome 环境，准备好 FFmpeg 并把可执行文件路径写入环境变量 `FFMPEG`，或执行 `python -m pip install imageio-ffmpeg`。运行 `node demo/record_workbench.cjs` 会更新 `demo/workbench.gif`。中间帧保存在 `demo/out/bench-capture/`。
