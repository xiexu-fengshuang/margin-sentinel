# 模型厂商验证记录（Vendor runs）

赛事「模型接入与兼容性」要求：使用模型的作品至少验证一家厂商，并注明模型名称及版本，附测试样例、预期结果和运行命令；同一作品版本、同一组测试样例验证不同厂商，实测通过的厂商越多，兼容性加分越多。

本仓库提供**厂商无关适配层**（注册表 + 4 种线路协议）与**一键验证脚本**。汇总表 [`docs/vendor-runs/SUMMARY.md`](vendor-runs/SUMMARY.md) 由脚本自动生成，区分直连、中转与本地，并列出尚未实测的厂商。

**当前状态（2026-12-10）**：已实现 19 个厂商适配器（15 家模型厂商 + 3 家推理服务商 + 1 个本地运行时），全部通过本地 mock HTTP 测试；真实 API 运行仍是 2026-12-05 的 6 条 `ok=true` 记录（DeepSeek 直连 1 条，经 `eazydata.org` 中转 5 条），其余厂商需要提供密钥后补跑。适配器已实现**不等于**厂商已实测，提交材料只按 `docs/vendor-runs/` 里的记录计数。

`docs/HOST_RUN.md` 是宿主 Agent 模式的手册抽取闭环，`fixtures/` 是离线合成样本，二者都不能冒充真实厂商调用。

## 1. 支持的厂商与模式

`margin-sentinel vendors` 输出同一份注册表（JSON）；下表是它的可读版本。

| `--llm` | 厂商 | 协议 | 默认模型 | Key 环境变量 | 类型 |
| --- | --- | --- | --- | --- | --- |
| `openai` | OpenAI | OpenAI 兼容 | `gpt-4o-mini` | `MARGIN_LLM_API_KEY` | 模型厂商 |
| `deepseek` | DeepSeek 深度求索 | OpenAI 兼容 | `deepseek-chat` | `DEEPSEEK_API_KEY` | 模型厂商 |
| `anthropic` | Anthropic Claude | Anthropic Messages | `claude-sonnet-4-5` | `ANTHROPIC_API_KEY` | 模型厂商 |
| `google` | Google Gemini | Gemini `generateContent` | `gemini-2.5-flash` | `GEMINI_API_KEY` | 模型厂商 |
| `xai` | xAI Grok | OpenAI 兼容 | `grok-4` | `XAI_API_KEY` | 模型厂商 |
| `qwen` | 阿里云百炼 通义千问 | OpenAI 兼容 | `qwen-plus` | `DASHSCOPE_API_KEY` | 模型厂商 |
| `moonshot` | Moonshot 月之暗面 Kimi | OpenAI 兼容 | `moonshot-v1-8k` | `MOONSHOT_API_KEY` | 模型厂商 |
| `zhipu` | 智谱 GLM | OpenAI 兼容 | `glm-4-plus` | `ZHIPU_API_KEY` | 模型厂商 |
| `minimax` | MiniMax | OpenAI 兼容 | `MiniMax-Text-01` | `MINIMAX_API_KEY` | 模型厂商 |
| `baichuan` | 百川智能 | OpenAI 兼容 | `Baichuan4-Air` | `BAICHUAN_API_KEY` | 模型厂商 |
| `stepfun` | 阶跃星辰 | OpenAI 兼容 | `step-2-mini` | `STEPFUN_API_KEY` | 模型厂商 |
| `hunyuan` | 腾讯混元 | OpenAI 兼容 | `hunyuan-turbos-latest` | `HUNYUAN_API_KEY` | 模型厂商 |
| `spark` | 讯飞星火 | OpenAI 兼容 | `generalv3.5` | `SPARK_API_KEY` | 模型厂商 |
| `mistral` | Mistral AI | OpenAI 兼容 | `mistral-small-latest` | `MISTRAL_API_KEY` | 模型厂商 |
| `cohere` | Cohere | Cohere v2 chat | `command-a-03-2025` | `COHERE_API_KEY` | 模型厂商 |
| `groq` | Groq | OpenAI 兼容 | `llama-3.3-70b-versatile` | `GROQ_API_KEY` | 推理服务商 |
| `together` | Together AI | OpenAI 兼容 | `meta-llama/Llama-3.3-70B-Instruct-Turbo` | `TOGETHER_API_KEY` | 推理服务商 |
| `siliconflow` | 硅基流动 | OpenAI 兼容 | `Qwen/Qwen2.5-72B-Instruct` | `SILICONFLOW_API_KEY` | 推理服务商 |
| `ollama` | Ollama 本地 | OpenAI 兼容 | `qwen2.5:7b` | 无（免密钥） | 本地运行时 |
| `host` | 宿主 Agent | 无外部调用 | — | 无 | CLI 写请求 JSON，宿主回填响应 JSON |
| `fixture` | 离线样本 | 无外部调用 | — | 无 | 只用于测试，明确标记 `llm-fixture` |

