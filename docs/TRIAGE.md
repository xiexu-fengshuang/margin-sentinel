# 从审查报告反算压差阈值

**49 V 为什么会越限，压差到多少时开始越限？** 先打开[合成网表的公差复验](../demo/corners.study.html)，再打开[边界 3 复核清单](../demo/thresholds.html)。原方案 R1 为 10 kΩ、250 mW。标称阻值时，49² / 10,000 = 0.2401 W。阻值下偏 5% 后，49² / 9,500 ≈ 0.25274 W。按相同输入倒算，√(0.25 × 9,500) ≈ 48.734 V，49 V 已越过这条线。

在仓库根目录运行以下命令。默认选取原方案的基准工况。`--condition` 按完整名称选择工况。`--candidate` 改用原计划中的候选额定值。

```shell
python -m margin_sentinel.cli triage --report demo/corners.study.html --condition "边界 3" --out demo/out
python -m margin_sentinel.cli triage --report demo/corners.study.html --condition "边界 3" --candidate --out demo/out
python -m margin_sentinel.cli triage --report demo/review.study.html --out demo/out
```

打开输出中的 `html` 路径。全量结构化数据见 `json`。命令行和 [MCP](MCP.md) 的 `top_rails`、`top_ratings` 和 `top_pairs` 分别给出前五项，便于 Agent 指出下一步需要什么资料。`review_sha256` 关联原始快照。命令不会改动快照、原工程或填写电压。退出码 0 表示清单生成成功。已知应力的风险拦截请用 `scan` 或 `recheck --fail-on`。`triage --fail-on-conflict` 单独拦截未知网络的约束冲突。

## 优先查什么

1. [补录电压](../demo/checklist.html)列出尚未映射、直接影响检查结果的网络。先按只缺这条网络电压的检查数排序，再按涉及的检查总数排序。同一条检查可能关联多条网络，不能直接相加。补入电压后仍可能暴露零压差等问题。
2. “核对手册”把缺耐压、只有过载参数或缺功率的项按原因、器件类型、料号、制造商、型号、标称值和阻值分组。保留原始位号和不同的封装名。缺少可靠标识时分开列出。分组用于安排查阅，不会批量写入额定值。
3. “压差阈值”把同一对网络的检查放在一起，正负电源都取两端电位差的绝对值。选中网络对再展开具体器件，查看限值来源、临界线与违规线。若输入缺失，仍可列出阈值，但保留待确认。[补齐后复算](RECHECK.md)会重新计算风险。更改手册、料号或规则后须重新扫描。
4. “约束推导”合并阻容和已绑定引脚的限制。优先复核[无法同时满足的约束](BOUNDS.md)。各检查仍保留自己的等级。`bound_summary` 与 `coverage` 口径不同，前者只统计涉及未知电压的有效约束。若看到必要区间，请实测后再补录。

## 只能核对两条电压时

打开[七电容示例](../demo/paired.html)，先看 A、B，再点“查看这组搭配”。C1、C2 接在 A 和地之间，C3 接 B 和地。C4 至 C7 并联在 HI 与 LO 之间。七只电容额定耐压均为 10 V。A 和 B 各自能补齐 2 项和 1 项。只核对 HI 或 LO 都无法补齐四只并联电容的压差，两者一起则覆盖 4 项。

**覆盖只表示补齐了该条检查当前缺少的网络电压。** 实际结果由原规则复算。下表每一行都从最初的七项待确认开始。电压来自合成工况，没有实物加电。

| 本轮补录两条网络 | 覆盖的检查 | 复算结果 |
| --- | ---: | --- |
| A = 5 V，B = 3.3 V | 3 | 3 项通过、4 项待确认 |
| HI = 12 V，LO = 1 V | 4 | 压差 11 V，4 项违规、3 项待确认 |
| HI = 9 V，LO = 1 V | 4 | 压差 8 V，4 项临界、3 项待确认 |
| HI = 3.3 V，LO = 3.3 V | 4 | 电位差为零，按两端器件规则 7 项仍待确认 |

