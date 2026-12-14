# 给待确认项补录电压

评审原理图时，网名经常只能说明功能。比如 `BUS` 没有说明是 36 V 还是 52 V。裕量哨兵会先列出哪些检查受影响。拿到电源规格后，在离线报告里补录，或用 CLI 和 MCP 直接复算，不需要再次打开 EDA、访问料号缓存或调用模型。

如果需要先判断该查哪一本手册，或某颗器件何时会越限，可先生成[复核清单](TRIAGE.md)。

## 先试一遍

在仓库根目录运行下方命令，Python 3.10 及以上即可。示例来自合成网表，只适用于此例。

```shell
python -m margin_sentinel.cli recheck --report demo/review.study.html --inputs demo/rails.json --out demo/out/recheck --fail-on violation
```

预期退出码为 **1**。`ok=true` 表示复算成功，原方案触发了违规拦截。打开 stdout 的 `study.html` 字段所指的文件。点击变化栏里的 R1 可核对 52² / 10 000 = 0.2704 W。

| 复算步骤 | 待确认 | 违规 | 临界 | 通过 |
| --- | ---: | ---: | ---: | ---: |
| [原始报告](../demo/review.study.html) | 9 | 0 | 0 | 0 |
| [补录 BUS、VLOGIC、AUX](../demo/rails.json) 后的[报告](../demo/rechecked.study.html) | 0 | 2 | 1 | 6 |

也可以自行打开 `demo/review.study.html`，依次填写 BUS 52、VLOGIC 5、AUX 4.7，点击“导出补录文件”，将命令里的 `demo/rails.json` 换成下载文件路径。浏览器只生成数据文件，当前报告结论保持不变。实际复算由同一 Python 规则引擎完成。输入可为负数或零，零电位差等情形仍可能无法判定。

## 在自己的设计上使用

1. 生成可复算的报告。`--review` 适用于 `--netlist` 和 `--project`。已启用 `--study` 或 `--schematic` 时会自动附带快照。
2. 在“补录基准电压”中按影响范围筛选网络。`sole` 是只缺这条电压的检查数，`affected` 包含同时缺多条电压的检查。每个检查在单个网络上只算一次，各网络之间可能重叠。只显示与当前未判定项直接关联的网络。
3. 用已确认的电压填表。导出的 JSON 含 `review_sha256` 和 `rails`。程序会拒绝串用另一份报告的补录文件、重复键、未知网络、非有限值和版本不匹配的快照。
4. 结果保存在 `review-<摘要>.study.html` 和同名 JSON。可以继续基于新报告复算。相同输入会生成相同文件名。`resolved` 统计已不再含待确认工况的检查，包括新发现的违规。`new_unknown` 和 `new_violations` 分别统计新增未知和新增违规。变化栏显示等级或待确认状态发生变化的检查，同级的占用率变化可在矩阵中核对。

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/missing.json --review --llm host --llm-responses docs/host-run/ip5306-bound.json --out demo/out --report-name review
python -m margin_sentinel.cli recheck --report demo/out/review.study.json --rail BUS=52 --rail VLOGIC=5 --rail AUX=4.7 --out demo/out
python -m margin_sentinel.cli recheck --report demo/bus.study.html --study examples/study/corners.json --out demo/out
```

`--rail` 可覆盖基准电压，包括已经有映射的网络。带前导减号的网名用 `--rail=-12V=-12`。如果与 `--inputs` 同用，二者不得指定相同的网络。各工况显式指定的电压仍优先。传入 `--study` 会替换整份工况与候选计划。原、候选都重新计算，`--fail-on` 始终针对原方案。退出码 0 为正常完成且未触发指定条件，2 为输入或执行错误。

## 快照和保密

- 从 `.study.html` 读取内嵌 JSON 时，CLI 不执行网页脚本。浏览器打开 HTML 时会执行页面本身的脚本，只应打开可信来源的文件。
- 快照保留归一化器件、网络、限值来源、审查规则、手册记录和必要的拓扑参数。文件可能含敏感信息。`--schematic` 还会带入图纸。三种交互报告选项均与 `--redact` 互斥。
- SHA-256 用于发现数据损坏和误配，不能验证发送者身份，也未签署 HTML 外壳。改线、改料、更新手册或更改规则后应重新扫描。旧报告仍可查看，复算需与创建它的版本匹配。
- [MCP 调用](MCP.md) · [工况与公差](STUDY.md) · [复验测试](../tests/test_recheck.py) · [从头生成并对照示例](../scripts/reproduce_review.py)
