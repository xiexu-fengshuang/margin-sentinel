# 验收记录：裕量哨兵（MarginSentinel）v0.1.0

- 验收日期：2026-12-05
- 环境：Ubuntu 22.04.5 LTS x86_64，JLCEDA Pro 4.1.126.e878aa07，Xvfb `:1`，Python 3.12.16，pytest 9.2.0
- 代码位置：`/data/shared/oshw-margin-agent`
- 结论：**通过（带已知限制）**。全部 71 项自动化测试通过；三个由 EDA API 真实生成的工程完成端到端审查。

## 1. 功能验收

| ID | 要求 | 实现 | 验证证据 | 结果 |
| --- | --- | --- | --- | --- |
| A0 | 环境自检 | `margin-sentinel doctor` 调用 `lceda-pro doctor` | `connected: true`、`versionMatch: true`、版本 `4.1.126.e878aa07` | 通过 |
| A1 | 输入 JLCEDA Pro `.eprj3` 工程 | `scan_project` 校验目录与 `.eprj3` 后缀 | `cases/*/*.eprj3` 三个工程均被读取 | 通过 |
| A2 | headless 打开工程 | `lceda-pro open --path ... --headless true`；`waitForReady` | e2e 三次审查均成功打开 | 通过 |
| A3 | 导出 JLCEDA JSON 网表 + BOM | `margin_sentinel/js/export.js` 调用 `sch_ManufactureData`；逐页 `openDocument` / `waitForDocumentReady` / `waitForAllDocsConsistent` | `cases` 成功导出 3 个网表与 3 个 BOM；`test_e2e.py` | 通过 |
| A4 | 归一化器件属性 | `normalize.py`：耐压/功率/电流/供应商别名、SI 单位、RKM 码 | `tests/test_normalize.py` 全部通过 | 通过 |
| A5 | 解析 nets/pins | `.enet` 的 `pinInfoMap` → `Component.pins`；`net_index` | `tests/test_netlist.py`、报告 `nets` 字段 | 通过 |
| A6 | 可配置降额规则 | `configs/default.json`：`severity`、`rails`、`checks`、`part_ratings` | e2e 三个案例使用同一配置 | 通过 |
| A7 | 耐压裕量 | 引脚间电压差 / 最大额定电压；默认 80% | marginal：C1 40/50 = 80.0% → `critical`；violation：C1 48/50 = 96.0% → `critical` | 通过 |
| A8 | 功率裕量 | `P = U²/R` / 额定功率；仅电阻 | violation：R1 2.304 W / 0.1 W = 2304% → `violation` | 通过 |
| A9 | 电流裕量（按需） | 仅当器件有 `current_limit_a` 时计算 `I = U/R` | `tests/test_rules.py::test_current_margin_only_runs_when_rating_available` | 通过 |
| A10 | 缺失字段不静默通过 | 缺少额定值/网络未映射/引脚不足 → `unknown` | violation：R3 两项 `unknown`，依据含 `$1N5 未配置 rail 电压`；Markdown 单独「待人工确认」 | 通过 |
| A11 | JSON 输出 | `report.build_report` + `write_json` | `reports/{normal,marginal,violation}.json` | 通过 |
| A12 | Markdown 输出 | `render_markdown`：结论/违规临界/待确认/通过/限制 | `reports/{normal,marginal,violation}.md`；`tests/test_report.py` | 通过 |
| A13 | LLM 厂商中立适配器 | `llm.py`：`none` / `fixture` / `host` / `openai` | `tests/test_llm.py` 9 项通过 | 通过 |
| A14 | host-held model 模式 | CLI 写请求 JSON、宿主填响应 JSON；不调用外部 API | `tests/test_e2e.py::test_host_mode_writes_requests_and_applies_responses`；`test_llm.py` host 单测 | 通过 |
| A15 | 离线 fixture，无需密钥 | `FixtureAdapter`，来源固定 `llm-fixture`，样本标注非真实手册 | e2e normal 断言 `llm.mode=fixture`、`source=llm-fixture`、`applied=[]` | 通过 |
| A16 | 不伪造模型输出 | 报告记录 `llm.mode` 与 `source`；fixture 文件首行声明 `SYNTHETIC FIXTURE` | `tests/test_llm.py`、e2e 断言 | 通过 |
| A17 | SKILL.md | `SKILL.md`：命令、报告解读、host 提示词、错误处理、输出契约 | 文件存在并含可执行命令 | 通过 |
| A18 | ≥3 个真实 `.eprj3` | `cases/normal`、`cases/marginal`、`cases/violation`，均由编辑器 API 创建 | `scripts/build_cases.py` 实测成功；每个工程含 `sch/`、`pcb/`、`panel/` | 通过 |
| A19 | 端到端报告 | 三个工程均生成 JSON + Markdown | `reports/` 6 个文件 | 通过 |
| A20 | 一键可复现测试 | `bash scripts/run_all.sh`（自动确保 Xvfb） | 本机 71 passed；缺少 EDA 时 e2e 自动 skip | 通过 |
| A21 | 中文 README | 安装、运行、规则、输出、案例、LLM、限制 | `README.md` | 通过 |
| A22 | 验收表 | 本文件 | `docs/ACCEPTANCE.md` | 通过 |
| A23 | 已知限制 | README 第「已知限制」节，11 条 | `README.md` | 通过 |

