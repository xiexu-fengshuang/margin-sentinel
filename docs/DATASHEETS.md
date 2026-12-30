# 让 Agent 抽取手册，并核对它的答案

扫描时，宿主 Agent 或厂商模型负责给出结构化候选值。程序再检查数量、单位、可识别的章节和限值类型，按位号保留采用情况。工程师需要最后核对具体引脚、器件版本和温度条件。

## 一次可以复现的反向测试

```shell
python scripts/quickcheck.py
```

打开 `demo/out/check/rejected.study.html`，查看 U1 的证据卡。再打开 `demo/out/check/bus.study.html` 选择 U1。两份报告使用同一份 [IP5306 摘录](../fixtures/datasheets/C181692.txt)，缓存已关闭。网表是合成示例。

| 输入 | 规则结果 | 如何核验 |
| --- | --- | --- |
| 不提供宿主回答 | 缺少限值，候选方案仍有待确认 | `missing.study.html` |
| 故意把 5.5 V 标成绝对最大值 | 拒绝，原因 `not_absolute_or_rated` | 摘录第 19 行是推荐工作条件标题，数值位于第 23 行 |
| [带文本摘要的宿主回答](host-run/ip5306-bound.json)给出 VIN 极限 6 V | 采用 6 V，保留行号与来源 | 摘录第 8 行是极限参数标题，第 10 行给出数值 |
| 手册内容变更，继续提交带旧摘要的回答 | 拒绝，记录 `text_sha256 mismatch` | `tests/test_datasheet_flow.py` |

