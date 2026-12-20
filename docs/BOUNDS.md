# 中点电压未知，怎样判断串联电容是否越限

[下载单文件交互实验](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/bridge.html)后在本地打开。先拖动滑块，把中点从 12 V 调到 9 V。C2 的压差下降，C1 的压差上升。再点“刚好 20 V”和“降到 18 V”。点击证据下方的位号可回看公式与限值来源。

这是一个[合成网表](../examples/bridge/bench.enet)。C1 跨接 BUS 和 MID，C2 跨接 MID 和 GND。两只电容的额定耐压均为 10 V。按默认检查策略，达到额定值就记为违规。地为 0 V，未给中点赋值。即便这两项检查分别保留“待确认”，把它们加在一起也能得到有用的结论。

| 工况 | 同时避免两项违规的必要条件 | 能得出的结论 |
| --- | --- | --- |
| 24 V | MID > 14 V，同时 MID < 10 V | 条件冲突，至少一项违规 |
| 20 V | MID > 10 V，同时 MID < 10 V | 条件冲突，等号也会触发违规 |
| 18 V | 8 V < MID < 10 V | 仍需测量，9 V 时两项均临界 |
| 24 V，假设换成两只 16 V | 8 V < MID < 16 V | 仍需测量，12 V 时两项均通过 |

**为什么不需要假定相等分压？** 若 C1 和 C2 均未违规，则 BUS − MID < 10 V 且 MID − GND < 10 V。两式相加，MID 抵消，得到 BUS − GND < 20 V。这与 24 V 的输入条件矛盾。证明覆盖任意实数中点电位。滑块只演示 0 V 到 BUS 之间每隔 0.5 V 的假设。四组共 176 个点由原规则逐个正向计算，未用采样代替推导。

这是一项静态电压约束检查。等值电容并不保证持续均压。器件容差、漏电、启动过程、温度、浪涌、极性、均压电路和负载均需另行核对。若某个输入来自网名、地别名或工作上限，先确认该参考点和所有给定电位能否在该工况同时出现。区间内仍可能触发临界、其他规则或未建模的风险。

## 命令行与判定

在仓库根目录执行。也可以从第二条开始，使用已保存的 [bridge.study.html](../demo/bridge.study.html)。`bridge.html` 是四个工况的交互对照页，`bridge.study.html` 是可复算的来源快照。

```shell
python -m margin_sentinel.cli scan --netlist examples/bridge/bench.enet --config examples/bridge/config.json --study examples/bridge/plan.json --report-name bridge --out demo/out
python -m margin_sentinel.cli triage --report demo/bridge.study.html --fail-on-conflict --out demo/out
python -m margin_sentinel.cli triage --report demo/bridge.study.html --condition "边界重合" --fail-on-conflict --out demo/out
python -m margin_sentinel.cli triage --report demo/bridge.study.html --condition "降压" --fail-on-conflict --out demo/out
python -m margin_sentinel.cli triage --report demo/bridge.study.html --candidate --fail-on-conflict --out demo/out
```

四条 `triage` 命令的预期退出码依次是 **1、1、0、0**。默认只生成清单。启用 `--fail-on-conflict` 时，发现冲突返回 1，未发现冲突但存在未完成的组返回 2。输入、复算或文件错误也返回 2。退出码 0 不保证有可用约束，也不代表通过设计审查。已知电压之间的直接违规由 `scan` 或 `recheck --fail-on violation` 单独把关。

[CLI 与 MCP](MCP.md) 同时返回 `bound_summary`，以及最多五条 `top_conflicts` 和 `top_intervals`。冲突摘要的 `refs` 至多十步，`steps` 是实际步数。`bound_summary.status` 的可能值为 `conflict`、`incomplete`、`no_conflict_found` 或 `no_constraints`。任何状态下都应查看 `skipped_nets`。`summary` 仍是所选方案、工况的正向检查结果。

## 从大工程中只查一条网络

```shell
python -m margin_sentinel.cli triage --report demo/bridge.study.html --net MID --condition "降压" --out demo/out
```

