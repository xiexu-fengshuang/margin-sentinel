# 模型厂商验证记录（Vendor runs）

赛事「模型接入与兼容性」要求：使用模型的作品至少验证一家厂商，并注明模型名称及版本，附测试样例、预期结果和运行命令；同一作品版本、同一组测试样例验证不同厂商，实测通过的厂商越多，兼容性加分越多。

本仓库提供了**厂商无关适配层**与**一键验证脚本**。2026-12-05 已完成 6 条真实 API 运行记录，其中厂商模式 3 条：DeepSeek `deepseek-chat` 直连；Anthropic `claude-sonnet-4.5` 与 Google Gemini `gemini-3.1-pro` 经用户提供的 `eazydata.org` 中转。另有 OpenAI 兼容入口 3 条：`--vendor openai` 经 `https://eazydata.org/v1` 调用 `grok-4.7`（xAI）、`gpt-5.6-terra`（OpenAI）、`glm-5`（智谱），记录 `vendor` 字段为 `openai`，只证明 OpenAI 兼容适配器与该中转入口可用，不等同于上述厂商原生协议验证。`docs/HOST_RUN.md` 是宿主 Agent 模式的手册抽取闭环，`fixtures/` 是离线合成样本，二者都不能冒充真实厂商调用。请按下述步骤继续补充其他厂商，并把生成的 JSON 记录提交到 `docs/vendor-runs/`。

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
- 预期：`voltage_max_v = 6.0`（第 6 节极限参数 `VIN = -0.3 ~ 6 V` 的上限），`power_w` 为 `null`，并给出可复核的原文 `evidence`。`current_rating_a` 不参与 `ok` 判定，也不进入电流规则：模型可能把推荐工作条件的典型负载电流（本次为 2.4 A）当作额定值返回。新版本要求 `source_section` 指向绝对最大额定值章节，但即使通过校验也只保留为元数据；额定电流以器件属性/`part_ratings` 为准。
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
- 报告 JSON 的 `llm` 字段会记录 `vendor`、`model`、`endpoint`、每次抽取的来源、证据、置信度、`applied` / `rejected`；`current_rating_a` 只保留在 `values` 元数据中，`rejected.current_rating_a` 说明未采用原因（`extraction_current_not_used` / `missing_source_section` / `section_not_absolute_maximum` / `limit_class_not_absolute_maximum` / `invalid_value`）。Markdown 头部也会显示厂商/模型。

## 5. 记录与合规

- 2026-12-05 的 6 条记录为 legacy schema `1.0`：`extraction` 中没有 `source_section` / `limit_class`，未重跑；当前脚本写出的新记录为 schema `1.1`，增加这两个字段，但 `ok` 语义不变（只看 `voltage_max_v`），抽取电流仍不参与判定。
- `docs/vendor-runs/` 只保存运行记录，不保存 API Key、完整厂商 PDF 或上游工程文件。目录说明和字段解释见 [`docs/vendor-runs/README.md`](vendor-runs/README.md)。
- 每个厂商只计一次；同一作品版本、同一测试样例下实测通过即可。
- 如果厂商返回 `null` 或数值不符，不要改写记录；保留失败证据并换模型/提示词后重跑，或改用 `host` 模式。
- 记录生成后，在 `README.md` 的「模型厂商验证」表和提交材料中写明厂商、模型版本、命令和结果。

## 6. 当前状态

| 厂商 | 适配器 | 单元测试（本地 mock HTTP） | 真实厂商运行 |
| --- | --- | --- | --- |
| OpenAI 兼容 | 已实现 | 通过 | **已完成（经 `eazydata.org` OpenAI 兼容入口）**：`grok-4.7`、`gpt-5.6-terra`、`glm-5`，2026-12-05，三条记录均 `ok=true`（22886.2 / 17574.2 / 17946.5 ms）；`vendor=openai`，不代表 xAI/智谱原生协议已验证 |
| DeepSeek | 已实现 | 通过 | **已完成（直连）**：`deepseek-chat`，2026-12-05，`deepseek-deepseek-chat-20261205T083042Z.json`（`ok=true`，1332.4 ms） |
| Anthropic | 已实现 | 通过 | **已完成（中转）**：`claude-sonnet-4.5`，2026-12-05，`anthropic-claude-sonnet-4.5-20261205T113319Z.json`（`ok=true`，6618.0 ms） |
| Google Gemini | 已实现 | 通过 | **已完成（中转）**：`gemini-3.1-pro`，2026-12-05，`google-gemini-3.1-pro-20261205T113338Z.json`（`ok=true`，18901.1 ms） |
| 宿主 Agent | 已实现 | 通过 | 已完成（`docs/HOST_RUN.md`，不计厂商） |
| 离线 fixture | 已实现 | 通过 | 不计厂商 |

### 6.1 DeepSeek 实跑记录（2026-12-05）

