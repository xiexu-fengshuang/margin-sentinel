# 真实公开工程验证：EDA-Pager 寻呼机

本文件记录一次真实、可复现的公开工程审查。所有结论来自本机 `lceda-pro` 实际导出与本工具实际运行，没有编造下载、器件或手册数据。

> 2026-12-15 再次从校验过的原始附件导入，得到 1 项临界、42 项通过、52 项待确认。第 1 至 8 节保留历史运行口径，第 9 节以当前脚本为准。[四个公开工程的汇总](BOARD_BENCHMARK.md)含此次复验。当前版本不使用电阻过载电压作为连续工作限值。5 个位置通过型号与阻值约束匹配了手册，详情见[电阻限值复核](WORKING_LIMITS.md)。

## 1. 来源与许可

| 项目 | 内容 |
| --- | --- |
| 平台 | OSHWHub / 立创开源硬件平台 |
| 工程名 | EDA-Pager寻呼机（EDA-Pager） |
| 工程链接 | https://oshwhub.com/course-examples/eda-pager |
| 工程 UUID | `d6f7528f939246efa27ed7e0ba022c6f` |
| 作者 | JasonYANG170（`jasonyang17`） |
| 归属团队 | EDA课程案例团队 |
| 许可 | GPL 3.0（OSHWHub API `license` 字段） |
| 平台转载标记 | `allow_reprint=false` |
| 原始附件 | `EDA-Pager寻呼机.zip`，18,503,753 字节，MD5 `718e950d1f18ede6bd8b2780f8838ce9` |
| 附件直链 | `https://image.lceda.cn/oshwhub/project/attachments/767338361df04355b444ff52186ffc18.zip` |
| 下载是否需登录 | 否。2026-12-05 用 `curl -4 -L` 匿名下载成功。首次 179 s 超时，第二次加 `--retry 3 --max-time 300` 成功。 |

由于平台标记 `allow_reprint=false`，本仓库**不提交**上游工程压缩包和转换后的原理图/PCB 源文件，只提交审查报告、复现脚本和来源说明。上游版权归原作者/团队所有。

## 2. 获取与格式转换

原始 zip 内硬件工程为：

```
EDA-Pager寻呼机/硬件工程/ProPrj_EDA-Pager_2026-01-29.epro2
```

`.epro2` 实际是一个 zip（`project2.json` + `EDA-Pager.epru`），不是 `.eprj3` 文件夹。实测：

- `lceda-pro open --path xxx.epro2` 会创建 session，但 `getCurrentProjectInfo` 为 `undefined`，无法导出。
- 改名为 `.eprj2` 同样失败（内容仍是旧 `.epru` 格式，不是单文件数据库）。
- `lceda-pro open --path` 的公开支持格式只有 `.eprj`、`.eprj2`、`.eprj3`、`.elib`。

可用的官方转换路径是编辑器 API `eda.sys_FileManager.importProjectByProjectFile`：

```js
const file = await eda.sys_FileSystem.readFileFromFileSystem(path);
const imported = await eda.sys_FileManager.importProjectByProjectFile(
  file,
  "EasyEDA Pro",
  { importOption: "ImportDocumentExtractLibraries", associateFootprint: true, associate3DModel: false },
  { operation: "Offline Client Local Path", folderPath: "/home/user/LCEDA-Pro/projects/real-eda-pager", fileFormat: "eprj3" }
);
```

关键点是 `saveTo` 使用 **Offline Client Local Path** 形态并显式指定 `fileFormat: "eprj3"`。返回：

```json
{"itemType":"Project","uuid":"45e9d0db1af000d8f12497ca51407860df2d8e3df0c1b8c15245d3b7d8199bb9","friendlyName":"EDA-Pager","teamUuid":"0819f05c4eef4c71ace90d822a990e87"}
```

输出为 4.2 MB 的离线 `.eprj3` 文件夹，包含 1 个 Board、1 个原理图页 `P1`、1 个 PCB。转换脚本见 `scripts/import_project.js`，一键复现见 `scripts/fetch_real_case.sh`。