`--net` 精确匹配已连接网名，区分大小写。若网名以减号开头可写 `--net=-12V`。拼错网名会返回错误。CLI 和 MCP 在此模式用 `focus` 替代多组前五项摘要。`summary`、`bound_summary`、`--fail-on-conflict`、磁盘上的 HTML 和 JSON 仍覆盖所选工况的全板数据。

`focus.status` 中，`given` 表示电位已经给定，需核对 `source`。`bounded`、`one_sided` 与 `unbounded` 分别表示两侧、一侧和没有有限界限。`conflict_group` 表示所在连通组有冲突，只有 `on_witness` 为真时，该网络才位于所示的冲突路径上。`incomplete` 和 `no_constraints` 分别表示未求解和缺少适用约束。`first_limits` 最多列出三组相关阻容的首条违规阈值。

`connected_checks` 统计相连器件的检查，指定引脚规则只计入这一对引脚涉及的网络。`examples` 按违规、待确认、临界和通过的顺序展示最多五项。同一器件可能跨接多条网络，这些统计不表示每个问题都由所查网络造成。`view` 若存在，是打开本地清单并精确选中网络的链接，只在报告所在电脑上有效。对未包含在清单任何页签中的网络不提供链接。

上下界的 `path` 按有向压差相加顺序返回，下界从待查网络通向参考点，上界从参考点通向待查网络。每条路径至多显示前 12 步，`index` 对应全量 `bounds.edges` 的下标。若 `truncated` 为真，必须回到完整报告核对剩余步骤。不要用截断的局部路径求和。

## 复核证据

完整 JSON 的 `bounds` 只纳入至少一端电压未知、限值明确且已启用的检查。`checks` 统计纳入的检查条数。`edges` 保留影响边界的有向约束，同方向的重复约束保留最紧的一条，等值时优先严格不等式。原始两端阻容各检查的公式仍在 `pairs` 中。

- 每条边表示 `V(end) − V(start) ≤ limit_v`。`strict=true` 时应改成严格小于。电阻、电容的压差绝对值约束贡献两个方向，阈值公式见[压差反算](TRIAGE.md)。电阻有外部电流估计时，不从该电流限值推导压差。
- 已绑定的[指定引脚](PIN_LIMITS.md)按声明方向计算。`magnitude` 提供两个方向，`forward` 和 `upper` 仅给出一个方向的上限，不能推出反向耐受能力。[工作范围](OPERATING.md)贡献上限和反向的负下限，端点允许取等。未连接、身份不符或未声明的引脚不能提供约束。
- `conflicts[].path` 的每个数都是 `edges` 的从零起始下标。按顺序求和后，中间网络抵消。已知两端电位差是 `required_v`，闭环时为零。合计上界是 `allowed_v`。若前者更大，或两者相等且至少一条边严格，便构成一条冲突证据。每个有冲突的连通组只给一条证据，`nets` 包含组内所有未知网络。
- `intervals` 中的 `lower` 和 `upper` 各自携带 `v`、`strict` 和关联边下标。查下界时，从该网络沿 `edge` 的终点继续查同一侧，直到已知参考。查上界时反向沿起点追溯。`null` 表示该侧无可推导的有限界限。界限可能互相依赖，不能把各网络上的取值任意拼在一起。必要条件不能直接当作补录值。

实现将给定电位折算到局部参考点，按未知网络连通关系分组。共用地的独立支路互不影响。采用 Bellman–Ford，路径权重先比较电压和，再比较严格边数的相反数。因此电压和为零但至少一步严格的闭环也能正确判为矛盾。内部按输入的十进制表示计算，功率反算若遇不可精确表示的平方根则向外放宽到 42 位有效数字。浮点字段不能精确承载时，保留额外的 `*_decimal` 文本。使用标称阈值，正向检查对极接近边界的浮点结果另有容差。总边松弛预算为四百万次，达到预算后未完成的组列入 `skipped`。

[测试](../tests/test_bounds.py)以固定种子生成 250 组小网络，独立枚举简单路径与环，对照冲突和上下界。另覆盖负电源、浮地环、同网引脚、电阻功率、电流、零和严格闭环与不同参考点。[四个公开工程的实机统计](BOARD_BENCHMARK.md)独立于上述合成样例。
