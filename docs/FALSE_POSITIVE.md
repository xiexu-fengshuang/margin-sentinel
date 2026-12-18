# 真实工程验证与误报率统计

本文件说明如何用 `scripts/false_positive_report.py` 把工程师的逐条复核变成可核对的误报率数字，以及新增真实公开工程时的操作步骤。

误报率只在独立复核人完成标注后才有效。仓库提供标注表和统计工具；没有独立复核人签字的标注表只统计绝对计数，不输出误报率百分比，任何未经独立复核的误报率数字都不应写进 README 或提交材料。

## 1. 统计口径

每条结论由工程师填写一个 `verdict`：

| verdict | 含义 |
| --- | --- |
| `agree` | 工具对这条结论的判定是正确的 |
| `disagree` | 工具对这条结论的判定是错误的 |
| `uncertain` | 复核人无法判断；单独计数，永远不算作同意 |
| 留空 | 尚未复核 |

同一个 `verdict` 按工具自己的结论分别计入不同指标：

| 工具结论 | agree | disagree |
| --- | --- | --- |
| 违规 / 临界 | 确认（真阳性） | 误报（假阳性） |
| 通过 | 通过确认 | 通过被推翻 |
| 待确认 | 理由成立 | 应能判定 |

指标定义：

- **误报率** = 误报 /（确认 + 误报），只统计工具判为违规或临界的结论。
- **通过被推翻**：工具判为通过、工程师认为有问题的结论数。
- **应能判定**：工具判为待确认、工程师认为本可判定的结论数。
- **漏报**：工具完全没有报告、由工程师在标注表中补充的真实问题数。

注意：违规/临界结论很少的真实工程（例如 EDA-Pager 只有 1 条）会让误报率的样本量很小，应同时报告「确认 + 误报」的绝对数量，不要只给百分比。

## 2. 操作步骤

以下命令在仓库根目录执行；Windows 上用 `py -3.12` 代替 `python3`。

### 2.1 生成空白标注表

同一个工程的多份报告（例如默认配置、显式 rail 映射、宿主模式）共用一份标注表，因为同一器件在同一条规则下的 finding id 相同。

```bash
python3 scripts/false_positive_report.py init \
  --report real-cases/eda-pager/reports/eda-pager-default.json \
  --report real-cases/eda-pager/reports/eda-pager-mapped.json \
  --report real-cases/eda-pager/reports/eda-pager-host.json \
  --out real-cases/eda-pager/labels/eda-pager.csv
```

生成的 CSV 为带 BOM 的 UTF-8，可直接用 Excel 打开。列含义：

| 列 | 说明 |
| --- | --- |
| `kind` | `finding`（默认，对应报告中的一条结论）或 `missed`（工具漏报的问题，需要手工添加行） |
| `id` | finding id，例如 `power:gge116`；`missed` 行留空 |
| `designator` | 位号 |
| `rule` | `voltage` / `power` / `current` |
| `verdict` | `agree` / `disagree` / `uncertain`，或留空 |
| `note` | 复核依据（手册章节、实测电压、器件属性出处）；`disagree` 和 `missed` 行应填写 |
| `report` | 可选。留空表示这一行对该工程的每份报告都适用；填写某个报告的文件名（例如 `eda-pager-host.json`）则只对该报告适用 |
| `reviewer` | 可选。填写复核人的名字。只要有一行已标注的 `verdict` 没有署名，或署名为 `self` / `author` / `unverified`（不区分大小写），整张表按「未经独立复核」处理：只给绝对计数，不输出误报率百分比 |

同一个工程的多份报告共用一份标注表，因为同一器件在同一条规则下的 finding id 相同。但同一条结论在不同配置下的判定可能不同（EDA-Pager 的 95 条结论中有 32 条属于这种情况），例如某个芯片在没有电源轨映射时是「待确认」，有了映射或手册数据后变成「临界」。如果对两份报告的结论都认同，填一行、`report` 留空即可；如果只认同其中一份，就为每一份报告各填一行并写明 `report`，针对具体报告的行优先于留空的行。

### 2.2 工程师逐条复核

复核时需要对照原理图和器件手册，重点看三件事：

1. **施加的电压是否正确**：网络电压映射（`rails`、`--rail`）是否符合原理图的实际供电。
2. **额定值是否正确**：`limit_source` 指向的器件属性或手册值是否适用于这个器件和这个引脚。
3. **待确认的理由是否成立**：是数据确实缺失（理由成立），还是工具本可以用现有信息判定（应能判定）。

发现工具没有报告的真实问题时，在表末追加一行，`kind` 填 `missed`，并填写 `designator`、`rule` 和 `note`。

### 2.3 生成统计

```bash
python3 scripts/false_positive_report.py summarize \
  --labels real-cases/eda-pager/labels/eda-pager.csv \
  --report real-cases/eda-pager/reports/eda-pager-default.json \
  --report real-cases/eda-pager/reports/eda-pager-mapped.json \
  --report real-cases/eda-pager/reports/eda-pager-host.json \
  --out docs/false-positives/eda-pager.md \
  --json-out docs/false-positives/eda-pager.json \
  --require-complete
```

- 未加 `--require-complete` 时，未标注的结论只计数，不报错，便于分批评审。
- 加 `--require-complete` 后，只要还有未标注的结论就退出码 1，适合在提交前确认标注已经完成。
- 标注表有问题（verdict 拼写错误、id 重复、id 在任何报告中都不存在、`missed` 行缺少说明）时退出码 2，并指出出错的行号。
- Markdown 输出包含汇总表、指标定义、被推翻的结论清单和漏报清单。

