# 裕量哨兵（MarginSentinel）

面向嘉立创 EDA 专业版（JLCEDA Pro）`.eprj3` 工程的**原理图电气安全裕量审查 Agent**。

输入一个 `.eprj3` 工程，工具通过 `lceda-pro` 命令行在 headless 模式下打开工程、激活原理图页，导出 JLCEDA JSON 网表与 BOM，归一化器件属性后按可配置规则检查耐压、功率、电流裕量，输出 JSON + Markdown 报告。

无法取得额定值、网络电压或引脚连接的项目会单独列为「待人工确认」，**不会静默判为通过**。

> 这是规则审查工具，不是设计签核的替代品；报告中的结论必须由工程师复核。

## 已实测环境

| 项目 | 实测值 |
| --- | --- |
| 操作系统 | Ubuntu 22.04.5 LTS，x86_64 |
| 桌面 / 显示 | Xvfb `:1`（1920x1080x24），已安装 XFCE4；headless CLI 只需要可用的 X display |
| EDA | JLCEDA Pro `4.1.126.e878aa07`（Electron 36.3.1），Linux x64 |
| 安装位置 | `/opt/apps/lceda-pro`，命令 `/usr/local/bin/lceda-pro` |
| 运行用户 | 非 root 用户 `user`（uid 1000）；root 直接运行会被拒绝 |
| Python | 3.12.16，pytest 9.2.0 |

## 安装

### 1. lceda-pro

本环境使用的 Linux 包可以直接下载（无需登录）：

```bash
curl -L -o /tmp/lceda-pro-linux-x64-4.1.126.zip \
  https://image.lceda.cn/files/lceda-pro-linux-x64-4.1.126.zip

sudo mkdir -p /opt/apps/lceda-pro
sudo unzip -q /tmp/lceda-pro-linux-x64-4.1.126.zip -d /opt/apps/lceda-pro
sudo ln -sf /opt/apps/lceda-pro/lceda-pro /usr/local/bin/lceda-pro
```

没有使用包内 `install.sh`：它会提示重启桌面环境，在无人值守环境中不合适。手动解压 + 软链接即可。

headless 运行需要 X display 和非 root 用户：

```bash
# Xvfb（若尚无显示服务）
Xvfb :1 -screen 0 1920x1080x24 -ac +extension GLX +render -noreset -nolisten tcp &

# 以普通用户验证
sudo -u user -H env DISPLAY=:1 HOME=/home/user lceda-pro doctor
```

以 root 调用本工具时，`EdaClient` 会自动通过 `runuser -u user` 启动 `lceda-pro`；也可以直接用普通用户运行。

### 2. Python 包

```bash
cd /data/shared/oshw-margin-agent
python3 -m pip install -e '.[dev]'
```

运行期只依赖 Python 标准库。PDF 手册抽取需要系统命令 `pdftotext`（`poppler-utils`）；扫描版 PDF 不做 OCR。

## 快速开始

```bash
# 环境自检
margin-sentinel doctor

# 审查单个工程（默认加载 configs/default.json）
margin-sentinel scan \
  --project cases/normal/MarginNormal1205033104.eprj3 \
  --out reports \
  --report-name normal \
  --print-markdown

# 重新生成三个参考报告
bash scripts/run_cases.sh

# 一键运行全部测试（自动确保 Xvfb 存在）
bash scripts/run_all.sh
```

`scan` 会先把工程复制到 `/home/user/margin-work/<name>-<随机后缀>` 再打开，避免编辑器锁文件污染仓库；默认结束后删除临时目录，`--keep-work` 可保留。

常用参数：

| 参数 | 说明 |
| --- | --- |
| `--config` | 规则配置；省略时使用 `configs/default.json` |
| `--llm` | `none`（默认）/ `fixture` / `host` / `openai` |
| `--rewrite-suggestions` | 允许适配器改写非通过项的整改建议 |
| `--llm-requests-out` | host 模式：写出待宿主模型处理的请求 JSON |
| `--llm-responses` | host 模式：读取宿主模型返回的响应 JSON |
| `--fail-on violation\|critical\|unknown` | CI 退出码策略，默认 `never` |
| `--eda-user` / `--display` | 启动 lceda-pro 的 OS 用户与 X display，默认 `user` / `:1` |

