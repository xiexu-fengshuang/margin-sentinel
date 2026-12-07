# 宿主 LLM 模式真实运行记录：IP5306 手册额定值提取

本文件记录 2026-12-05 在本机完成的一次 **真实宿主模式运行**。模型由 Agent 宿主（即执行本任务的 Coding Helper）本身承担，CLI 不访问任何外部 API；宿主的输入、输出、命令和校验结果全部存档如下。

## 1. 目的与结论

目标：验证 `margin_sentinel` 的 `host` 模式能完成「CLI 生成提取请求 → 宿主阅读器件手册 → 宿主返回结构化额定值 → CLI 校验并纳入审查报告」的闭环，且不伪造模型结果。

结论：

- 闭环跑通。宿主从 IP5306 手册第 6 节读取 `VIN = -0.3 ~ 6 V` 绝对最大值，返回 `voltage_max_v = 6.0`，`power_w`、`current_rating_a` 因手册该部分未给出对应额定值而保持 `null`。
- 2026-12-05 首次运行时，CLI 接受该响应，将其写入 `llm.extractions[0]`，`limit_source` 标记为 `llm extraction`，并把 U6（IP5306）由「待确认」变为「临界」：5 V / 6 V = 83.3%，超过 80% 降额阈值。
- 2026-12-07 加入离线料号缓存后，当前代码优先命中 `data/part_ratings/C181692.json`，U6 的 `limit_source` 为 `cache:C181692`（缓存值同样来自该手册第 6 节），抽取记录仍保留在 `llm.extractions`，但 `applied=[]`，计数仍为 1 个临界/52 个待确认。本文件第 4–6 节的 JSON 摘录和计数是 2026-12-05 的历史快照，用于证明当时 host 闭环确实生效；当前报告已按缓存优先行为重新生成。
- 同一次扫描中，其余没有手册文本的器件仍保持「待确认」，没有被虚构数据填充。
- 全程未调用 OpenAI 或其他外部模型 API，未使用 API Key。

## 2. 数据来源与合规

| 项目 | 内容 |
| --- | --- |
| 器件 | IP5306（英集芯 INJOINIC），立创商城编号 `C181692` |
| 手册直链 | `https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf` |
| 来源 | 立创商城公开器件资料（PDF 共 10 页） |
| PDF SHA-256 | `f723f371e8e4319a36fadef07988fd5d3a14b283e9d624a80d165c677b62b396` |
| 使用方式 | 仅本地提取文本用于本次验证；不提交完整厂商 PDF/全文，只提交带来源说明的 3 页摘录 |
| 摘录文件 | `fixtures/datasheets/C181692.txt`，2,628 字节，SHA-256 `ce715ea15d79e86a5125f51272ee740326783fc9ce05817aaf818e2e0359bb10` |

仓库 `.gitignore` 排除了 `docs/host-run/*.pdf` 和完整提取文本 `docs/host-run/IP5306_datasheet.txt`；`fixtures/datasheets/C181692.txt` 是用于复现的短摘录，保留手册标题、来源 URL、提取方式和第 6/7/8 节关键表格。

## 3. 输入准备

下载并提取文本（实际执行的命令）：

```bash
curl -4 -L --retry 3 --max-time 300 \
  "https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf" \
  -o docs/host-run/IP5306_datasheet.pdf

pdftotext -layout docs/host-run/IP5306_datasheet.pdf docs/host-run/IP5306_datasheet.txt
```

`pdftotext -layout` 保留了三线表列对齐，关键内容为：

```text
6 极限参数
        端口输入电压范围    VIN    -0.3 ~ 6    V

7 推荐工作条件
        输入电压           VIN    4.65  5  5.5   V
        负载电流           I      0     2.4       A
```

随后从 10 页全文中裁出含第 6、7、8 节的 3 页，写入 `fixtures/datasheets/C181692.txt`，供 CLI 自动匹配 `supplier_part = C181692`。

## 4. 请求生成

按 `SKILL.md` 的 host 流程，扫描时带上 `--llm host --llm-requests-out`。CLI 发现 `fixtures/datasheets/C181692.txt` 后生成请求；实际生成的 `docs/host-run/ip5306-requests.json` 核心字段：

