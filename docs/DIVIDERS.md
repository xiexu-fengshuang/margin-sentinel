# USB_VBUS 真有 5 V 吗？

在 [RA6E2 公开工程](https://github.com/easyeda/easyeda-viewer/tree/6afb7258e8e46bd636240e8113a48a883f9488f8/samples/RA6E2-eprj3) 中，R2 从 +5V 接到 USB_VBUS，R5 再接地。芯片 U1 的 12 脚和接口 H2 的 12 脚也连到中点。仅凭网名把中点当成 5 V，会漏掉两只电阻和外接负载的影响。

**动手试一次。** 下载并打开[离线分压仿真台](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/divider-lab.html)。保持 5 V 输入，点「试加 100 kΩ 下拉」，标称中点从 3.333333 V 降到 3.030303 V。再点 Codex 第三次对这块板的探测，看看为什么 220 kΩ 差一点。展开底部可对照每个电阻的电流与功耗。

![220 kΩ 下拉时，最差角中点低于演示门槛 34.65 µV](../demo/divider-preview.png)

**这是局部、理想、稳态的直流模型。** 端点电压为试验假设，忽略芯片和接口输入电流，电容直流开路。下拉只接中点与低电位端。没有测量实物，也没有模拟芯片内部、偏置电流、闭环调节、启动、瞬态、温升和寄生参数。FB 连接尤其需要核实反馈环路。模型结果不写回审查报告，无法据此判整板通过或失败。

## 从工程中筛出了什么

2026-12-30 在 Windows 的 JLCEDA Pro 4.1.128.eafc08c8 上重新导出四个工程。采用默认配置，保留每条支路端点、阻值、公差、中点外接引脚和电容。工程的完整检查共 3,210 项。本次分析聚焦四个局部节点。

| 公开工程 | 图页 | 候选 / 无其他非电容引脚 | 中点 | 上臂 / 下臂 | 另接引脚 | 输入假设 | 标称空载 |
| --- | ---: | ---: | --- | --- | --- | ---: | ---: |
| RA6E2 | 1 | 1 / 0 | USB_VBUS | R2 15 kΩ / R5 30 kΩ | H2.12、U1.12 P407 | 5 V | 3.333333 V |
| EDA-Pager | 1 | 1 / 0 | `$1N17` | R4 82 kΩ / R3 20 kΩ | U4.4 FB | 3.9 V | 0.764706 V |
| H610 | 34 | 83 / 11 | `$34N886` | PR18 4.53 kΩ / MR3 1 kΩ | U16.6 FB | 3.3 V | 0.596745 V |
| X86-PC | 35 | 66 / 11 | `$35N58` | R375 3.65 kΩ / R374 10 kΩ | U12.4 FB | 1.05 V | 0.769231 V |

[候选筛选](../margin_sentinel/dividers.py)要求中点恰连两只可识别的正阻值双端电阻，位号和外端分别不同，外端均连接。额外电阻、零欧电阻或阻值不明会阻止入选。可确认的两脚电容单列，余下外部引脚最多两个。151 个候选中有 22 个没有其他非电容引脚。数量只表示符合拓扑条件，不能据此确定设计意图。选择表中四组位号时特意保留了外接引脚。EDA-Pager 的 C3 和 H610 的 TC4 均跨接上臂。

[早前的补录实验](BOARD_BENCHMARK.md)用 USB_VBUS=5 验证缺项是否可复算，[寻呼机配置](../configs/eda-pager.json)给 `$1N17` 设过 3.9 V。这些输入都没有实测依据。这里把供电端与分压中点分开，保留原实验和本次结果供比对。公开资料来自 [EasyEDA Viewer 三个样例](https://github.com/easyeda/easyeda-viewer/tree/6afb7258e8e46bd636240e8113a48a883f9488f8/samples)和 [JasonYANG170 的 EDA-Pager](https://oshwhub.com/course-examples/eda-pager)。[复验输入](divider-boards.json)仅收录所需的局部参数和统计。详见[附件来源](REAL_CASE.md)。

## 模型怎样选择下一次试验

为演示搜索而设定一条门槛，每个公差角的中点电压至少为标称空载的 **95%**。门槛与候选负载由本项目给定，没有引用器件工作规格。候选为 10、18、22、27、47、100、220、270、330、390、470、1,000 kΩ。

[任务脚本](../scripts/divider_agent.py)只提供四个公开样例名、候选集合、单调性、目标、18 次预算和单个只读工具 `probe_load`。工具每次接受一个板名和一个阻值，返回这组假设的最低电压、目标和是否达到。没有预填调用次序或答案。模型无需读取工程文件，也不能经由工具选择文件、执行命令或改写设计。

| 板名 | Codex 在本板选择的探测顺序（kΩ） | 未达档 | 连续下限约 | 最低达标候选 |
| --- | --- | ---: | ---: | ---: |
| RA6E2 | 100 → 330 → 220 → 270 | 220 | 220.055 | 270 |
| EDA-Pager | 100 → 330 → 470 → 390 | 390 | 446.246 | 470 |
| H610 | 100 → 22 → 27 | 22 | 22.930 | 27 |
| X86-PC | 100 → 22 → 47 | 47 | 57.183 | 100 |

实际全局次序见 [14 次调用和答案](divider-agent.json)。记录为本次 Codex CLI 请求 `gpt-6.2-sol` 的结构化结果。验收要求逐条重放 MCP 响应，四个选择及各自相邻失败档都必须实际试过。另行穷举 48 个候选，核对四个最低达标档。这一任务单调且样本有限，常规二分搜索也适用，单次成功不能推断其他电路的准确率。

### 为什么 220 kΩ 仍然不够

RA6E2 上臂 +1%、下臂 −1% 时，中点最低。此时 R2 = 15,150 Ω，R5 = 29,700 Ω。理想电源固定时，达到门槛 T 可供下拉的电流为

```text
I = (V高 − T) / R上 − (T − V低) / R下
R下拉最小 = (T − V低) / I     当 I > 0
```

若 I = 0，只有空载可达标。若 I < 0，空载也不足。反算用十进制输入的有理数比较边界。在本例中连续下限约 220,055.21 Ω。220 kΩ 下拉时的 3.166632015 V 与目标 3.166666667 V 都会显示为 3.167 V，实际仍差 **34.65 µV**。这只是模型中的差值，无法说明真实测量具有这样的精度。

## 独立仿真如何核验

[网表](../demo/dividers.cir)包含 4 条支路 ×（空载 + 12 个下拉档）×（标称 + 4 个公差角）= **260 个独立工况**。两臂均为 ±1%，下拉按给定值固定。顺序为上表板名、先空载再按候选递增、每档标称及 −/−、−/+、+/−、+/+。首个工况从 0 编号。仅数值进入固定拓扑，原网名和器件名不拼接进仿真指令。

用 ngspice 47 执行直流工作点分析，分别读取节点电压和上下臂各自的电流、功耗。[仿真输出](divider-spice.json)共 1,300 个读数。与独立解析计算相比，电压、电流和功耗的最大绝对差分别为 8.88×10⁻¹⁶ V、2.17×10⁻¹⁹ A、1.30×10⁻¹⁸ W。两种计算得到的四个最低达标档一致。误差仅反映相同理想模型的数值一致性。程序逐项采用相对容差 10⁻⁸ 和绝对容差（10⁻¹⁰ V，10⁻¹³ A 或 W），缺行、顺序错误、非有限读数或超差均报错。

## 在自己的网表上复现

仓库根目录，Python 3.10+。用工作台打开[合成网表](../examples/divider/bench.enet)，展开「分压支路试算」，选择 USB_VBUS，填 +5V 端 5、GND 端 0、负载 100000、最低 3，确认本例 U1.1 按高阻对待。预期负载下标称 3.030303 V，最差角 3.009146 V，下拉下限约 96,764.52 Ω。这里采用 3 V 自定义门槛。试算内容只在当前面板显示，重新审查会清除。

```sh
python -m margin_sentinel.cli workbench examples/divider/bench.enet
```

CLI 可单独列出候选。在这个例子里先为中点填入 3.3 V 假设，之后比较偏差。

```sh
python -m margin_sentinel.cli scan --netlist examples/divider/bench.enet --rail USB_VBUS=3.3 --review --report-name divider --out demo/out/divider
python -m margin_sentinel.cli dividers --report demo/out/divider/divider.study.json
python -m margin_sentinel.cli dividers --report demo/out/divider/divider.study.json --net USB_VBUS --rail +5V=5 --load-ohm 100000 --min-v 3 --assume-high-z
```

- 第二条命令列出两个候选。第三条产生空载和带载共 10 个试验点，`experiment.trials[5].delta_from_mapped_v` 约为 −0.269697 V。删掉 `--assume-high-z` 应以退出码 2 拒绝，原文件不变。
- 可传入其他 `.study.html` 或 `.study.json`，重复 `--rail` 为两个外端给定电压，重复 `--load-ohm` 对比多个独立负载。端点默认使用快照基础配置，含已启用的网名推断。多工况计划的覆盖值需显式传入。公差资料不全时只算标称。按需要在第三条后追加 `--ngspice <可信控制台程序路径>`，比较实际运行结果。

## 分层复验

1. **离线**运行 `python scripts/divider_lab.py`，预期 14 次调用、48 个候选、260 个工况。脚本会重算并核对已保存的页面、网表和模型工具结果，不调用云端、编辑器或仿真器。单独检查 AI 轨迹用 `python scripts/divider_agent.py`。
2. **重新仿真**可从 [ngspice 官网](https://ngspice.sourceforge.io/download.html)获取控制台程序。Windows 示例为 `python scripts/divider_lab.py --ngspice "D:\Spice64\bin\ngspice_con.exe"`，按实际位置替换。输出 `demo/out/divider-spice.json`，不覆盖发布记录。也可用 `ngspice -n -b demo/dividers.cir` 查看详细读数。[ngspice 文档](https://ngspice.sourceforge.io/docs.html)
3. **重新调用模型**需要已登录且有模型权限的 Codex CLI。运行 `python scripts/divider_agent.py --live --model gpt-6.2-sol` 会发送公开任务及工具响应并消耗额度，调用序列可能不同。结果单独保存在 `demo/out/divider-agent.json`。不带 `--live` 时只重放。
4. **重新从 EDA 导出**需完整源码和本地编辑器。按[四板复验第 6 节](BOARD_BENCHMARK.md)准备固定版本的三个样例和寻呼机原始附件，再运行下方命令。脚本用临时副本导出，检查版本、页数、候选和所选接线，与发布数据比较，再用工作台对全部 260 个工况复算并核验报告未改变。

```powershell
python scripts/benchmark_dividers.py --work-root "$HOME\Documents\LCEDA-Pro\projects"
```