## 处理流水线

1. `lceda-pro open --path <工程> --headless true` 打开工程会话。
2. `lceda-pro invoke --code-file margin_sentinel/js/export.js` 在编辑器 API 中执行导出：
   - 等待工程树就绪；
   - 对每个板/原理图页执行 `openDocument`、`waitForDocumentReady`、`waitForAllDocsConsistent`；
   - 调用 `sch_ManufactureData` 导出 `JLCEDA` JSON 网表（`.enet`）和 CSV BOM；
   - 未激活的页面拿不到有效网表/BOM，因此必须先激活文档。
3. 解析 `.enet` 的 `components[].props` 与 `pinInfoMap`，解析 BOM（UTF-16LE、Tab 分隔），按位号合并。
4. 归一化器件属性，兼容不同器件库的字段别名：
   - 耐压：`Voltage-Supply(Max)`、`Voltage Rating`、`Rated Voltage` 等；
   - 功率：`Power(Watts)`、`Power Rating` 等；
   - 电流：`Current Rating` 等；
   - 供应商料号：`Supplier Part` / `LCSC Part`。
5. 解析网络电压：`rails` 显式映射 → GND 别名 → 网络名模式（`VCC_5V`、`3V3`、`VIN_40V` 等）。
6. 执行规则并生成报告。`待人工确认` 项会带上缺失原因（缺少额定值 / 网络未映射 / 引脚不足）。

## 规则

默认阈值：`critical_at = 0.8`，`violation_at = 1.0`。

| 规则 | 计算 | 适用范围 | 无法判定时 |
| --- | --- | --- | --- |
| 耐压 | 器件引脚间最大电压差 / 最大额定电压 | 有耐压属性的器件 | 缺少耐压属性、存在未映射/未连接网络、已知引脚少于 2 个 |
| 功率 | `P = U² / R` 与额定功率之比 | 可解析阻值的电阻 | 缺少功率/阻值、施加电压未知 |
| 电流 | `I = U / R` 与额定电流之比 | **仅当器件存在额定电流时**才检查 | 有额定电流但电压/阻值未知 |

严重度：

- `violation`：比值 ≥ 1.0，标为「违规」；
- `critical`：0.8 ≤ 比值 < 1.0，标为「临界」；
- `pass`：比值 < 0.8；
- `unknown`：缺少字段或无法确定施加电压，标为「待确认」。

`configs/default.json` 示例：

```json
{
  "severity": {"violation_at": 1.0, "critical_at": 0.8},
  "rails": {"GND": 0.0, "VCC_5V": 5.0, "VIN_40V": 40.0, "VIN_48V": 48.0},
  "part_ratings": {}
}
```

`part_ratings` 只补齐器件属性中缺失的额定值，不覆盖已有属性；来源会写入 `voltage_limit_source` / `power_limit_source` / `current_limit_source`，便于追溯。不要填入没有出处的数值。

## 输出

每次审查生成一对文件：

- `reports/<name>.json`：机器可读结果；
- `reports/<name>.md`：中文 Markdown 报告。

JSON 关键字段：

```json
{
  "summary": {"total": 5, "by_severity": {"violation": 1, "critical": 1, "pass": 1, "unknown": 2}, "verdict": "fail"},
  "findings": [{
    "id": "power:R1",
    "rule": "power",
    "designator": "R1",
    "part": "0603WAF1001T5E",
    "parameter": "额定功率",
    "measured": "2.3 W",
    "measured_source": "P = U²/R = 48 V² / 1000 Ω",
    "limit": "100 mW",
    "limit_source": "property Power(Watts)=100mW",
    "ratio": 23.04,
    "severity": "violation",
    "basis": "估算功耗 2.3 W / 额定 100 mW = 2304.0%，阈值 80%",
    "suggestion": "已超出额定值，必须更换额定功率不低于 2.88 W 的器件……",
    "suggestion_source": "rule-template"
  }]
}
```