- 命令：`python3 scripts/verify_vendor.py --vendor deepseek --model deepseek-chat`
- 结果：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 1332.4 ms，`error=null`
- 记录：[`vendor-runs/deepseek-deepseek-chat-20261205T083042Z.json`](vendor-runs/deepseek-deepseek-chat-20261205T083042Z.json)
- 证据：`端口输入电压范围 VIN -0.3 ~ 6 V; 负载电流 I 0 2.4 A`
- 模型说明：DeepSeek `/models` 当前列出 `deepseek-flash`、`deepseek-v4-pro`；`deepseek-chat` 作为兼容别名调用成功，记录中的 `model` 为请求值。若评审要求控制台快照名，可用 `--model deepseek-v4-pro` 对同样例追加记录。
- 注意：`current_rating_a` 返回 2.4 A，来自推荐工作条件的典型负载电流，不是绝对最大值；`ok` 不校验该字段，抽取值现在只作元数据保留、不参与判定。

### 6.2 Anthropic 与 Gemini 中转实跑记录（2026-12-05）

两条记录均通过用户提供的 `eazydata.org` 中转端点调用，**不是厂商直连**；记录中的 `vendor` / `endpoint` 按实际适配器与请求地址填写，`model` 为中转请求值。

- Anthropic 命令：`python3 scripts/verify_vendor.py --vendor anthropic --llm-base-url https://eazydata.org/v1 --model claude-sonnet-4.5 --api-key-env RELAY_API_KEY`（Key 仅通过环境变量传入）
- Anthropic 结果：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 6618.0 ms，`error=null`；记录 [`vendor-runs/anthropic-claude-sonnet-4.5-20261205T113319Z.json`](vendor-runs/anthropic-claude-sonnet-4.5-20261205T113319Z.json)
- Gemini 命令：`python3 scripts/verify_vendor.py --vendor google --llm-base-url https://eazydata.org/v1beta --model gemini-3.1-pro --api-key-env RELAY_API_KEY`（Key 仅通过环境变量传入）
- Gemini 结果：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 18901.1 ms，`error=null`；记录 [`vendor-runs/google-gemini-3.1-pro-20261205T113338Z.json`](vendor-runs/google-gemini-3.1-pro-20261205T113338Z.json)
- 证据：两条记录均引用 `fixtures/datasheets/C181692.txt` 的“端口输入电压范围 VIN -0.3 ~ 6 V”；`current_rating_a=2.4 A` 是推荐工作条件的典型负载电流，不作为绝对最大值使用；这些值现在只作元数据保留、不参与判定。
- 说明：中转经 Cloudflare 前置时会拦截 `Python-urllib/*` 默认 UA；仓库 HTTP 请求默认发送 `User-Agent: margin-sentinel/<版本>`，可用 `llm.user_agent` 覆盖。

### 6.3 OpenAI 兼容入口实跑记录（2026-12-05）

三条记录均通过用户提供的 `eazydata.org` OpenAI 兼容入口调用，**不是各厂商原生协议直连**；记录中的 `vendor` 为实际适配器名 `openai`，`model` 为中转请求的模型 ID，不能据此宣称对应厂商原生协议已验证。

- 公共参数：`--vendor openai --llm-base-url https://eazydata.org/v1 --api-key-env RELAY_API_KEY --timeout 180`（Key 仅通过环境变量传入）
- xAI `grok-4.7`：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 22886.2 ms，`error=null`；记录 [`vendor-runs/openai-grok-4.7-20261205T114245Z.json`](vendor-runs/openai-grok-4.7-20261205T114245Z.json)
- OpenAI `gpt-5.6-terra`：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 17574.2 ms，`error=null`；记录 [`vendor-runs/openai-gpt-5.6-terra-20261205T114303Z.json`](vendor-runs/openai-gpt-5.6-terra-20261205T114303Z.json)
- 智谱 `glm-5`：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 17946.5 ms，`error=null`；记录 [`vendor-runs/openai-glm-5-20261205T114321Z.json`](vendor-runs/openai-glm-5-20261205T114321Z.json)
- 证据：三条记录均引用 `fixtures/datasheets/C181692.txt` 的“端口输入电压范围 VIN -0.3 ~ 6 V”；`current_rating_a=2.4 A` 是推荐工作条件的典型负载电流，不作为绝对最大值使用；这些值现在只作元数据保留、不参与判定。
- 说明：该入口同样要求非 `Python-urllib/*` 的 User-Agent，仓库默认 `margin-sentinel/<版本>` 已满足；模型 ID 与可用性由中转决定。

以上 6 条记录只证明对应端点上的鉴权、请求/响应解析和电压抽取通过；Anthropic / Gemini 两条与 3 条 OpenAI 兼容记录均经 `eazydata.org` 中转，不代表厂商直连，也不代表所有器件都已验证。
