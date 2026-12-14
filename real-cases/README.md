# 真实公开工程验证

本目录保存 OSHWHub/立创开源平台公开工程的真实审查报告，不提交上游工程源文件。

| 工程 | 来源 | 许可 | 本地转换 | 报告 |
| --- | --- | --- | --- | --- |
| EDA-Pager 寻呼机 | https://oshwhub.com/course-examples/eda-pager | GPL 3.0（平台 `allow_reprint=false`） | `.epro2` → `.eprj3`（官方 CLI 离线导入） | `eda-pager/reports/` |

[四板实机复验](../docs/BOARD_BENCHMARK.md)另覆盖 RA6E2、X86-PC、H610，含 71 页的导出统计和同一网表的料号库对照。平台原理图与网表只在自己的本机复验。这里的 EDA-Pager 报告保留早期版本口径。当前工作电压处理见[连续工作限值](../docs/WORKING_LIMITS.md)。

复现 EDA-Pager 时将 `MARGIN_EDA_WORK_ROOT` 指向专业版允许访问的已有工程目录。脚本重用已有工程，新结果写入 `demo/out/eda-pager`，不会替换归档报告。

```bash
bash scripts/fetch_real_case.sh
```

脚本会下载 18 MB 原始附件到 `real-cases/downloads/`（已被 `.gitignore` 忽略），用
`lceda-pro` 的 `importProjectByProjectFile` 转成离线 `.eprj3`，再运行审查。

详细来源、规模、耗时、结论数量与限制见 [`docs/REAL_CASE.md`](../docs/REAL_CASE.md)。
上游工程版权归原作者 JasonYANG170 / EDA课程案例团队 所有；本仓库仅保留审查报告与复现脚本。