Markdown 报告固定包含：结论、违规/临界项、待人工确认、通过项、说明与限制。待确认项会逐条列出原因，不会混入通过项。

## 三个真实验证工程

工程均由 `scripts/build_cases.py` 通过编辑器 API 在 headless 环境中创建（器件、网络标号、导线都是真实 EDA 对象），再复制到 `cases/`：

| 案例 | 电路 | 预期 | 实测结论 |
| --- | --- | --- | --- |
| `normal` | 5V 轨，1k/10k 电阻，100nF 电容 | 全部通过 | `pass`；C1 耐压 10%，R1 功率 25%，R2 功率 2.5% |
| `marginal` | 40V 轨，50V 电容 | 80% 临界 | `warn`；C1 耐压 40/50 = 80.0%，`critical` |
| `violation` | 48V 轨，50V 电容，1k/100mW 电阻，一个悬空检测脚 | 违规 + 待确认 | `fail`；R1 功率 2304% `violation`，C1 耐压 96% `critical`，R3 两项 `unknown` |

实测摘要：

```text
normal     pass  total=5 violation=0 critical=0 unknown=0 pass=5
marginal   warn  total=5 violation=0 critical=1 unknown=0 pass=4
violation  fail  total=5 violation=1 critical=1 unknown=2 pass=1
```

`violation` 中的 R3 第二个引脚经导线形成一个自动命名网络 `$1N5`。由于没有配置该网络电压，耐压与功率两项都进入「待人工确认」，依据中明确写出 `pin 2 net $1N5 未配置 rail 电压`。

当前三个工程中的库器件没有额定电流属性，因此端到端报告没有电流检查项；电流规则由 `tests/test_rules.py` 用显式额定电流的合成器件验证。

## LLM 适配器（厂商中立）

| 模式 | 行为 | 是否需要密钥 |
| --- | --- | --- |
| `none` | 只输出规则模板建议 | 否 |
| `fixture` | 读取 `fixtures/` 下的离线样本，来源标记 `llm-fixture` | 否 |
| `host` | 不调用模型；CLI 写请求 JSON，宿主 Agent 填响应 JSON | 否 |
| `openai` | 任意 OpenAI 兼容 `/chat/completions` | 是，环境变量 `MARGIN_LLM_API_KEY` |

LLM 只做两件事：从手册文本抽取绝对最大额定值；改写整改建议。抽取结果只补齐缺失字段，不覆盖网表/配置中已有的值，且 `llm.extractions[].source` 会记录来源。

### host 模式工作流

```bash
# 第一遍：生成请求（不会调用任何模型）
margin-sentinel scan --project cases/violation/MarginViolation1205033104.eprj3 \
  --out reports --report-name violation \
  --llm host --llm-requests-out reports/llm-requests.json

# 宿主 Agent（Qoder / Claude Code / Codex 等）读取请求，
# 把模型返回写入 reports/llm-responses.json，键为请求 id：
# {
#   "datasheet:C14663": {"voltage_max_v": 50, "power_w": null,
#                        "current_rating_a": null,
#                        "evidence": "DC voltage 50 V", "confidence": 0.9},
#   "finding:power:R1": "更换为额定功率不低于 2.88 W 的电阻。"
# }

# 第二遍：应用宿主响应并改写建议
margin-sentinel scan --project cases/violation/MarginViolation1205033104.eprj3 \
  --out reports --report-name violation \
  --llm host --llm-responses reports/llm-responses.json \
  --rewrite-suggestions
```

`fixture` 模式用于离线测试：样本文件明确标注 `SYNTHETIC FIXTURE — NOT A MANUFACTURER DATASHEET`，报告中的 `llm.mode` 为 `fixture`，不会伪装成真实模型输出。详细调用约定见 [`SKILL.md`](SKILL.md)。

### openai 兼容模式

```bash
export MARGIN_LLM_API_KEY='...'
margin-sentinel scan --project ... --llm openai --rewrite-suggestions
```

`configs/default.json` 的 `llm.base_url` / `llm.model` / `llm.api_key_env` 可覆盖默认值。仓库中不保存任何密钥。

## 测试与验收