## 2. 三个案例的实际结果

运行命令（`scripts/run_cases.sh`）：

```bash
python3 -m margin_sentinel.cli scan --project cases/<case>/*.eprj3 \
  --config configs/default.json --out reports --report-name <case> --llm none
```

| 案例 | verdict | total | violation | critical | unknown | pass |
| --- | --- | --- | --- | --- | --- | --- |
| normal | pass | 5 | 0 | 0 | 0 | 5 |
| marginal | warn | 5 | 0 | 1 | 0 | 4 |
| violation | fail | 5 | 1 | 1 | 2 | 1 |

关键项：

- normal：C1 5/50 = 10.0%；R1 25 mW/100 mW = 25.0%；R2 2.5 mW/100 mW = 2.5%。
- marginal：C1 40/50 = 80.0%，正好落在 `critical_at`，判为 `critical`。
- violation：R1 2.304 W/0.1 W = 2304.0%，`violation`；C1 48/50 = 96.0%，`critical`；R3 的 `pin 2 net $1N5` 未映射，耐压与功率均 `unknown`。

## 3. 测试清单

| 文件 | 覆盖内容 |
| --- | --- |
| `tests/test_normalize.py` | 电阻/电容/电压/功率/电流单位解析、属性别名、BOM 合并、`part_ratings` 只补缺失 |
| `tests/test_rules.py` | 轨道解析、阈值边界、耐压/功率/电流、未知项、建议中的最小额定值、汇总 verdict |
| `tests/test_netlist.py` | `.enet` 解析、UTF-16LE BOM、重复位号/元件合并、net index |
| `tests/test_llm.py` | fixture 标注、host 请求/响应、none、openai 缺密钥、抽取只补缺失、提示词约束 |
| `tests/test_report.py` | Markdown 必需章节、未知项不混入通过、JSON 往返 |
| `tests/test_e2e.py` | 三个真实工程的完整 headless 审查与关键结论断言 |

实测：

```text
$ python3 -m pytest -q
71 passed in 36.50s
```

端到端测试需要 `lceda-pro` 和 Xvfb；条件不满足时自动 skip，不会伪造通过。

## 4. 未验证 / 限制

1. 只在 JLCEDA Pro 4.1.126 Linux x64 上验证；其他版本/平台的 CLI 行为未验证。
2. 没有对真实商业工程做人工复核；三个案例是自动生成的测试电路。
3. 没有做 GUI 目视检查；连接关系以导出的网表为准。T 型连接、junction、自动网络名仍需人工复核。
4. 没有做热、浪涌、EMC、寿命、降额曲线等检查；规则范围见 README。
5. 器件库额定值可能缺失或过时；`part_ratings` 与 LLM 抽取都需要可追溯出处。
6. OpenAI 兼容模式未在真实付费端点上运行（环境中无密钥）；其请求构造与缺密钥错误由单元测试覆盖。
7. `pdftotext` 只验证了接口与错误处理；未用真实 PDF 手册做抽取准确率评估，扫描版 PDF 需要 OCR。
8. 端到端测试依赖本机 `/home/user/margin-work` 与 `user` 用户；不同部署需通过 `--eda-user` / `--display` / 工作目录调整。
