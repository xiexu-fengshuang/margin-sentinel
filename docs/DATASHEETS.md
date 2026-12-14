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

依据见[厂商资料第 3 页](https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf#page=3)。第 7 节的 2.4 A 为典型负载电流。程序不会把模型抽取的电流直接用作额定电流。6 V 为极限值，正常工作还须检查推荐范围。此处的通过仅指工具启用的检查项。

2026-12-15，Codex 宿主读取 `--llm-requests-out` 生成的请求，根据现有文本给出带摘要和章节的回答。后续命令在本地回放该回答。故意填错的数据由复现脚本构造。两者均不计入新增厂商 API 实测次数。[历史运行记录](HOST_RUN.md)与[六条厂商或网关记录](vendor-runs/SUMMARY.md)保留原始口径。

## 使用自己的手册

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --review --datasheets fixtures/datasheets --llm host --llm-requests-out demo/out/requests.json --out demo/out/without-answer
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --review --datasheets fixtures/datasheets --llm host --llm-responses docs/host-run/ip5306-bound.json --out demo/out/with-answer
```

1. 将示例网表、配置、手册目录换成你的文件。指定 `--datasheets` 后只读该目录，按供应商料号、制造商型号的顺序匹配同名 `.txt`、`.md`、`.pdf`。文本使用 UTF-8。PDF 需要本机有 `pdftotext`，扫描件需先自行校对 OCR。缺省目录含随程序提供的示例摘录，其中 C14663 是合成测试材料。
2. 宿主从 `requests.json` 逐项读取 `prompt`，输出以 `datasheet:<料号>` 为键的对象。每条回答复制请求的 `text_sha256`，填写相应 `source_section` 和 `limit_class`。没有明确依据时填 `null`。保留旧版无摘要回答的兼容性，这类回答没有“响应与手册摘要一致”标记。
3. 换成实际回答路径再扫描。手册摘要针对解码并统一换行后的输入文本，不是原 PDF 文件摘要。同一料号、同一文件只发起一次抽取，失败也不会对重复位号反复请求。出现型号冲突时停止合并，给出警告。`matched_components` 统计匹配器件，`extraction_requests` 统计抽取尝试，包括本地宿主请求。`extractions` 逐位号记录。
4. 已有工程属性优先，随后是显式料号配置、有效缓存和通过检查的模型候选。明显属于过载或脉冲的值不会填作连续额定值。`quantity_only` 只表示数量与单位相符。章节识别采用有限的中英文规则，无法证明引脚适用性，也可能漏掉多列、分行或不规则表格。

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