```bash
# 全部测试（单元 + 三个真实工程的端到端审查）
bash scripts/run_all.sh

# 仅单元测试（不需要 lceda-pro / Xvfb）
python3 -m pytest -q -m 'not e2e'
```

本机实测：**71 passed**。端到端测试在缺少 `lceda-pro` 或 Xvfb 时自动 skip，不会伪造通过。

验收对照见 [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md)。

## 目录结构

```text
oshw-margin-agent/
├── README.md
├── SKILL.md                     # Agent 宿主调用说明、提示词、错误处理
├── pyproject.toml
├── configs/default.json         # 规则配置
├── margin_sentinel/
│   ├── cli.py                   # margin-sentinel scan / doctor
│   ├── eda.py                   # lceda-pro CLI 封装、工程复制
│   ├── js/export.js             # 编辑器内导出脚本（网表 + BOM）
│   ├── netlist.py               # .enet / UTF-16 BOM 解析
│   ├── normalize.py             # 属性别名、单位解析
│   ├── rules.py                 # 耐压 / 功率 / 电流规则
│   ├── llm.py                   # none / fixture / host / openai 适配器
│   ├── pipeline.py              # 端到端流水线
│   └── report.py                # JSON + Markdown 报告
├── cases/
│   ├── normal/                  # 真实 .eprj3 + case.json
│   ├── marginal/
│   └── violation/
├── fixtures/                    # 离线 LLM 样本（明确标注为 fixture）
├── reports/                     # 三个案例的参考输出
├── scripts/
│   ├── build_case.js            # 通过编辑器 API 创建案例
│   ├── build_cases.py           # 批量创建三个工程
│   ├── run_cases.sh             # 重新生成参考报告
│   └── run_all.sh               # 一键测试
└── tests/                       # 单元 + 端到端
```

## 已知限制

1. **导出依赖“已打开并激活”的文档。** 未激活页面的网表/BOM 为空；`export.js` 已逐页 `openDocument` 并等待一致性，但跳过页仍会在 `warnings` 中列出。报告只代表成功导出的页面。
2. **T 型连接需要 junction。** 自动生成的导线如果只是端点相交而未放置 junction，电气连接可能不符合预期。`scripts/build_case.js` 生成的工程虽已用导出的网表验证网络名，但版图/布线仍需在 GUI 中目视复核。
3. **自动网络名不会自动有电压。** 如 `$1N5`、`NetC1_2` 这类网络必须写入 `rails` 映射，否则相关检查为「待确认」。
4. **headless 的硬性条件。** 必须有 X display（如 Xvfb）、必须以非 root 用户运行；`--no-sandbox` 不被 CLI 接受；没有 DISPLAY 会报 `SPAWN_OWNER_TIMEOUT` / `GLDisplayEGL::Initialize failed`。
5. **BOM 编码。** 编辑器落盘的 CSV 是 UTF-16LE 带 BOM、Tab 分隔；本工具能解析，但 Excel/其他脚本直接按 UTF-8 读会乱码。
6. **网表类型。** 实测 `JLCEDA`（JSON）、`Protel2`、`PADS` 可导出；`EASYEDA`、`ALLEGRO`、`JLCEDA_PRO` 返回 `null`。
7. **规则范围有限。** 目前只有稳态耐压、电阻功率、电阻电流；没有热设计、浪涌、EMC、寿命、降额曲线、多引脚器件内部功耗等检查。电容只做耐压，不做纹波电流。
8. **额定值来自器件库/配置，可能缺失或过时。** 工具不会猜；缺失即「待确认」。使用 `part_ratings` 或手册抽取时必须能给出出处。
9. **手册抽取依赖可复制文本。** 扫描版 PDF 需要 OCR；`pdftotext` 失败会作为警告，不会伪造抽取结果。
10. **案例是自动生成的测试电路。** 已通过导出的网表验证连接关系，但没有做人工原理图审美/布线评审；它们用于验证审查流水线，不代表可直接投产的设计。
11. **不替代签核。** 报告是规则计算结果，临界/待确认项必须由工程师结合手册、工况和降额标准复核。