## 3. 新增一个真实公开工程

真实网表导出需使用支持 CLI 的嘉立创 EDA 专业版。Windows 已在 4.1.128 验证实机导出和选中回读。旧版 3.2.175 未通过 CLI 验证。Linux 需另行准备显示服务。环境配置与工作目录要求见[复验说明](BOARD_BENCHMARK.md)。

1. **选择工程**。优先选择符合以下条件的公开工程：
   - 许可证允许下载和使用；平台标注禁止转载的，仓库只保存脱敏报告；
   - 电压高于 5 V，最好是电源、电机驱动、电池管理等场景，这样才能覆盖现有 EDA-Pager 低压工程没有的应力区间；
   - 至少包含若干带额定值属性的库器件，以及稳压器或电源芯片（便于 `scripts/infer_rails.py` 推断电源轨）。

2. **下载并转换**。参照 `docs/REAL_CASE.md` 的做法：记录工程链接和许可证；`.epro2`/`.eprj2` 旧格式工程用 `scripts/import_project.js` 通过官方 API 转为 `.eprj3`。

3. **先推断电源轨**。先运行一次第 4 步中不带 `--config` 的命令，得到默认配置下的导出网表；然后在任意系统上运行：

   ```bash
   python3 scripts/infer_rails.py --netlist real-cases/<工程名>/exports/<网表>.enet \
     --out /tmp/rails-draft.json --config-snippet /tmp/rails-snippet.json
   ```

   逐条核对证据后，把确认过的网络写入 `configs/<工程名>.json` 的 `rails`。

4. **生成报告、导出文件和标注表**（Linux，一条命令）。

   ```bash
   python3 scripts/add_real_case.py --project /path/to/Board.eprj3 --name <工程名>
   # 确认电源轨映射后，再生成带映射的报告和标注表：
   python3 scripts/add_real_case.py --project /path/to/Board.eprj3 --name <工程名> \
     --config configs/<工程名>.json
   ```

   脚本会用默认配置和指定配置各扫描一次，把脱敏报告写到 `real-cases/<工程名>/reports/`，把原始网表与 BOM 复制到 `real-cases/<工程名>/exports/`（已在 `.gitignore` 中忽略，因为这些文件包含上游设计），并生成 `source.json` 和空白标注表 `real-cases/<工程名>/labels/<工程名>.csv`。只有允许转载的工程才可以加 `--no-redact`。

5. **补全来源信息**。填写 `real-cases/<工程名>/source.json` 中的 `source_url`、`license`、`allow_reprint`，并在 `docs/REAL_CASE.md` 中追加该工程的来源、规模和配置。

6. **标注与统计**（任意系统）。按第 2 节填写标注表，然后运行：

   ```bash
   python3 scripts/false_positive_report.py summarize \
     --labels real-cases/<工程名>/labels/<工程名>.csv \
     --report real-cases/<工程名>/reports/<工程名>-default.json \
     --report real-cases/<工程名>/reports/<工程名>-mapped.json \
     --out docs/false-positives/<工程名>.md \
     --json-out docs/false-positives/<工程名>.json \
     --require-complete
   ```

7. **记录结论**。把误报率、通过被推翻、应能判定和漏报的数量写入 `docs/REAL_CASE.md`，并在 README 的真实工程部分引用。只有 `reviewer` 列由独立复核人署名后，统计产物才会给出误报率百分比。

### 候选工程（2026-12-07 核对）

以下工程均为嘉立创 EDA 专业版工程，但平台页面都不提供匿名下载，工程文件需要从作者给出的网盘或附件获取后，再按上面的步骤转换。两个工程都标注了禁止转载或非商业许可，仓库中只能保存脱敏后的结论。

| 工程 | 链接 | 场景与电压 | 许可 | 工程文件来源 |
| --- | --- | --- | --- | --- |
| 24V3A 反激电源（UC3842） | <https://oshwhub.com/zeruns/24v3a-Flyback-Power-Supply-uc384x> | 离线反激电源，85–265 VAC 输入、24 V 输出，含 200 V 级 MOSFET 与 RCD 吸收 | CC BY-NC-SA 4.0，未经作者授权禁止转载 | 作者提供的 123 云盘 / 百度网盘 |
| TMC 两层板步进电机驱动（TMC2208/2209/2226） | <https://oshwhub.com/onnsenn/tmc2209> | 步进电机驱动模块，电机供电为独立电源轨（页面未给出具体电压，需以工程为准），含采样电阻和 LED | CC BY-NC 3.0，禁止商业用途 | 页面附件为空，需联系作者或从页面设计图导出 |

说明：这两个工程的许可都带有非商业条款。把它们用作审查工具的测试输入前，请先确认符合赛事和许可证的要求；如果不确定，优先选择 MIT、GPL 或 CC BY 许可的工程。

## 4. 已知限制

- 统计只反映已标注的结论；`uncertain` 和未标注的结论不参与误报率，但会单独列出。
- 同一份标注表应用于同一工程的多份报告时，统计的是「结论条数」而不是「器件个数」，同一器件在不同配置下的结论会分别计数。默认每行标注对所有报告生效，需要区别对待时用 `report` 列指定报告。
- 误报率依赖复核人的判断；`note` 列是唯一可追溯的依据，应在公开统计前保留。
