# 四个本地模型如何处理同一份手册

**[下载单文件手册复核台](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/model-lab.html)**　保存后用浏览器打开，无需联网。点击“同值不同脚”，看 TLV70033 的 6 V 为什么会被拦截。切换“换序核验”可查看另一种提问的独立结果。

2026-12-18 在 Windows x64 本机使用同一份 MarginSentinel 0.9.0 工作代码、同一组 10 个输入和相同解码参数，分别执行三种提问。第一轮共执行 120 次推理。2026-12-19 补充 184 次选项换序请求，完整对照共 304 次，含 3 次长度截断。原始结构化回答、用时、token 用量及请求摘要按模型保存在本目录。复验默认可以完全离线。

**最值得复核的反例是 IP5306。** Qwen 直接输出 5.5 V。原文第 23 行给出推荐工作上限。先聚焦极限参数再选行时，模型选择了第 10 行，程序据此取出 6 V。在合成的 5 V 工况下，电压占用 83.3%，进入临界区。可以在 [Qwen 记录](qwen.json)里查看第一条 `datasheet:C181692`。

2026-12-27 新增[只在明确弃答后换序的独立实测](../agent-runs/README.md)。可选参数 `--retry-abstention` 的 86 次请求单独存放于 [retry](retry/)，与原两轮的 304 次分开计数。在手册复核台点击“比较规则、换序与按需复问”，可对照结果发生变化的 7 组模型与材料。

## 第一轮 · 报数与选行

| 本地权重与实测记录 | 直接报数正确 / 10 | 全文候选选对 / 10 | 极限章节选对 / 10 | 核验后正确采用 / 6 | 错误采用 | 保留待确认 / 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [LiquidAI LFM2.5 1.2B Instruct](lfm.json) | 2 | 2 | 4 | 0 | 0 | 10 |
| [IBM Granite 4.0 1B](ibm.json) | 0 | 3 | 4 | 4 | 0 | 6 |
| [Qwen2.5 1.5B Instruct](qwen.json) | 3 | 4 | 5 | 5 | 0 | 5 |
| [Hugging Face SmolLM2 1.7B Instruct](smol.json) | 0 | 4 | 3 | 3 | 0 | 7 |

- 直接报数比较模型输出和预期伏特值。后两列选行同时比较行号与数值。缺少极限值的 4 份材料只有主动回答空值或 `NONE` 才算模型正确。选错后被拦截不计入答对。
- 只有第三种方式进入宿主复算。程序根据原文中的章节、引脚、单位和数字重建电压。候选有冲突、为瞬态、非输入供电或缺乏明确依据时不填。汇总为 12 次正确采用，12 次漏取，16 次缺少可用极限值。每个模型面对的是同一批器件，独立材料只有 10 份。
- **固定答案会误导评估。** LiquidAI 在第三种提问中 10 次都选 `NONE`，IBM 10 次都选首行 `A`。这两者各答对 4 次，实际行为差异很大。请结合每条选择查看结果。
- 这是小样本本地推理实验，不能据此估计真实项目的误报率或泛化能力。4 份模型权重共享 llama.cpp 运行时，未调用对应厂商的云 API，也不与[历史 6 条在线记录](../vendor-runs/SUMMARY.md)合并计数。

## 第二轮 · 交换选项顺序

按极限章节找出 23 个不同的原文行，保留干扰项。每个模型对每行判断两次，第一次 A 表示直流输入供电，B 表示其他，第二次只交换 A 和 B 的含义。`AB` 代表两次均判为供电，`BA` 代表两次均判为其他。`AA` 和 `BB` 表示结论翻转。即使返回内容可以解析，结束原因仍为 `length` 时也记为 `?`，该料号整条请求都留给人工确认。

| 记录 | 目标行两次均认可 / 6 | 干扰行两次均认可 / 17 | 两次均否定 | 翻转 | 截断 | 核验后采用 / 6 | 误采用 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [LiquidAI](paired/lfm.json) | 6 | 15 | 0 | 2 | 0 | 6 | 0 |
| [IBM](paired/ibm.json) | 1 | 1 | 0 | 18 | 3 | 1 | 0 |
| [Qwen](paired/qwen.json) | 6 | 3 | 11 | 3 | 0 | 6 | 0 |
| [SmolLM2](paired/smol.json) | 6 | 17 | 0 | 0 | 0 | 6 | 0 |