## 3. 工程规模

从真实导出的 JLCEDA JSON 网表统计：

| 指标 | 数值 |
| --- | --- |
| Board 数 | 1 |
| 原理图页 | 1（Board1/P1） |
| 元件数 | 64 |
| BOM 行 | 64 |
| 网络数 | 50 |
| 已连接引脚数 | 244 |
| 网表文件大小 | 237,206 字节 |
| BOM 文件大小 | 5,290 字节 |

工程包含 ESP32-C3 模组、ML307C LTE 模组、IP5306 电源 SOC、JW5359 降压、Type-C、SIM 卡座、LED、蜂鸣器、按键等，适合暴露真实库属性差异。

## 4. 审查命令与耗时

基础运行：

```bash
python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports \
  --report-name eda-pager-mapped \
  --work-root /home/user/margin-work \
  --redact
```

宿主 LLM 运行：

```bash
python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports \
  --report-name eda-pager-host \
  --work-root /home/user/margin-work \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --llm-requests-out demo/out/eda-pager/ip5306-requests.json \
  --redact
```

实测耗时（含 headless 打开工程、导出网表/BOM、规则计算、写报告）：

| 运行 | 耗时 |
| --- | --- |
| 默认配置，无 rail 映射 | 10.63 s |
| `configs/eda-pager.json` | 约 10 s |
| 宿主 LLM（读取本地手册文本并应用响应） | 11.24 s |

## 5. 报告结论数量

三组结果使用同一工程、同一规则阈值（绝对最大值 80% 临界、100% 违规；工作上限 >100% 违规）：

| 运行 | 配置 | 总项 | 违规 | 临界 | 通过 | 待确认 | verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | 默认配置，无 rail 映射 | 95 | 0 | 0 | 11 | 84 | `incomplete` |
| B | `configs/eda-pager.json`（显式 rail + 别名） | 95 | 0 | 1 | 42 | 52 | `warn` |
| C | B + 宿主 LLM 提取 IP5306 手册 | 95 | 0 | 1 | 42 | 52 | `warn` |

A 的 84 个待确认中，57 个是网络电压未映射、13 个是电流无法推算；B 把 `$1Nx`、`USB5V`、`VBAT`、`3.3V`、`+3.9V` 等节点按原理图映射后，非零应力可判定项变为 42 项（36 耐压 + 6 电阻功率）。B 剩余 52 个待确认：13 个缺耐压属性、26 个电位差为 0（同网或两端映射到同一电压）、12 个无法仅由电压推算工作电流、1 个多电源域单一额定值可能低估应力（U2，`multi_rail_understated`）。U6（IP5306）的 6 V 绝对最大输入电压由本地料号缓存 `data/part_ratings/C181692.json` 提供，5 V / 6 V = 83.3% 判为临界，`limit_source=cache:C181692`；C 的宿主抽取仍记录在 `llm.extractions`，但缓存已提供耐压，`applied=[]`，计数与 B 相同。

> 缓存上线前的 2026-12-05 快照：B 为 `0/0/42/53`（`incomplete`），C 为 `0/1/42/52`（`warn`），U6 来源为 `llm extraction`。旧报告保存在 commit `fac3d2b`，本文件下方涉及抽取门禁的复跑记录也保留当时结论。

完整报告：

- `real-cases/eda-pager/reports/eda-pager-default.md`
- `real-cases/eda-pager/reports/eda-pager-mapped.md`
- `real-cases/eda-pager/reports/eda-pager-host.md`
- 对应 JSON 含 `diagnostics.unknown_reasons`、每条 finding 的 `inputs`（公开版已省略 `unmapped_nets` 与引脚明细）。

### 5.1 与上一次报告对比

同一工程复跑后，可用 `scripts/diff_reports.py` 只关注本次新增或恶化的项：

```bash
python3 scripts/diff_reports.py \
  real-cases/eda-pager/reports/eda-pager-mapped.json \
  /tmp/eda-pager-rerun.json \
  --fail-on-new --json-out /tmp/eda-pager-diff.json
```