- 「推理服务商」托管开源权重模型，**不计为模型厂商**；「本地运行时」用于离线环境，也不计入厂商兼容性。
- 模型名称只是默认值，**提交时必须用 `--model` 传入实际调用的精确名称/版本**（例如厂商控制台里的 `gpt-4o-mini-2024-07-18`、`claude-sonnet-4-5-20250929`、`gemini-2.5-flash-001`）。
- 新增一个使用既有协议的厂商只需在 `margin_sentinel/llm.py` 的注册表里加一条记录；`tests/test_vendor_registry.py` 会自动覆盖它。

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

# OpenAI 兼容网关（含自建/中转）；中转调用别家模型时显式标注模型厂商
export MARGIN_LLM_API_KEY='...'
python3 scripts/verify_vendor.py \
  --vendor openai --model grok-4.7 \
  --llm-base-url https://eazydata.org/v1 \
  --model-vendor "xAI Grok"

# 国内厂商（各自的环境变量见上表）
export DASHSCOPE_API_KEY='...'
python3 scripts/verify_vendor.py --vendor qwen --model qwen-plus

# 本地运行时（无需密钥，先 ollama pull 对应模型）
python3 scripts/verify_vendor.py --vendor ollama --model qwen2.5:7b
```

一次补齐多家厂商（同一份样例、同一预期）：

```bash
python3 scripts/verify_matrix.py --dry-run          # 只列计划与缺失的密钥，不发请求
python3 scripts/verify_matrix.py                    # 跑所有已提供密钥的厂商，并重写 SUMMARY.md
python3 scripts/verify_matrix.py --only qwen,zhipu  # 只跑指定厂商
python3 scripts/verify_matrix.py --summarize-only   # 不发请求，只按现有记录重写汇总表
```

矩阵在 [`scripts/vendor_matrix.json`](../scripts/vendor_matrix.json)：只写厂商、模型、端点与环境变量名，密钥始终从环境变量读取。

`verify_vendor.py` 会：

1. 读取真实手册摘录，计算 SHA-256；
2. 调用厂商 API 做一次手册抽取（以及一次整改建议改写，`--no-suggestion` 可跳过）；
3. 解析 `voltage_max_v`，与 6.0 V 比较；
4. 写出 `docs/vendor-runs/<vendor>-<model>-<UTC时间>.json`，包含厂商、精确模型、端点、协议、传输方式、模型厂商、命令、手册哈希、耗时、原始返回、证据、置信度、校验结果和错误（若有）。

字段说明见 [`docs/vendor-runs/README.md`](vendor-runs/README.md)；示例记录摘要：

```json
{
  "ok": true,
  "record": "docs/vendor-runs/anthropic-claude-sonnet-4-5-20250929-20261210T120000Z.json",
  "vendor": "anthropic",
  "protocol": "anthropic",
  "transport": "direct",
  "model_vendor": "Anthropic Claude",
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
- 报告 JSON 的 `llm` 字段会记录 `vendor`、`vendor_label`、`protocol`、`model`、`endpoint`、每次抽取的来源、证据、置信度、`applied` / `rejected`；`current_rating_a` 只保留在 `values` 元数据中，`rejected.current_rating_a` 说明未采用原因（`extraction_current_not_used` / `missing_source_section` / `section_not_absolute_maximum` / `limit_class_not_absolute_maximum` / `invalid_value`）。Markdown 头部也会显示厂商/模型/协议。

## 5. 记录与合规

- 2026-12-05 的 6 条记录为 legacy schema `1.0`：`extraction` 中没有 `source_section` / `limit_class`，也没有 `protocol` / `transport` / `model_vendor`，未重跑；当前脚本写出的新记录为 schema `1.2`，但 `ok` 语义不变（只看 `voltage_max_v`），抽取电流仍不参与判定。
- 汇总表对旧记录按 `endpoint` 主机推断传输方式（标为"端点推断"）；`docs/vendor-runs/annotations.json` 只补充模型厂商，不能把中转写成直连。
- `docs/vendor-runs/` 只保存运行记录，不保存 API Key、完整厂商 PDF 或上游工程文件。
- 每个厂商只计一次；同一作品版本、同一测试样例下实测通过即可。
- 如果厂商返回 `null` 或数值不符，不要改写记录；保留失败证据并换模型/提示词后重跑，或改用 `host` 模式。
- 记录生成后，运行 `python3 scripts/verify_matrix.py --summarize-only` 刷新汇总表，并在 `README.md` 的「模型厂商验证」表和提交材料中写明厂商、模型版本、命令和结果。

## 6. 当前状态

| 厂商 | 适配器 | 单元测试（本地 mock HTTP） | 真实厂商运行 |
| --- | --- | --- | --- |
| OpenAI 兼容 | 已实现（16 个厂商共用） | 通过 | **已完成（经 `eazydata.org` OpenAI 兼容入口）**：`grok-4.7`、`gpt-5.6-terra`、`glm-5`，2026-12-05，三条记录均 `ok=true`（22886.2 / 17574.2 / 17946.5 ms）；`vendor=openai`，不代表 xAI/智谱原生协议已验证 |
| DeepSeek | 已实现 | 通过 | **已完成（直连）**：`deepseek-chat`，2026-12-05，`deepseek-deepseek-chat-20261205T083042Z.json`（`ok=true`，1332.4 ms） |
| Anthropic | 已实现 | 通过 | **已完成（中转）**：`claude-sonnet-4.5`，2026-12-05，`anthropic-claude-sonnet-4.5-20261205T113319Z.json`（`ok=true`，6618.0 ms） |
| Google Gemini | 已实现 | 通过 | **已完成（中转）**：`gemini-3.1-pro`，2026-12-05，`google-gemini-3.1-pro-20261205T113338Z.json`（`ok=true`，18901.1 ms） |
| Cohere | 已实现（v2 chat 原生协议） | 通过 | 未实测（需 `COHERE_API_KEY`） |
| xAI / 阿里云百炼 / Moonshot / 智谱 / MiniMax / 百川 / 阶跃星辰 / 腾讯混元 / 讯飞星火 / Mistral | 已实现 | 通过 | 未实测（需各自密钥） |
| Groq / Together AI / 硅基流动 | 已实现 | 通过 | 未实测（推理服务商，不计为模型厂商） |
| Ollama | 已实现（免密钥） | 通过 | 未实测（需本机 `ollama serve` 与模型） |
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
- 证据：两条记录均引用 `fixtures/datasheets/C181692.txt` 的"端口输入电压范围 VIN -0.3 ~ 6 V"；`current_rating_a=2.4 A` 是推荐工作条件的典型负载电流，不作为绝对最大值使用；这些值现在只作元数据保留、不参与判定。
- 说明：中转经 Cloudflare 前置时会拦截 `Python-urllib/*` 默认 UA；仓库 HTTP 请求默认发送 `User-Agent: margin-sentinel/<版本>`，可用 `llm.user_agent` 覆盖。

### 6.3 OpenAI 兼容入口实跑记录（2026-12-05）

三条记录均通过用户提供的 `eazydata.org` OpenAI 兼容入口调用，**不是各厂商原生协议直连**；记录中的 `vendor` 为实际适配器名 `openai`，`model` 为中转请求的模型 ID，不能据此宣称对应厂商原生协议已验证。汇总表里的模型厂商来自 `annotations.json` 的人工标注。

- 公共参数：`--vendor openai --llm-base-url https://eazydata.org/v1 --api-key-env RELAY_API_KEY --timeout 180`（Key 仅通过环境变量传入）
- xAI `grok-4.7`：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 22886.2 ms，`error=null`；记录 [`vendor-runs/openai-grok-4.7-20261205T114245Z.json`](vendor-runs/openai-grok-4.7-20261205T114245Z.json)
- OpenAI `gpt-5.6-terra`：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 17574.2 ms，`error=null`；记录 [`vendor-runs/openai-gpt-5.6-terra-20261205T114303Z.json`](vendor-runs/openai-gpt-5.6-terra-20261205T114303Z.json)
- 智谱 `glm-5`：`ok=true`，`voltage_max_v=6.0`，`power_w=null`，耗时 17946.5 ms，`error=null`；记录 [`vendor-runs/openai-glm-5-20261205T114321Z.json`](vendor-runs/openai-glm-5-20261205T114321Z.json)
- 证据：三条记录均引用 `fixtures/datasheets/C181692.txt` 的"端口输入电压范围 VIN -0.3 ~ 6 V"；`current_rating_a=2.4 A` 是推荐工作条件的典型负载电流，不作为绝对最大值使用；这些值现在只作元数据保留、不参与判定。
- 说明：该入口同样要求非 `Python-urllib/*` 的 User-Agent，仓库默认 `margin-sentinel/<版本>` 已满足；模型 ID 与可用性由中转决定。

以上 6 条记录只证明对应端点上的鉴权、请求/响应解析和电压抽取通过；Anthropic / Gemini 两条与 3 条 OpenAI 兼容记录均经 `eazydata.org` 中转，不代表厂商直连，也不代表所有器件都已验证。
