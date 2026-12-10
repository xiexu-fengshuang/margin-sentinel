# 厂商运行记录

本目录保存 `scripts/verify_vendor.py` 生成的真实厂商 API 运行记录，每个厂商每次运行一个 JSON 文件；`SUMMARY.md` 由 `scripts/verify_matrix.py` 根据这些记录自动生成，`annotations.json` 是对旧记录的人工补充标注。

**当前状态：已有 6 条真实 API 运行记录（均 `ok=true`，2026-12-05）。** DeepSeek `deepseek-chat` 为直连（`deepseek-deepseek-chat-20261205T083042Z.json`）；Anthropic `claude-sonnet-4.5`（`anthropic-claude-sonnet-4.5-20261205T113319Z.json`）与 Google Gemini `gemini-3.1-pro`（`google-gemini-3.1-pro-20261205T113338Z.json`）经用户提供的中转端点（`eazydata.org`）调用；另有 3 条 `--vendor openai` 经 `https://eazydata.org/v1` 调用 `grok-4.7`（xAI）、`gpt-5.6-terra`（OpenAI）、`glm-5`（智谱），对应 `openai-grok-4.7-20261205T114245Z.json`、`openai-gpt-5.6-terra-20261205T114303Z.json`、`openai-glm-5-20261205T114321Z.json`。后 3 条的 `vendor` 字段为 `openai`，只证明 OpenAI 兼容适配器与中转入口可用，不等同于上述厂商原生协议验证；是否按厂商直连计入评审需以赛事口径为准。`fixture` 与 `host` 运行不计入本目录厂商验证。请不要把 mock、fixture 或手工填写的 JSON 放入本目录冒充真实记录。

这 6 条记录是 legacy schema `1.0`：`extraction` 中没有 `source_section` / `limit_class`，也没有 `protocol` / `transport` / `model_vendor`，未重跑；读取端仍兼容旧结构。脚本新写出的记录为 schema `1.2`，`ok` 仍只看电压，抽取出的 `current_rating_a` 只作元数据保留、不参与判定。

## 生成一条记录

```bash
export ANTHROPIC_API_KEY='...'   # 或 MARGIN_LLM_API_KEY / DEEPSEEK_API_KEY / GEMINI_API_KEY / 其他厂商变量
python3 scripts/verify_vendor.py \
  --vendor anthropic \
  --model claude-sonnet-4-5-20250929
```

脚本默认使用 `fixtures/datasheets/C181692.txt`（IP5306 真实手册摘录），预期 `voltage_max_v = 6.0`。也可用 `--datasheet` / `--part` / `--expected-voltage` 换样例，但同一作品横向比较多家厂商时应保持同一组样例。

一次补齐多家厂商：

```bash
python3 scripts/verify_matrix.py --dry-run   # 列出计划与缺失密钥，不发请求
python3 scripts/verify_matrix.py             # 跑所有已提供密钥的厂商，并重写 SUMMARY.md
```

矩阵定义在 `scripts/vendor_matrix.json`（只含厂商、模型、端点与环境变量名，不含密钥）。

## 记录字段

| 字段 | 含义 |
| --- | --- |
| `ok` | 抽取成功且电压数值在容差内；只看 `voltage_max_v`，不检查电流 |
| `vendor` / `model` / `endpoint` | 实际适配器厂商、精确模型名/版本、API 根地址（不含 Key） |
| `vendor_label` / `protocol` | 注册表里的厂商显示名与线路协议（`openai_compat` / `anthropic` / `google` / `cohere`） |
| `transport` | `direct`（厂商自己的端点）/ `relay`（其他主机应答）/ `local`（本机运行时）；按实际请求主机与注册表默认端点比对得出 |
| `model_vendor` | 模型所属厂商；中转记录未显式传 `--model-vendor` 时为 `null` |
| `default_base_url` | 注册表里该厂商的默认端点，用于核对 `endpoint` |
| `command` | 可复现命令 |
| `datasheet` / `datasheet_sha256` | 样例路径与 SHA-256 |
| `part` / `request_id` | 器件料号与请求 id |
| `latency_ms` | 抽取 + 建议改写的总耗时 |
| `expected` / `checks` | 预期值、容差与校验结果 |
| `extraction` | 原始数值、`source_section` / `limit_class` 来源信息（schema ≥ 1.1）、原文证据、置信度、厂商原始返回 |
| `schema_version` | 记录结构版本；2026-12-05 的 6 条为 `1.0`，当前脚本写出 `1.2` |
| `suggestion` | 整改建议改写结果（`--no-suggestion` 时为空） |
| `error` | 失败原因；成功为 `null`。已知回显格式在写入前脱敏（`key=`/`key:`、JSON `key`/`token` 字段、`Authorization`、`x-api-key`、`sk-`/`AIza`）；自定义网关的其它秘密格式需人工检查 |
| `notes` | 密钥不落盘说明与 transport 口径 |

说明：`applied` / `rejected`（哪些额定值被采用、电流为何未被采用）属于**审查报告**的 `llm.extractions[]`，不在本目录的验证记录里。

## SUMMARY.md 与 annotations.json

- `SUMMARY.md` 由 `python3 scripts/verify_matrix.py --summarize-only` 生成，请勿手改：它按模型厂商列出记录，区分直连 / 中转 / 本地，并列出尚未实测的注册厂商。
- 旧记录没有 `transport` 时，汇总表按记录里的 `endpoint` 主机与厂商默认端点比对得出，并标为"端点推断"。
- `annotations.json` 只允许补充 `model_vendor`（例如经 OpenAI 兼容入口调用别家模型），且必须与 `docs/VENDOR_RUN.md` 的实跑说明一致；它不能把中转写成直连。新记录请改用 `verify_vendor.py --model-vendor`，不要再扩充该文件。

## 提交前

1. 检查 `ok=true` 且 `extraction.evidence` 能在手册中复核。
2. 运行 `python3 scripts/verify_matrix.py --summarize-only` 刷新 `SUMMARY.md`，并在 `README.md` / `docs/VENDOR_RUN.md` 的状态表中更新厂商、模型版本、日期和文件名。
3. 不要把 API Key、完整厂商 PDF 或上游工程文件提交到仓库。
4. 同一厂商只计一次；失败记录可以保留用于排查，但不要删除后伪造成功记录。