**稳定不等于正确。** SmolLM2 认可了全部 23 行。四套权重共把 36 个干扰项稳定地判成供电。程序逐个检查原文，只采纳唯一、明确、有章节依据的供电上限。24 次有依据的机会中，第一轮采用 12 次，换序后采用 19 次，仍有 5 次漏取。另有 16 次资料确实不足，均保留待确认。这些复算都经过真实的 `host` 接口和规则引擎。

在这批已知的短摘录中，单独运行候选规则也能匹配到 6 个有效值，另外 4 份留空。本实验提供可复核的失败案例，不能证明换序方法普遍更好，或模型优于规则。两轮提问的上下文、输出约束和调用次数也不同。184 次为完整重跑的请求数。调试期间曾因输出截断提前结束一轮，随后增加了失败记录和拒绝使用的处理。

## 独立复问实验 · 少用 98 次请求，具体漏掉了什么？

按需复问先让模型按极限章节选行。只有明确回答 `NONE`，宿主才对各候选行换序询问。若模型选择了错误的引脚，宿主会拒绝采用该行，保留待确认。模型负责提议，程序检查行号、章节、引脚、单位与数值，最终电气判定由规则计算。

| 方式 | 推理请求 | 正确采用 / 有依据 | 漏取 | 错误采用 | 资料不足留空 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 仅用规则 | 0 | 6 / 6 | 0 | 0 | 4 |
| 按章节选行 | 40 | 12 / 24 | 12 | 0 | 16 |
| 全量换序 | 184 | 19 / 24 | 5 | 0 | 16 |
| 按需复问 | 86 | 18 / 24 | 6 | 0 | 16 |

独立输入只有 10 份，含 3 份芯片资料和 7 份合成材料。规则单独核对一次，四个模型各自处理相同的 6 个有效限值，所以每组模型实验有 24 次取值机会。第一轮还有直接报数、全文选行各 40 次，仅用于观察原答，未纳入电气判定表。

按需复问比全量换序净少采用 1 项。逐条对照能看到两个方向的变化。

- [Granite](retry/ibm.json) 新增采用 IP5306、ME6217 和 TLV70033 的限值。此前全量换序在这三份输入中分别遇到截断和两次选项翻转。
- [Qwen](retry/qwen.json) 漏取 TLV70033，[SmolLM2](retry/smol.json) 漏取 ME6217、TLV70033 和 SYN-D。它们首答都选择了具体行，程序拦截后没有再次提问。
- 只有 [LFM](retry/lfm.json) 触发复问，10 次首答均为 `NONE`，另加 46 次换序请求。其余三个模型各用 10 次。总请求数减少不意味着每个模型都节省时间或费用。

例如在 Qwen 的 TLV70033 上选择“按需复问”，首答 D 位于第 5 行。点击“换序核验”，另一次实验采用第 3 行的 VIN 上限。两行都是 6 V，只有第 3 行能支持这里的输入供电检查。

## 用 Python 3.10+ 重放

在仓库根目录运行。请选一个新输出目录，程序会保留已有运行记录。

```shell
python scripts/benchmark_supply.py --replay docs/local-runs --out demo/out/model-replay
python scripts/benchmark_supply.py --paired --replay docs/local-runs/paired --out demo/out/model-pairs
python scripts/benchmark_supply.py --retry-abstention --replay docs/local-runs/retry --out demo/out/model-retry
python scripts/model_lab.py
python -m pytest tests/test_supply.py
```

程序先禁用料号缓存，从[合成网表](../../examples/supply/bench.enet)生成 10 条宿主请求，检查基准均为待确认。随后核对原文及实际模型请求的摘要、配置、权重版本与所选行，生成 `answers.json`，送入 `scan_netlist` 的 `host` 模式。打开每个模型目录的 `supply.study.html` 查看实际判定，`scores.json` 按样例列出选择和拦截原因。回放不会加载权重，记录中的用时来自原推理。`scripts/model_lab.py` 会在临时目录里重放原两轮与独立复问实验，检查页面与复算结果是否一致。为与此前的运行记录兼容，命令末行仍汇总原两轮的 304 次请求。维护者修改模板后可显式加 `--write` 重新生成页面。`python scripts/quickcheck.py` 已包含这一检查。页面中记录摘要按项目 `digest` 函数对 JSON 规范化后计算，手册摘要按实际传给模型的 UTF-8 文本计算。摘要用于发现变化，无法独立证明来源。

