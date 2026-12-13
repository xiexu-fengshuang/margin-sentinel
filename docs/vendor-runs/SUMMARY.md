# 厂商实测汇总（自动生成）

> 由 `python3 scripts/verify_matrix.py --summarize-only` 生成，请勿手改。
> 测试样例：`fixtures/datasheets/C181692.txt`（IP5306 真实手册摘录），预期 `voltage_max_v = 6.0 ± 0.01`。

## 已实测记录

| 模型厂商 | 厂商来源 | 模型 | 适配器 | 协议 | 传输 | 传输来源 | ok | voltage_max_v | 耗时 ms | 记录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek 深度求索 | 适配器 | deepseek-chat | deepseek | 未标注 | direct | 端点推断 | true | 6 | 1332.4 | `deepseek-deepseek-chat-20261205T083042Z.json` |
| Anthropic Claude | 适配器（原生协议经中转） | claude-sonnet-4.5 | anthropic | 未标注 | relay | 端点推断 | true | 6 | 6618.0 | `anthropic-claude-sonnet-4.5-20261205T113319Z.json` |
| Google Gemini | 适配器（原生协议经中转） | gemini-3.1-pro | google | 未标注 | relay | 端点推断 | true | 6 | 18901.1 | `google-gemini-3.1-pro-20261205T113338Z.json` |
| xAI Grok | 人工标注 | grok-4.7 | openai | 未标注 | relay | 端点推断 | true | 6 | 22886.2 | `openai-grok-4.7-20261205T114245Z.json` |
| OpenAI | 人工标注 | gpt-5.6-terra | openai | 未标注 | relay | 端点推断 | true | 6 | 17574.2 | `openai-gpt-5.6-terra-20261205T114303Z.json` |
| 智谱 GLM | 人工标注 | glm-5 | openai | 未标注 | relay | 端点推断 | true | 6 | 17946.5 | `openai-glm-5-20261205T114321Z.json` |

## 统计

- 记录 6 条，其中 `ok=true` 6 条。
- `ok=true` 按模型厂商去重：直连 1 家：DeepSeek 深度求索；中转 5 家：Anthropic Claude、Google Gemini、OpenAI、xAI Grok、智谱 GLM；本地 0 家。
- 尚未实测的注册厂商 15 家：`xai`（xAI Grok）、`qwen`（阿里云百炼 通义千问）、`moonshot`（Moonshot 月之暗面 Kimi）、`zhipu`（智谱 GLM）、`minimax`（MiniMax）、`baichuan`（百川智能）、`stepfun`（阶跃星辰）、`hunyuan`（腾讯混元）、`spark`（讯飞星火）、`mistral`（Mistral AI）、`cohere`（Cohere）、`groq`（Groq）、`together`（Together AI）、`siliconflow`（硅基流动）、`ollama`（Ollama 本地）。

## 同版本、同样例的可比记录

未纳入可比组的历史成功记录共 6 条。缺少版本、输入或提示词摘要、厂商归属不明、本地运行时均单列在上方明细中。

暂无证据完整的可比组。

## 口径

- `传输` 取记录里的 `transport`；旧记录没有该字段时按记录的 `endpoint` 主机与厂商默认端点比对得出（标为“端点推断”）。
- `模型厂商` 优先取记录的 `model_vendor`，其次取 `docs/vendor-runs/annotations.json` 的人工标注（须与 `docs/VENDOR_RUN.md` 的说明一致）；直连/本地记录回落到适配器厂商，原生协议（Anthropic / Gemini / Cohere）经中转也记为该适配器厂商；OpenAI 兼容入口的中转记录未标注时显示“未标注”，不做模型名猜测。
- `transport=direct` 表示请求发往该厂商自己的端点；`relay` 表示由其他主机（网关/中转）应答，只证明适配器与该入口可用，不等同于厂商原生协议验证；`local` 为本机运行时。
- 历史统计按传输方式展示，不能相加作为赛事计数。可比组按作品版本、输入、提示词、料号和目标分组，各组内按厂商名称去重。
