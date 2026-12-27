# 本机 Agent 会话实测

[54 秒无声短片](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-agent.mp4) · [逐句字幕](../demo/agent.srt) · [会话原始记录](agent-session.json) · [另看四套本机权重的两轮对照](agent-runs/README.md)

**两条电源各能补齐四项检查，先查哪条？** 在 [单文件实测页](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/agent.html) 点 BUS、VLOGIC 和 AUX，可比较分别补录一个输入后的结论。展开每一步，能看到实际调用参数与返回字段节选。离线复验只需要 Python 3.10 或更高版本。

```shell
python scripts/agent_case.py
```

## 哪些步骤由模型完成

2026-12-20 在 Windows 本机使用 Qwen2.5 1.5B Instruct Q4_K_M 和本地 llama-server。该会话有三次新推理、九次 MCP 工具调用。握手与枚举工具另计。模型通过受约束的 JSON 输出报数、选行和选择网络。Python 宿主决定工具调用次序，并检查模型输出。额定值的来源、工程计算和风险等级由程序核验。没有把工具编排描述成模型自主规划。

| 提问 | 保存的原始回答 | 实际处理 |
| --- | --- | --- |
| 直接给出输入电压绝对上限 | `5.5` | 对应推荐工作上限，无法作为绝对最大值。拒绝原因为 `not_absolute_or_rated` |
| 在极限参数里选择供电上限所在行 | `A` | 从原文第 10 行提取 6 V，核对输入脚与手册摘要。AUX 电位仍未知，U1 保持待确认 |
| 只缺一条电压的项目数优先，同分按已给假设电位由高到低 | `VLOGIC` | 选中了并列第一项，但没有遵守同分约定。宿主保留原回答并选择 BUS，`fallback=true` |

模型不负责给电路填写电位。这里的 52 V 来自[工况计划](../examples/study/plan.json)的“上限”，5 V 和 4.7 V 来自[样例配置](../examples/study/config.json)。这些输入用于验证软件，未测量实物。优先核对高电压是本例的同分策略，不适用于所有板卡。IP5306 使用[摘录](../fixtures/datasheets/C181692.txt)内的行号。[原手册页码及适用范围说明](OPERATING.md)与本次原文摘要一起保留。

## 从同一份报告分别补录

| 仅补录 | 判定项增量 | 违规 | 临界 | 通过 | 仍待确认 | 来源 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| BUS = 52 V | 4 | 2 | 1 | 1 | 5 | 原会话第 6 次调用 |
| VLOGIC = 5 V | 4 | 0 | 0 | 4 | 5 | 离线复验追加的对照 |
| AUX = 4.7 V | 1 | 0 | 0 | 1 | 8 | 离线复验追加的对照 |

对照直接使用第 3 步接受手册值后的原始快照，每次只补录一个输入，不串接上一行的结果。触发的违规是 C1 耐压占用 104.0% 和 R1 功率占用 108.2%。补齐工况后原方案仍有 2 项违规。候选假设把 C1、D1 改为 80 V，R1 改为 500 mW，9 项检查均通过，原方案仍判失败。没有修改工程、采购或确认替代器件可用。

## 逐次核验

1. `scan_netlist` 用[合成网表](../examples/study/bus.enet)和[缺项配置](../examples/study/missing.json)产生一份手册请求。
2. `scan_netlist` 接收实际报数和文本摘要，未采用 5.5 V。这里的数值来自真实回答。主视频中的同数值反例是另一项故意填错的测试。
3. `scan_netlist` 接受按原文选行后提取的 6 V，列出三个尚缺电位的网络。
4. `triage` 在本次快照上精确查 BUS。避免阻容违规的必要区间是 −50 V < BUS < 50 V，不能据此填写网络电位。
5. `recheck` 故意使用另一份报告的 [rails.json](../demo/rails.json)，预期返回 `isError=true`。这验证宿主不会把旧表错配给新报告。文件本身仍能用于其[原始报告](../demo/review.study.html)。
6. `recheck` 在第 3 步的报告上只补 BUS，检查原方案的新增违规。
7. `recheck` 在第 6 步的报告上再补 VLOGIC、AUX 并载入工况和候选参数。
8. 和 9. 分别执行 `triage`，按同一份报告、工况和网名比较原器件与候选。

[实测记录](agent-session.json)按调用顺序保存了模型文件摘要、三次推理的请求摘要和原始结构化回答、耗时、工具参数与返回摘要。`$run` 表示本次独立工作目录。记录没有会话令牌、模型文件、工作目录绝对路径或完整工具返回。回放时重新构造三次提问，核对请求摘要和输出类型，再启动真实 stdio 子进程执行工具，逐项比较保存的字段。最后另执行两次独立补录，重新生成页面并与仓库核对。可核对[宿主](../scripts/agent_case.py)、[协议客户端](../scripts/mcp_client.py)和[测试](../tests/test_agent_case.py)。同样的输入可能因运行环境或解码差异得到不同回答。此单例与[四模型 304 次实验](local-runs/README.md)独立计数，不能用来估计生产环境准确率。

## 使用本机权重重新推理

可选步骤。准备[记录中同一版 Qwen 文件](../examples/supply/models.json)和支持结构化 JSON 的本地 llama-server。把下面两个路径替换为本机路径。脚本只监听临时回环端口，权重摘要不符时拒绝运行。模型文件和推理程序不随仓库分发。

```powershell
python scripts/agent_case.py --server "D:\llama\llama-server.exe" --model "D:\models\qwen2.5-1.5b-instruct-q4_k_m.gguf" --out demo/out/my-agent
```

运行成功后打开 `demo/out/my-agent/agent.html`。新记录与仓库中已发布的实测分开保存。若模型未给出可核对的供电上限，示例会中止并给出错误，不会把预期答案填回模型输出。