脚本按 finding `id` 匹配，缺少 `id` 时回退到 `(rule, designator, parameter)`；`generated_at`、绝对路径等运行元数据不参与比较。`pass→unknown` 单独记为 `unknown_added`，不会被当成 `improved`，也不触发 `--fail-on-new`；`config`/`project` 不一致时会打印警告但继续对比。

### 5.2 抽取电流门禁复跑

电流门禁上线后用同一工程、同一配置复跑 host 运行（C）到 `/tmp/eda-rerun`：95 条 finding 与当时存档报告完全一致，汇总仍为 `0 violation / 1 critical / 42 pass / 52 unknown`，`scripts/diff_reports.py --fail-on-new` 返回 `new=0 worsened=0`；A/B 使用 `--llm none`，不经过抽取路径，当时计数保持 95 项及 `0/0/11/84`、`0/0/42/53`。电流规则仍为 `0 violation / 0 critical / 0 pass / 13 unknown`。原因是本工程只有 IP5306 有手册文本，其 `current_rating_a` 原本就为 `null`；其余器件的电流额定值来自库属性或 `part_ratings`，不属于 extraction 来源。因此仅电流门禁不改变本工程任何计数。

> 2026-12-07 加入离线料号缓存后，B 因 `C181692.json` 的 6 V 耐压从 `0/0/42/53` 变为 `0/1/42/52`；C 的计数不变但 `limit_source` 由 `llm extraction` 变为 `cache:C181692`，抽取 `applied` 为空。三组报告已按当前代码和默认缓存重新生成，见第 5 节表格。

## 6. 实际发现的问题

### 6.1 IP5306 输入耐压裕量不足（临界）

- 位号：U6，IP5306（LCSC C181692）。
- 施加电压：USB5V / +5V = 5 V。
- 手册限额：第 6 节极限参数，端口输入电压范围 VIN = **-0.3 ~ 6 V**；第 7 节推荐工作条件最大输入 5.5 V。
- 计算：5 V / 6 V = **83.3%**，超过 80% 降额线 → 临界。
- 说明：这是“裕量审查”结论，不代表器件已经损坏。按推荐工作上限 5.5 V 计算为 90.9%，同样低于 20% 裕量。建议复核 USB 输入浪涌/钳位，或选择更高耐压的电源 SOC/前端保护。
- 证据：`real-cases/eda-pager/reports/eda-pager-host.json` 中 `designator=U6`、`rule=voltage` 的 finding，`limit_source` 为 `cache:C181692`（缓存值来自 IP5306 手册第 6 节；`llm.extractions` 中仍保留同值的手册抽取记录），`inputs.stress_mode=to_ground`、`distinct_potentials=2`；完整网络明细已在公开报告中脱敏。

### 6.2 无法判定的项目

- 13 项缺最大额定电压：4 个 LED（19-217/GHC-YR1S2/6T）、2 个测试点、SIM 卡座、IPEX 天线座、L1/L2 电感、U1 LCD、U3 LTE 模组、U4 JW5359。U6（IP5306）的耐压已由料号缓存补齐，不再属于此项。这些器件在库属性和缓存中没有耐压字段，报告明确列为“待人工确认”，没有静默通过。
- 12 项工作电流无法由网络电压推算：L1/L2 电感、Q1 MOSFET、PW1/SW1/SW2/SW3/SW5-SW8 按键、USB1/USB2 连接器。它们有电流额定值，但没有电阻值，不能只用 `U/R` 估算；报告给出 `current_stress_unavailable` 原因，并提示用 `current_estimates` 提供工作电流。另有 1 项电流因两端电位差为 0 判 `zero_voltage_differential`。
- 26 项电位差为 0：包括 13 个耐压项、12 个电阻功率项和 1 个电流项。它们并非真的“0 应力通过”，而是两端网络被映射到同一电压（或同网），无法由现有数据确定器件实际压降；报告提示若为串联元件需提供工作电流/压降。
- 串联拓扑电流估算在 EDA-Pager 覆盖 0 条：4 个 LED 没有额定电流，且 A/K 分别接在 `$1N33`/`$1N34`/`$1N36` 之间，不存在“LED + 单只串联电阻到已知电源/地”的支路；有电流额定的器件是电感、开关、MOSFET、连接器，也没有两端网络电压均已知的电阻。复跑前后电流 unknown 均为 13 项（12 项 `current_stress_unavailable` + 1 项 `zero_voltage_differential`），总 unknown 52 项、通过 42 项、临界 1 项不变。
- 1 项多电源域单一额定值：U2（ME6217C33M5G，5 V/6.5 V）有多个不同引脚电位，但只有一个额定值；工具无法确认该限值适用于最低电位引脚，按 `multi_rail_understated` 列入待确认，避免以较高电位域的共同限值静默通过。Q1（AO3400A，5 V/30 V）的比值只有 16.7%，低于守卫下界，按明确低应力正常通过。
- `LET_ANT` 是 RF 网络，未做 DC rail 映射；U3/RF1 因此保留未映射提示。RF 网络不应按 DC 电压审查，后续可用配置显式标记为不适用。