依据见[厂商资料第 4 页](https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf#page=4)。第 7 节的 2.4 A 为典型负载电流。程序不会把模型抽取的电流直接用作额定电流。6 V 为极限值，正常工作还须检查推荐范围。此处的通过仅指工具启用的检查项。

**页码勘误（2026-12-19）。** IP5306 V1.3 的第 6 至 8 节起始于印刷页 4/10。历史摘录第 6 行的 `Pages kept: 3/10` 有误。为保持宿主请求、模型实测记录及视频证据中的文本摘要一致，保留该行原貌。上表行号仍指摘录文本，原始 PDF 请看第 4 页。

2026-12-15，Codex 宿主读取 `--llm-requests-out` 生成的请求，根据现有文本给出带摘要和章节的回答。后续命令在本地回放该回答。故意填错的数据由复现脚本构造。两者均不计入新增厂商 API 实测次数。[历史运行记录](HOST_RUN.md)与[六条厂商或网关记录](vendor-runs/SUMMARY.md)保留原始口径。

## 短时耐压不能用于连续工况

在这段**合成反例**中，模型即使给出了第 2 行的正确数字，12 V 也只能持续 10 ms。

```text
Absolute Maximum Ratings
VIN 12 V (1)
(1) Pulse duration 10 ms max
```

程序同时检查章节标题、紧邻数值行的时间限定和带编号的脚注。此处的 12 V 被标记为 `transient_not_continuous`。当没有其他依据时，5 V 直流工况保留待确认。若另有 `VIN 3.6 V (10)` 且脚注 10 明确为连续条件，采纳该独立行后 5 V 就会判违规。编号 1 和 10 不能混用。[回归用例](../tests/test_supply_scope.py)覆盖中文与英文标记。

脚注按提取后的文本匹配。复杂跨页表格、图形注释和丢失的上标可能无法识别。同一段文本若重复使用脚注编号，程序可能保守拒绝相关行。请保留原始版面供人工核查。

## 使用自己的手册

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --review --datasheets fixtures/datasheets --llm host --llm-requests-out demo/out/requests.json --out demo/out/without-answer
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --review --datasheets fixtures/datasheets --llm host --llm-responses docs/host-run/ip5306-bound.json --out demo/out/with-answer
```

1. 将示例网表、配置、手册目录换成你的文件。指定 `--datasheets` 后只读该目录，按供应商料号、制造商型号的顺序匹配同名 `.txt`、`.md`、`.pdf`。文本使用 UTF-8。PDF 需要本机有 `pdftotext`，扫描件需先自行校对 OCR。缺省目录含随程序提供的示例摘录，其中 C14663 是合成测试材料。
2. 宿主从 `requests.json` 逐项读取 `prompt`，输出以 `datasheet:<料号>` 为键的对象。每条回答复制请求的 `text_sha256`，填写相应 `source_section` 和 `limit_class`。没有明确依据时填 `null`。保留旧版无摘要回答的兼容性，这类回答没有“响应与手册摘要一致”标记。
3. 换成实际回答路径再扫描。手册摘要针对解码并统一换行后的输入文本，不是原 PDF 文件摘要。同一料号、同一文件只发起一次抽取，失败也不会对重复位号反复请求。出现型号冲突时停止合并，给出警告。`matched_components` 统计匹配器件，`extraction_requests` 统计抽取尝试，包括本地宿主请求。`extractions` 逐位号记录。
4. 已有工程属性优先，随后是显式料号配置、有效缓存和通过检查的模型候选。明显属于过载或脉冲的值不会填作连续额定值。`quantity_only` 只表示数量与单位相符。章节识别采用有限的中英文规则，无法证明引脚适用性，也可能漏掉多列、分行或不规则表格。

## 从原文核对到原理图连接

IC 和模块通过 `host` 或厂商适配器抽取电压时，多做两步检查。电容等无源器件仍按本身的数量和量纲检查。工程属性、人工配置和有效料号缓存的优先级保持不变。

1. **核对手册行。** 需要识别到额定或极限章节、明确的输入供电字段和唯一可用的直流上限。只有 `VOUT 12 V`、`EN 12 V`、`VIN 12 V for 10 ms` 或 `VIN working voltage 12 V` 时，候选被拒绝。`VIN 12 V` 与 `VDD 3.3 V` 同时出现也需要分域复核。短摘录最多处理 64 个可识别的正电压候选。`matches` 记录原文行和拒绝理由。
2. **核对当前工况。** 每次扫描和离线复算都检查可解析的连接。模型给出的正向供电上限只可用于一个正电位网络与一个零电位参考网。显式的引脚名必须符合输入供电和地的角色。若只接出 VOUT、存在并列的其他网络、参考地偏移或电源反接，报告保留手册证据，电气结果为 `unknown`。缺少映射时先提示补电压，多电位或引脚冲突时显示 `unconfirmed_supply`。请按手册补充[明确的引脚间约束](PIN_LIMITS.md)。

[演示网表](../examples/study/bus.enet)里的 U1 只有数字引脚名。此类简化符号若只有一条正轨和可识别的零电位参考，工具保留对地近似。它不能证明引脚编号与芯片内部功能相符，工程师仍须核对封装、器件版本及实际接线。支持的中英文名称有限，特殊写法可能需要手工配置。

在仓库根目录执行 `python -m pytest tests/test_supply_scope.py`。其中一项把同一份已通过的扫描从 +5 V 改为 −5 V，验证离线报告不会复用原来的通过判定。查看[模型实测](local-runs/README.md)时，请区分候选行选择与本节的接线检查。

## 哪些数字会被拒绝

即使模型把某行标成绝对最大值，解析器也会再次检查原文。可以用 `python -m pytest tests/test_evidence_units.py` 复现下列情况。

| 手册片段 | 不能据此填入 | 原因 |
| --- | --- | --- |
| `20 V/µs`、`20 V/V`、`250 mW/K` | 20 V、0.25 W | 复合单位表示其他物理量 |
| `1/4 W`、`0,6 V`、`VIN + 0.3 V` | 4 W、6 V、0.3 V | 截取部分数字会改变原意 |
| `6 V to 12 V` | 6 V 上限 | 数字位于范围下端 |
| `VGS(th) 1.4 V`、标称功率、测试电压 | 绝对最大值 | 阈值、标称值及测试条件需要分开处理 |

遇到这些写法时，先核对原表的列名、引脚和参考电位。无法确认的项保留为待确认。相同物理量在手册的其他行有独立有效依据时，记录被采用的行号。

## 数据流向

`--llm none` 跳过手册读取。`host` 不由 CLI 发起外部调用，生成的请求含原文，需按工程资料管理。厂商模式会将匹配手册的前 12,000 个字符交给指定服务，校验只使用同一段可见文本。建议先准备包含关键页和适用条件的摘录。`--redact` 用于精简输出，不能阻止模型请求。涉及保密资料时应选择获准的处理方式。