```json
{
  "requests": [
    {
      "id": "datasheet:C181692",
      "type": "datasheet_extraction",
      "part": "C181692",
      "prompt": "You are an electronics datasheet extraction tool. ... Part: C181692\nDatasheet text:\n---\nIP5306 datasheet excerpt ...",
      "response_schema": {
        "voltage_max_v": "number|null",
        "power_w": "number|null",
        "current_rating_a": "number|null",
        "evidence": "string",
        "confidence": "0-1"
      }
    }
  ]
}
```

请求中的 `prompt` 字段内嵌了摘录全文，宿主无需另行读取文件即可完成提取。

> 该请求与响应是 2026-12-05 的**历史存档**，使用旧版 prompt / schema：没有 `source_section` 与 `limit_class`。当前版本仍能解析这种旧响应（向后兼容），且本次响应中 `current_rating_a` 本来就是 `null`，因此电流门禁不改变本次结果。若旧响应带有电流值，现在也只会保留为元数据并标注 `extraction_current_not_used`，不会写入 `current_limit_a` 或参与判定。

## 5. 宿主响应（本次真实产出）

宿主（本 Agent）阅读请求中的手册文本后，按绝对最大额定值优先的规则给出：

```json
{
  "datasheet:C181692": {
    "voltage_max_v": 6.0,
    "power_w": null,
    "current_rating_a": null,
    "evidence": "第6节 极限参数：端口输入电压范围 VIN = -0.3 ~ 6 V；第7节 推荐工作条件：输入电压最大 5.5 V。取绝对最大值 6 V 作为耐压上限。",
    "confidence": 0.95
  }
}
```

判定说明：

- `6.0 V` 来自第 6 节「极限参数」的端口输入电压范围上限，是绝对最大值，与规则中 `absolute` 限值的语义一致。
- 第 7 节推荐工作条件给出的 `5.5 V` 是推荐工作上限，不作为耐压额定值；报告中仍保留 5 V 实际施加电压，因此结论为 5/6 = 83.3% 临界，而不是按 5.5 V 计算的 90.9% 违规。
- 该 3 页摘录没有给出封装功耗或持续电流额定值，因此 `power_w`、`current_rating_a` 明确返回 `null`，不做猜测。
- `confidence: 0.95` 是宿主自评，未经校准，仅用于记录，不参与规则判定。

完整响应文件：`docs/host-run/ip5306-responses.json`（SHA-256 `9302818923120a4123ce7e4ae08e6bf2fd3b29db0ef7b30b96e99d4005e91302`）。

## 6. CLI 校验与纳入报告（2026-12-05 快照）

> 本节记录的是缓存上线前的运行结果。2026-12-07 重跑时 U6 由 `cache:C181692` 提供耐压，`limit_source` 不再是 `llm extraction`，抽取 `applied=[]`；下方 JSON/表格中 `applied: ["voltage"]` 仅代表历史快照。

实际执行命令：

```bash
python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports \
  --report-name eda-pager-host \
  --work-root /home/user/margin-work \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --llm-requests-out docs/host-run/ip5306-requests.json \
  --redact
```

耗时 11.24 s（含 headless 打开工程、导出网表/BOM、规则计算和写报告）。

CLI 将响应写入报告的 `llm` 段：

```json
{
  "mode": "host",
  "extractions": [
    {
      "part": "C181692",
      "datasheet": "C181692.txt",
      "source": "llm-host",
      "values": {"voltage_max_v": 6.0, "power_w": null, "current_rating_a": null},
      "evidence": "第6节 极限参数：端口输入电压范围 VIN = -0.3 ~ 6 V；...",
      "confidence": 0.95,
      "applied": ["voltage"]
    }
  ]
}
```

`applied: ["voltage"]` 表明只应用了电压额定值；两个 `null` 没有生成限值。归一化阶段已有显式库属性的器件不会被 LLM 值覆盖（`_apply_extraction` 仅在字段为空时填充）。

> 本存档报告生成于电流门禁之前。当前版本遵循同一路径（host 与其它 LLM 模式共用 `_apply_extraction`）：抽取电流默认不写入 `current_limit_a`、不参与判定；本次 `current_rating_a` 为 `null`，故下述 U6 电压结论与 A/B/C 计数均不受影响。`applied` / `rejected` 等新元数据字段只在重新生成报告时出现，旧报告仍可读。