### 6.3 未发现的问题

- 6 个电阻功率检查通过（含 10k/82k 等可确定非零压差的电阻）；另有 12 个电阻两端映射到同一电压，电位差为 0，按 `zero_voltage_differential` 列入待确认，不再以 0 uW 通过。
- 36 个可判定的耐压检查通过（电容 25–100 V、电阻 150 V、MOSFET 30 V、开关 12 V、USB 5 V 工作上限等；Q1 以 16.7% 正常通过）；13 个因两端映射到同一电压、电位差为 0 列入待确认；另有 1 个多电源域器件（U2）因单一额定值可能低估低电位引脚应力列入 `multi_rail_understated` 待确认。
- 没有发现超过 100% 的违规项。

## 7. 真实工程暴露的误报/漏报与修复

| 现象 | 类型 | 根因 | 修复 | 验证 |
| --- | --- | --- | --- | --- |
| ESP32-C3 3.3 V 供电 / `Voltage - Supply` 3.6 V，原会按 80% 判临界 | 误报 | 把“推荐工作上限”当成绝对最大值 | 引入 `voltage_limit_class=operating`，工作上限只在 >100% 时判违规 | U5 现在通过（91.7%） |
| USB Type-C 5 V 额定 / 5 V 工作，原会按 80% 判违规 | 误报 | 连接器额定电压不是绝对最大耐压 | 连接器/开关的 `Voltage Rating` 归为 operating | USB1/USB2 通过 |
| `<unconnected>` 引脚导致整颗器件无法判定 | 误报 | 空网络被当成未映射 rail | 跳过空网络和 `<unconnected>` | USB1/CARD1 的 inputs 只保留已连接网络 |
| 电阻 `Overload Voltage (Max)` 未被识别，误报“缺少耐压” | 漏报 | 别名表只有 `Voltage-Supply(Max)` | 增加电阻专用别名 | R3/R5/R6/R7/R18 读到 150 V |
| 电容 `Voltage Rated` 未被识别 | 漏报 | 别名表没有该字段 | 增加电容专用别名 | C10/C14 读到 25 V |
| 开关 `Voltage Rating (DC)` 未被识别 | 漏报 | 库字段带 `(DC)` 后缀 | 增加开关/连接器别名 | PW1 读到 12 V |
| MOSFET/电感/连接器电流字段未识别 | 漏报 | 只查通用 `Current Rating` | 增加 `Vdss`、`Id`、`Pd`、`Rated Current`、`Current Rating-Power` 等按类型别名；`Pd` 会解析进额定值字段，但功率规则当前只对电阻计算 | Q1 30 V/5.8 A/1.4 W；L1 2.8 A；USB1 3 A |
| `3V~3.6V`、`-0.3~6V` 等范围解析为 None | 漏报 | 只支持单值 | 解析电压范围并取最大值 | U5 3.6 V、U2 6.5 V、B 嘴 5 V |
| `$1N17` 等自动网络名无法判定 | 漏报风险 | 名称无电压语义 | 新增 `--rail NET=VOLT` 和 `configs/eda-pager.json` 示例；报告中列出全部未映射网络 | B 组 42 项非零应力通过，A 组 69 项 rail_unmapped |
| 初次把 `SPK+` 映射成 5 V，导致 U5 误判违规 | 映射假设错误 | 蜂鸣器由 GPIO 驱动，节点实际是 3.3 V 逻辑 | 按原理图改为 3.3 V | U5 恢复通过 |
| 两端都映射到 3.3 V 的电阻被算成 0 uW 并通过 | 假通过 | `max-min` 对同电压网络得 0，未区分“确实无压差”和“无法确定压降” | 同网/零电位差 → `zero_voltage_differential`，提示串联元件需工作电流/压降 | 13 耐压 + 12 功率由 pass 转 unknown，1 电流项原已 unknown |
| 多电源域器件只用最高电位域的共同限值，低电位引脚可能假通过 | 假通过 | 单一额定值无法证明适用于低电位引脚 | 多脚器件在通过边界与其 50% 下界之间判 `multi_rail_understated`，低于下界按正常通过；两个已连接端子的两端负载按引脚间压差，连接器/开关等触点类及 IC/模块/MOSFET（即使只连两脚）按对地最高电位（按已连接引脚数，空置封装引脚不计） | U2 由 pass 转 unknown；Q1 16.7% 按 pass；IP5306 5/6=83.3% 仍为 critical |
| 0Ω 电阻触发 `ZeroDivisionError`，CLI 未捕获 | 崩溃 | 功率/电流直接用 R 作分母 | R ≤ 0 → `zero_resistance`；限值入参必须 >0 | 新增回归测试，流水线继续输出报告 |
| 多 Board 同位号 finding id 重复 | 报告歧义 | `id = rule:designator` | 改为 `rule:component_id`，多页同 component_id 合并引脚 | `test_finding_id_uses_component_id_not_designator` |
| 多电源域 IC 单一额定值造成假违规 | 误报 | 所有引脚取 max-min，再用一个限值 | 多脚器件按对地最高电位；多电位且超限 → `multi_rail_ambiguous` | 5 V/3.6 V 示例不再判违规 |
| 无 BOM 的 UTF-16LE BOM 被 gb18030 静默解成 NUL | 漏解析 | 只按 BOM 判断宽字符 | 按 NUL 字节分布选择 utf-16-le/be | `test_read_bom_decodes_bomless_utf16le_by_nul_bytes` |
| `warn` 同时表示“有临界”和“数据不全” | 语义混淆 | 三值 verdict | 增加 `incomplete`，四值 `fail/warn/incomplete/pass` | `test_verdict_distinguishes_incomplete_from_warn` |
| 公开报告含 64 器件表与 50 网络全引脚 | 转载风险 | 报告默认输出完整 components/nets | `--redact` 省略器件表、网络引脚、未映射清单和配置 rail 映射 | 三份真实报告重新生成并脱敏 |
| 6 次厂商验证中模型把典型工作电流当成额定电流 | 误报风险 | 抽取 `current_rating_a` 直接写入 `current_limit_a`，且无来源章节校验 | 抽取电流默认不写入限值、不参与判定；要求 `source_section` 指向绝对最大额定值章节，否则置 null 并记录 rejected 原因；人工 `part_ratings` 不受影响 | 新增缺章节/章节不匹配/旧 schema/人工配置优先/电流不参与判定测试；电流门禁单独上线时 EDA-Pager 计数不变 |
| 同一料号在多个工程中重复缺失耐压，手工 `part_ratings` 难以复用 | 数据重复/漏填 | 额定值只存在单工程配置里，换工程要重填 | 增加 `data/part_ratings/<供应商料号>.json` 本地缓存，带 `source_url`/`fetched_at`/`notes`，优先级低于器件属性和 `part_ratings`、高于 LLM 抽取 | IP5306 缓存命中 `cache:C181692`，B 由 0 临界/53 待确认变为 1 临界/52 待确认；缓存过期/非法条目跳过并告警 |

