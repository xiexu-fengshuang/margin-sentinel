# 模型厂商验证记录（Vendor runs）

赛事「模型接入与兼容性」要求：使用模型的作品至少验证一家厂商，并注明模型名称及版本，附测试样例、预期结果和运行命令；同一作品版本、同一组测试样例验证不同厂商，实测通过的厂商越多，兼容性加分越多。

本仓库提供了**厂商无关适配层**与**一键验证脚本**，但本机没有可用的厂商 API Key，因此目前**尚未产生真实厂商运行记录**。`docs/HOST_RUN.md` 是宿主 Agent 模式的手册抽取闭环，`fixtures/` 是离线合成样本，二者都不能冒充真实厂商调用。请按下述步骤用你自己的 Key 完成至少一次真实运行，并把生成的 JSON 记录提交到 `docs/vendor-runs/`。

## 1. 支持的厂商与模式

| `--llm` | API | 默认模型 | Key 环境变量 | 说明 |
| --- | --- | --- | --- | --- |
| `openai` | OpenAI Chat Completions | `gpt-4o-mini` | `MARGIN_LLM_API_KEY` | 也适用于任何 OpenAI 兼容网关；用 `--llm-base-url` 指向自建端点 |
| `deepseek` | DeepSeek（OpenAI 兼容） | `deepseek-chat` | `DEEPSEEK_API_KEY` | 请求体与 OpenAI 相同，报告来源记为 `llm-deepseek` |
| `anthropic` | Anthropic Messages API | `claude-sonnet-4-5` | `ANTHROPIC_API_KEY` | 使用 `x-api-key` 与 `anthropic-version: 2023-06-01` |
| `google` | Gemini generateContent | `gemini-2.5-flash` | `GEMINI_API_KEY` | Key 只放在请求 URL，报告中不记录 |
| `host` | 无外部调用 | 宿主 Agent | 无 | CLI 写请求 JSON，宿主回填响应 JSON |
| `fixture` | 无外部调用 | 离线样本 | 无 | 只用于测试，明确标记 `llm-fixture` |

模型名称只是默认值，**提交时必须用 `--model` 传入实际调用的精确名称/版本**（例如厂商控制台里的 `gpt-4o-mini-2024-07-18`、`claude-sonnet-4-5-20250929`、`gemini-2.5-flash-001`）。

## 2. 测试样例与预期结果

- 数据：`fixtures/datasheets/C181692.txt`，IP5306 手册第 6/7/8 节的真实摘录（非合成）。
- 预期：`voltage_max_v = 6.0`（第 6 节极限参数 `VIN = -0.3 ~ 6 V` 的上限），`power_w` 与 `current_rating_a` 为 `null`，并给出可复核的原文 `evidence`。
- 验证阈值：`6.0 V ± 0.01 V`；同时记录整改建议改写是否成功。
- 脚本退出码：`0` 通过；`1` 调用成功但数值不符合预期；`2` 缺少 Key / 文件 / 参数。

## 3. 运行命令

```bash
# 任选一家；下面以 Anthropic 为例
export ANTHROPIC_API_KEY='...'
python3 scripts/verify_vendor.py \
  --vendor anthropic \
  --model claude-sonnet-4-5-20250929

# OpenAI 兼容网关（含自建/中转）
export MARGIN_LLM_API_KEY='...'
python3 scripts/verify_vendor.py \
  --vendor openai --model gpt-4o-mini-2024-07-18 \
  --llm-base-url https://api.openai.com/v1

# DeepSeek
export DEEPSEEK_API_KEY='...'
python3 scripts/verify_vendor.py --vendor deepseek --model deepseek-chat

# Google Gemini
export GEMINI_API_KEY='...'
python3 scripts/verify_vendor.py --vendor google --model gemini-2.5-flash

# 自建网关 / 非默认环境变量
python3 scripts/verify_vendor.py --vendor openai --model my-model \
  --llm-base-url https://gateway.example.com/v1 \
  --api-key-env MY_GATEWAY_KEY
```

脚本会：

1. 读取真实手册摘录，计算 SHA-256；
2. 调用厂商 API 做一次手册抽取（以及一次整改建议改写，`--no-suggestion` 可跳过）；
3. 解析 `voltage_max_v`，与 6.0 V 比较；
4. 写出 `docs/vendor-runs/<vendor>-<model>-<UTC时间>.json`，包含厂商、模型、端点（不含 Key）、命令、手册哈希、耗时、原始返回、证据、置信度、校验结果和错误（若有）。

示例记录摘要：

```json
{
  "ok": true,
  "record": "docs/vendor-runs/anthropic-claude-sonnet-4-5-20250929-20261205T120000Z.json",
  "vendor": "anthropic",
  "model": "claude-sonnet-4-5-20250929",
  "voltage_max_v": 6.0,
  "expected_voltage_max_v": 6.0,
  "latency_ms": 1234.5,
  "error": null
}
```

## 4. 在完整流水线中使用厂商模型

```bash
export ANTHROPIC_API_KEY='...'
margin-sentinel scan \
  --project /path/to/MyBoard.eprj3 \
  --config configs/default.json \
  --llm anthropic \
  --llm-model claude-sonnet-4-5-20250929 \
  --rewrite-suggestions \
  --out reports --report-name myboard
```

- 扫描时只会为**存在手册文件**的器件发起抽取请求（`fixtures/datasheets/<料号>.{txt,md,pdf}`）；没有手册文件时不会凭空调用模型。
- `--rewrite-suggestions` 会把每个非通过项的 finding JSON 发给厂商改写建议；含保密设计时请改用 `host` 模式，或先脱敏。
- 报告 JSON 的 `llm` 字段会记录 `vendor`、`model`、`endpoint`、每次抽取的来源、证据、置信度和 `applied` 字段；Markdown 头部也会显示厂商/模型。

## 5. 记录与合规

- `docs/vendor-runs/` 只保存运行记录，不保存 API Key、完整厂商 PDF 或上游工程文件。目录说明和字段解释见 [`docs/vendor-runs/README.md`](vendor-runs/README.md)。
- 每个厂商只计一次；同一作品版本、同一测试样例下实测通过即可。
- 如果厂商返回 `null` 或数值不符，不要改写记录；保留失败证据并换模型/提示词后重跑，或改用 `host` 模式。
- 记录生成后，在 `README.md` 的「模型厂商验证」表和提交材料中写明厂商、模型版本、命令和结果。

## 6. 当前状态

| 厂商 | 适配器 | 单元测试（本地 mock HTTP） | 真实厂商运行 |
| --- | --- | --- | --- |
| OpenAI 兼容 | 已实现 | 通过 | 待用户提供 Key |
| DeepSeek | 已实现 | 通过 | 待用户提供 Key |
| Anthropic | 已实现 | 通过 | 待用户提供 Key |
| Google Gemini | 已实现 | 通过 | 待用户提供 Key |
| 宿主 Agent | 已实现 | 通过 | 已完成（`docs/HOST_RUN.md`，不计厂商） |
| 离线 fixture | 已实现 | 通过 | 不计厂商 |