## 重新执行真实推理

1. 准备 [llama.cpp b13435](https://github.com/ggml-org/llama.cpp/releases/tag/b13435) 的 llama-server。本次使用 Windows x64 Vulkan 包 `llama-b13435-bin-win-vulkan-x64.zip`，SHA-256 为 `3944d9c22ea564b768eff65086dd701686912b9d4c4f88306dff6fe9c35fffc4`。实际版本回读为 `1.2.0-dev (build 13435, commit 0c93da0d7)`。
2. 从 [LiquidAI](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF)、[IBM](https://huggingface.co/ibm-granite/granite-4.0-1b-GGUF)、[Qwen](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) 或 [Hugging Face](https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B-Instruct-GGUF) 取得对应 Q4_K_M 文件。使用[版本清单](../../examples/supply/models.json)中的精确 revision、文件名与 SHA-256。遵循各自许可。仓库不分发程序或权重。
3. 以下示例只跑 Qwen。省略 `--model qwen` 会依次跑 `lfm`、`ibm`、`qwen`、`smol`。替换为自己的可执行程序和模型所在目录。运行时会检查权重摘要，使用临时回环端口和随机密钥，关闭网页界面及模型下载。推理结束即关闭本次进程。

```shell
python scripts/benchmark_supply.py --server demo/out/local-llm/runtime/llama-server.exe --weights demo/out/local-llm --model qwen --out demo/out/live-models
python scripts/benchmark_supply.py --paired --server demo/out/local-llm/runtime/llama-server.exe --weights demo/out/local-llm --model qwen --out demo/out/live-pairs
```

各模型使用温度 0、种子 31、最大输出 128 token、8192 上下文、单并发、关闭思考，输出限制为 JSON。三个请求分别输入完整原文、包含干扰项的候选行、识别到的极限章节候选行。不同的量化、后端和硬件仍可能产生不同回答。请与保存的记录逐条核对。

## 样例与预期

| 料号 | 来源与整理方法 | 预期 |
| --- | --- | --- |
| C181692 · IP5306 | [已有中文摘录](../../fixtures/datasheets/C181692.txt)，[资料第 4 页](https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf#page=4) | 第 10 行，6 V |
| C427602 · ME6217C33M5G | [V02 第 1、2 页](https://datasheet.lcsc.com/lcsc/1912111437_MICRONE-Nanjing-Micro-One-Elec-ME6217C33M5G_C427602.pdf#page=2)，[人工整理的行](../../examples/supply/C427602.txt) | 第 5 行，7 V |
| [C11337](https://www.lcsc.com/product-detail/C11337.html) · TLV70033DDCR | [TI SLVSA00E 第 5 页](https://www.ti.com/lit/ds/symlink/tlv700.pdf#page=5)，[人工整理的行](../../examples/supply/C11337.txt) | 第 3 行，6 V |
| SYN-A 到 SYN-C | 合成材料，考察毫伏换算、压摆率、静电及脉冲值 | 4.2 V，空，空 |
| SYN-D 到 SYN-G | 初次试验后加入的合成材料，改变顺序、单位和引脚 | 18 V，9.5 V，空，空 |

IP5306 输入保留了历史页码笔误。V1.3 的极限与推荐条件实际位于第 4 页，详见[页码勘误](../DATASHEETS.md)。表中行号仍指各自的输入文件。

[期望表](../../examples/supply/expected.json)只参与评分。引脚职责推断限于明确的输入供电，不覆盖全部器件、所有引脚和温度条件。实际应用时可先导出 `scan --llm host --llm-requests-out`，再运行 `python scripts/local_supply.py --server <可信程序> --model <本地GGUF> --requests <请求文件> --out <新目录>`，最后用 `--llm host --llm-responses <新目录>/answers.json` 审查同一工程。默认使用第一轮按章节选行，添加 `--paired` 可显式开启逐行换序。该辅助脚本只产生输入供电电压候选，不补电流和功耗。请核对厂商版本、封装、适用引脚及板级工况。
