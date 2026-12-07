# 厂商运行记录

本目录保存 `scripts/verify_vendor.py` 生成的真实厂商 API 运行记录，每个厂商每次运行一个 JSON 文件。

**当前状态：已有 6 条真实 API 运行记录（均 `ok=true`，2026-12-05），按接入方式分两类。** 厂商模式 3 条：DeepSeek `deepseek-chat` 直连（`deepseek-deepseek-chat-20261205T083042Z.json`）；Anthropic `claude-sonnet-4.5`（`anthropic-claude-sonnet-4.5-20261205T113319Z.json`）；Google Gemini `gemini-3.1-pro`（`google-gemini-3.1-pro-20261205T113338Z.json`）。Anthropic 与 Gemini 经用户提供的中转端点（`eazydata.org`）调用，模型名为请求值；是否按厂商直连计入评审需以赛事口径为准。OpenAI 兼容入口 3 条：`--vendor openai` 经 `https://eazydata.org/v1` 调用 `grok-4.7`（xAI）、`gpt-5.6-terra`（OpenAI）、`glm-5`（智谱），对应 `openai-grok-4.7-20261205T114245Z.json`、`openai-gpt-5.6-terra-20261205T114303Z.json`、`openai-glm-5-20261205T114321Z.json`；这 3 条记录 `vendor` 字段为 `openai`，只证明 OpenAI 兼容适配器与中转入口可用，不等同于上述厂商原生协议验证。`fixture` 与 `host` 运行不计入本目录厂商验证。请不要把 mock、fixture 或手工填写的 JSON 放入本目录冒充真实记录。

上述 6 条记录是 legacy schema `1.0`：`extraction` 中没有 `source_section` / `limit_class`，未因电流门禁重跑；读取端仍兼容旧结构。`schema_version` 为 `1.1` 的新记录会带来源章节与限值分类，但 `ok` 仍只看电压，抽取出的 `current_rating_a` 只作元数据保留、不参与判定。

## 生成一条记录

```bash
export ANTHROPIC_API_KEY='...'   # 或 MARGIN_LLM_API_KEY / DEEPSEEK_API_KEY / GEMINI_API_KEY
python3 scripts/verify_vendor.py \
  --vendor anthropic \
  --model claude-sonnet-4-5-20250929
```

脚本默认使用 `fixtures/datasheets/C181692.txt`（IP5306 真实手册摘录），预期 `voltage_max_v = 6.0`。也可用 `--datasheet` / `--part` / `--expected-voltage` 换样例，但同一作品横向比较多家厂商时应保持同一组样例。

## 记录字段

| 字段 | 含义 |
| --- | --- |
| `ok` | 抽取成功且电压数值在容差内；只看 `voltage_max_v`，不检查电流 |
| `vendor` / `model` / `endpoint` | 实际厂商、精确模型名/版本、API 根地址（不含 Key） |
| `command` | 可复现命令 |
| `datasheet` / `datasheet_sha256` | 样例路径与 SHA-256 |
| `part` / `request_id` | 器件料号与请求 id |
| `latency_ms` | 抽取 + 建议改写的总耗时 |
| `expected` / `checks` | 预期值、容差与校验结果 |
| `extraction` | 原始数值、`source_section` / `limit_class` 来源信息、原文证据、置信度、厂商原始返回 |
| `extraction.applied` / `extraction.rejected` | 实际应用的额定值字段，以及被拒绝的字段与原因（如 `current_rating_a: extraction_current_not_used`） |
| `schema_version` | 记录结构版本；2026-12-05 的 6 条记录为 `1.0`（legacy，无 `source_section` / `limit_class`），新记录为 `1.1` |
| `suggestion` | 整改建议改写结果（`--no-suggestion` 时为空） |
| `error` | 失败原因；成功为 `null`。已知回显格式在写入前脱敏（`key=`/`key:`、JSON `key`/`token` 字段、`Authorization`、`x-api-key`、`sk-`/`AIza`）；自定义网关的其它秘密格式需人工检查 |
| `notes` | 密钥不落盘说明 |

## 提交前

1. 检查 `ok=true` 且 `extraction.evidence` 能在手册中复核。
2. 在 `README.md` / `docs/VENDOR_RUN.md` 的状态表中更新厂商、模型版本、日期和文件名。
3. 不要把 API Key、完整厂商 PDF 或上游工程文件提交到仓库。
4. 同一厂商只计一次；失败记录可以保留用于排查，但不要删除后伪造成功记录。