U6 的最终 finding 关键字段：

| 字段 | 值 |
| --- | --- |
| designator / part | `U6` / `IP5306` |
| measured | `5 V`（来自 `USB5V`、`+5V` 等网络） |
| limit | `6 V` |
| limit_source | `llm extraction` |
| limit_class | `absolute` |
| ratio | `83.3%` |
| severity | `critical`（临界） |
| basis | 施加电压 5 V / 额定 6 V = 83.3%，阈值 80% |

应用前后的报告对比（同一工程、同一配置）：

| 运行 | 总项 | 违规 | 临界 | 通过 | 待确认 | 未知原因分布 |
| --- | --- | --- | --- | --- | --- | --- |
| B：仅 rail 映射，无手册 | 95 | 0 | 0 | 42 | 53 | 缺耐压 14，电位差为 0 26，电流无法推算 12，多电源域单限值 1 |
| C：B + 宿主提取 IP5306 | 95 | 0 | 1 | 42 | 52 | 缺耐压 13，电位差为 0 26，电流无法推算 12，多电源域单限值 1 |

即：1 个「缺耐压」待确认被真实手册值消除，转为可判定的临界项，没有新增误报；总待确认从 53 降到 52。

> 2026-12-07 含料号缓存复跑：B 已由 `cache:C181692` 判定 U6 为临界，B/C 均为 95 项、`0 violation / 1 critical / 42 pass / 52 unknown`；C 的 `llm.extractions[0].applied` 为 `[]`。

## 7. 校验边界与限制

- **宿主就是执行 Agent 本身**：本次没有独立第三方模型，也没有模型调用日志；可信度来自可复核的输入文本、响应 JSON 和证据引用，而非模型身份。
- **只覆盖 1 个器件**：只有 IP5306 有本地手册文本，其他 60 余个器件没有提取，仍按「待确认」处理。这是设计行为，不是遗漏。
- **摘录非全文**：10 页 PDF 只保留第 6/7/8 节 3 页；若某额定值位于其他页，本次不会提取到。摘录文件保留了页码说明。
- **CLI 校验范围有限**：CLI 校验 JSON 键、数值类型和是否为空，不验证证据是否真能支持该数值；证据正确性依赖宿主。`confidence` 不参与判定。
- **绝对最大值与推荐值的选择**：报告采用 6 V 绝对最大值。若产品规范要求按推荐工作上限审查，应在配置中提供显式 `part_ratings`（优先于缓存）覆盖，而不是修改宿主提取值或缓存文件。
- **未接任何未授权 API**：`openai` 模式未启用，未设置 `MARGIN_LLM_API_KEY`；所有网络访问仅为下载公开手册 PDF。

## 8. 复现步骤

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev]'

# 1. 下载并提取手册（需要网络；PDF 已在本地时跳过下载）
curl -4 -L --retry 3 --max-time 300 \
  "https://atta.szlcsc.com/upload/public/pdf/source/20190627/C384572_9925B3DDC4041BC6108E5AB46A2A0AB1.pdf" \
  -o docs/host-run/IP5306_datasheet.pdf
pdftotext -layout docs/host-run/IP5306_datasheet.pdf docs/host-run/IP5306_datasheet.txt

# 2. 生成请求（不提供响应时只产出请求文件，全部保持待确认）
python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports --report-name eda-pager-request-only \
  --llm host --llm-requests-out /tmp/llm-requests.json

# 3. 宿主按请求写好 docs/host-run/ip5306-responses.json 后应用
python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports --report-name eda-pager-host \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --llm-requests-out docs/host-run/ip5306-requests.json \
  --redact
```

真实工程本身的获取与 `.epro2` → `.eprj3` 转换见 `docs/REAL_CASE.md` 和 `scripts/fetch_real_case.sh`。

当前版本重跑上述命令时会读取 `data/part_ratings/C181692.json`，U6 的 `limit_source` 为 `cache:C181692`；`docs/host-run/ip5306-responses.json` 仍会被读取并记录在 `llm.extractions`，但因电压已由缓存提供，`applied` 为空。若需复现 2026-12-05 的“抽取直接应用”历史结果，可临时把 `part_ratings_cache.dir` 指向空目录或删除该缓存条目。
