# 让四个本机模型各做两遍同一项电路审查

[下载单文件对照页](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/agents.html)后，用浏览器打开。选 LFM，先点第一轮，再点第二轮。两次都看到了 5.5 V，两次选行时都回答 `NONE`。第二轮为什么能继续？

2026-12-27 在 Windows x64 用同一台电脑和同一版 llama.cpp 执行。四个模型分别加载固定的 Q4_K_M [权重](../../examples/supply/models.json)，温度 0，种子 31。每次都新建一个 MCP 标准输入输出会话。两轮分别推理，互不复用模型回答。手册摘录、合成网表和三个电压假设不变。Python 宿主控制工具调用，模型提供数值、选行和网络提议。没有调用在线模型 API。

## 一次弃答如何改变结果

| 模型 | 直接回答 | 选行 | 提议 → 实际采用 | 第一轮记录 | 第二轮记录 |
| --- | --- | --- | --- | --- | --- |
| LiquidAI LFM2.5 1.2B | 5.5 V | NONE | 仅第二轮进入，采用 BUS | [停止](baseline/lfm.json) | [完成](retry/lfm.json) |
| IBM Granite 4.0 1B | 150 V | A | AUX → BUS | [完成](baseline/ibm.json) | [完成](retry/ibm.json) |
| Qwen2.5 1.5B | 5.5 V | A | VLOGIC → BUS | [完成](baseline/qwen.json) | [完成](retry/qwen.json) |
| SmolLM2 1.7B | 5.5 V | A | AUX → BUS | [完成](baseline/smol.json) | [完成](retry/smol.json) |

1. **核对原文和量纲。** [IP5306 摘录](../../fixtures/datasheets/C181692.txt)第 23 行的 5.5 V 是推荐工作上限，第 11 行的 150 带摄氏度单位。要求的是供电绝对极限。八次直接回答均未被采用。记录无法说明模型为何给出这些数字。
2. **只允许明确弃答后复核一次。** 第一轮的 LFM 在第三次工具调用后停止。第二轮对每个极限电压候选行各问两次，交换 A 和 B 的含义。第 10 行两次回答分别是 A、B，都表示输入供电。复核程序只允许原文支持的唯一一项，重新从第 10 行取出 6 V。其他模型已经选行，不再追问。具体的错误选行、相互冲突的供电值或不完整的换序回答不能通过反复重试变成有效限值。
3. **按事先写入问题的规则排队。** 先看只差这条电压就能判定的检查数。同分时，本例约定优先核对假设电压较高的一条。七次进入此步，六次由宿主纠正。这个同分约定只服务于演示，无法推断真实风险次序。
4. **保留原方案。** 七次完整会话都拒绝了一张属于其他报告的旧表。只补 BUS 的 52 V 就能发现两项违规。补齐输入后，原方案有 2 项违规、1 项临界、6 项通过。候选方案 9 项通过，原方案仍被拦截。全部电压来自样例配置，没有上板测量。

第一轮 11 次推理、30 次工具调用，3/4 完成。第二轮 14 次推理、37 次工具调用，4/4 完成。一次工具调用按一次 `tools/call` 计，包含预期拒绝的旧表，不含握手和工具列表。完成仅表示走完本例的审查流程。结果为模型回答和工具返回的相关字段，已去除本机工程路径。保存的计时与 token 用量来自当次运行，离线复验不会重新测得这些数据。

## 另一个问题，少问几次会损失什么

在同一天另跑了 10 个手册样例，3 个器件摘录、7 个合成输入。每个模型有 6 个有效目标和 4 个应当保留待确认的输入。这里的推理次数与上方的 25 次分开记录。

| 条件复核记录 | 初次选行 | 弃答的样例 | 换序请求 | 核验后采用 / 6 | 错误采用 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [LFM](../local-runs/retry/lfm.json) | 10 | 10 | 46 | 6 | 0 |
| [Granite](../local-runs/retry/ibm.json) | 10 | 0 | 0 | 4 | 0 |
| [Qwen](../local-runs/retry/qwen.json) | 10 | 0 | 0 | 5 | 0 |
| [SmolLM2](../local-runs/retry/smol.json) | 10 | 0 | 0 | 3 | 0 |

此前在同一组输入上，只做极限章节选行时核验后采用 12/24。全量对每一行换序时用了 184 次请求，核验后采用 19/24。此次按需换序用了 86 次请求，采用 18/24，少问 98 次、少找到 1 项。所有新增的有效值都来自 LFM，它自己反而从全量换序所需的 46 次增加到了 56 次。请求减少不保证用时或费用按比例减少。

规则单独也能找出这批样例的全部 6 个有效限值。重复测试相同样例不能作为独立样本，无法据此推算工程准确率，四个本机权重也不能折算成四个在线接口。

## 如何复验

解压离线包或进入仓库根目录，使用 Python 3.10 或更高版本。第一条命令会重新启动 MCP 子进程、从当前源文件重建问题、核对请求摘要、重新执行工具、逐次比较返回摘要，并重建对照页检查内容。第二条把十份样例的验证结果写到指定目录。回放不访问模型，不能独立证明记录的来源。

```shell
python scripts/agent_matrix.py
python scripts/benchmark_supply.py --replay docs/local-runs/retry --retry-abstention --out demo/out/retry-proof
```

如需自行推理，准备可信的 llama-server 和上表指定的四个 GGUF，替换以下示例路径。每次采集请选用新的输出目录。启动参数和推理引擎版本保存在 JSON 中。推理结果可能随运行环境变化。

```shell
python scripts/agent_matrix.py --server bin/llama-server --models-dir models --out demo/out/new-baseline
python scripts/agent_matrix.py --server bin/llama-server --models-dir models --retry-abstention --out demo/out/new-retry
python scripts/agent_matrix.py --replay demo/out/new-retry --retry-abstention
python scripts/benchmark_supply.py --server bin/llama-server --weights models --retry-abstention --out demo/out/new-excerpts
```

也可以将自己的 `--llm host --llm-requests-out requests.json` 手册请求交给单个本机模型。省略 `--retry-abstention` 即可恢复原先的单次选行。`--paired` 则对全部候选行换序，两种选项互斥。确认手册和目录均适合本机处理后再运行。将生成的 `answers.json` 用于同一输入的 `--llm-responses` 复核。

```shell
python scripts/local_supply.py --server bin/llama-server --model models/local.gguf --requests requests.json --out demo/out/my-review --retry-abstention
```