这些修复都由真实工程数据触发，并有对应单元测试覆盖（见 `tests/test_normalize.py`、`tests/test_rules.py`、`tests/test_report.py`）。

## 8. 卡点与替代方案

| 卡点 | 实际情况 | 处理 |
| --- | --- | --- |
| 公开工程硬件是 `.epro2`，CLI 不能直接 `open` | 已验证：session 创建但项目信息 undefined；改名 `.eprj2` 也失败 | 使用官方 `importProjectByProjectFile` + Offline Client Local Path + `eprj3` 转换成功 |
| 18 MB 附件下载偶发超时 | 首次 179 s 超时 | `curl -4 --retry 3 --max-time 300` 重试成功 |
| 部分公开工程可能要求登录 | 本工程匿名可下载，未遇到登录墙 | 未使用任何登录绕过；若后续工程需登录，记录卡点并换公开工程 |
| 平台 `allow_reprint=false` | GPL 3.0 但平台不允许转载 | 不提交上游源文件，只提交报告与复现脚本 |
| 自动网络名无法自动推断 | `$1Nx` 无电压语义 | 提供配置式/`--rail` 映射示例，未映射时明确列为待确认，不猜测 |
| 只有 1 个真实工程 | 任务要求 1–2 个 | 当时先验证转换、别名、映射、host 手册。当前另测了三个公开工程，见[多板复验](BOARD_BENCHMARK.md) |