```shell
python -m margin_sentinel.cli scan --netlist examples/paired/bench.enet --config examples/paired/config.json --review --report-name paired --out demo/out
python -m margin_sentinel.cli triage --report demo/out/paired.study.html --out demo/out
python -m margin_sentinel.cli triage --report demo/out/paired.study.html --net HI --out demo/out
python -m margin_sentinel.cli recheck --report demo/out/paired.study.html --rail HI=12 --rail LO=1 --out demo/out
```

第二条命令的 `rail_plan.best.nets` 应为 `["HI","LO"]`，`covered` 为 4，`gain` 为 1。第三条命令固定 HI，`focus.companion.next` 为 LO，`focus.rail_view` 可直接打开补录页。最后一条应有 4 项违规。需要在此处拦截时再加 `--fail-on violation`。`python scripts/quickcheck.py` 独立复验六种组合及两次额外对照，逐一核验七只电容的位号、等级、比值和报告摘要。

### 为什么不用穷举整张板

对每条适用检查只记一次缺失网络集合。重复引脚不重复计数，指定引脚对只看两端，缺电流且无法由阻值推算的检查不计入。只缺一条、恰好缺两条和缺三条以上的数量分别见 `one_missing`、`two_missing`、`more_missing`。

选择 X、Y 时，覆盖数 = 只缺 X 的条数 + 只缺 Y 的条数 + 恰好同时缺 X、Y 的条数。三个集合不相交。若最后一项为零，前两项之和不会超过单网排序的前两名。因此只需比较前两名和所有出现过的双网依赖，无需在内存中生成全板两两组合。固定 X 时，同理只需比较单网排序中首个不同网络和所有与 X 共同缺失的网络。并列沿用原优先级，若第二条没有新增覆盖则省略。`gain` 指相对原排序多覆盖的检查数。

这个策略只优化当前工况的输入覆盖，不评估测量难度、风险等级或不同网络的替代关系。补录后要重新分析。[随机对照测试](../tests/test_rail_plan.py)逐项核对 260 组依赖和固定首网的全部选择。[公开工程复验](BOARD_BENCHMARK.md)另行确认真实导出中的覆盖数。

## 反算规则及边界

只对两个已连接引脚、连接不同网络的电阻和电容反算，按选中工况重新应用阻值与候选参数。设 t 为该检查的临界或违规比例，R 为该工况电阻值。各量按 V、W、A、Ω 计算。

| 正向检查 | 对应压差阈值 | 附加条件 |
| --- | --- | --- |
| 压差 / 额定耐压 | t × 额定耐压 | 沿用电容类别降额比例、连续工作限值及已有输入来源 |
| 压差² / (R × 额定功率) | √(t × 额定功率 × R) | 仅电阻，R > 0 |
| 压差 / (R × 额定电流) | t × 额定电流 × R | 仅电阻，R > 0，且电流确实由压差除以阻值计算 |

绝对额定值按配置阈值达到即触发，工作上限只在严格超过时违规。各项独立计算。并列时先列达到即违规的项。公式中的限值来自原扫描，候选额定值仅用于假设试算。选中工况的等级由原规则引擎判定，界面只展示近似数字。实际电流来自用户配置或拓扑估算时，不强行换算为压差。

**没有计算整板推荐电源范围。** 表中最早的违规点仅针对该网络对列出的检查，未涵盖多引脚器件、极性、反向偏置、瞬态、纹波、温升、PCB 和电源时序。即使压差很小，也可能有其他规则的违规或待确认。`coverage.not_inverted` 明确给出未纳入压差反算的检查数。清单含原项目名、位号、料号、网名和电压信息，请按源工程的保密要求保存。

[正反算一致性测试](../tests/test_triage.py) · [四板对照](BOARD_BENCHMARK.md) · [公差工况](STUDY.md)