## 9. 复现步骤

Windows 可按[四个工程的复验步骤](BOARD_BENCHMARK.md#3如何复现)配置环境变量并保存第 1 节所列原始 ZIP。仅测试寻呼机时无需克隆 Viewer 工程。

```powershell
python scripts/benchmark_boards.py --case EDA-Pager --work-root "$env:MARGIN_EDA_WORK_ROOT" --pager-archive real-cases/downloads/eda-pager.zip --output demo/out/pager-benchmark.json
```

如需保留工程副本，运行 `python scripts/import_pager.py --work-root "$env:MARGIN_EDA_WORK_ROOT"`。默认输出为 `real-cases/eda-pager/EDA-Pager.eprj3`。指定新位置可加 `--output`，已有目录不会被覆盖。

Linux 用户可直接运行以下脚本。请将 `MARGIN_EDA_WORK_ROOT` 指向客户端允许的工程根目录。

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev]'
bash scripts/fetch_real_case.sh
```

脚本执行：

1. 匿名下载 18 MB 原始 zip 到 `real-cases/downloads/`（git 忽略）。
2. 校验附件 SHA-256，只读出指定 `.epro2` 内容。已有本地工程时跳过下载和转换。
3. 通过 `lceda-pro` 的 `importProjectByProjectFile` 转成离线 `.eprj3`。
4. 复制到 `real-cases/eda-pager/EDA-Pager.eprj3`（git 忽略）。
5. 用 `configs/eda-pager.json` 运行脱敏审查，输出到 `demo/out/eda-pager/`。

宿主 LLM 复现：

```bash
python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out demo/out/eda-pager \
  --report-name eda-pager-host \
  --llm host \
  --llm-responses docs/host-run/ip5306-bound.json \
  --llm-requests-out demo/out/eda-pager/ip5306-requests.json \
  --redact
```

## 10. 限制

- 本工程只有 1 个原理图页。多页导出见 [X86-PC 及 H610 的复验](BOARD_BENCHMARK.md)。
- 规则只对电压、电阻功率、可推算电流做降额；电感/开关/连接器的电流需要人工提供工作电流。
- `$1Nx` 和 `LET_ANT` 等网络的映射是人工按原理图给出的**上限假设**，不是 EDA 自动推导；映射错误会产生误报（本次 `SPK+` 已修正一次）。
- 报告中的器件额定值优先来自库属性，其次 `part_ratings`、本地料号缓存；都没有时才由 host LLM 从提供的手册文本抽取。缓存值有抓取日期和来源，超过 `max_age_days` 会被跳过；本报告不使用任何未授权 API。
- 本报告是规则审查，不替代器件手册、热设计、EMC、安规和工程评审。
