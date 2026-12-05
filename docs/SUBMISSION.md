# 提交清单（SUBMISSION）

> 截至 2026-12-05。仓库：<https://github.com/xiexu-fengshuang/margin-sentinel>（public）。

## 1. 已具备

| 项目 | 状态 | 证据 |
| --- | --- | --- |
| 公开 GitHub 仓库 | 完成 | `gh repo view`：`visibility=PUBLIC`，topics 为 `ai-agent`、`eda`、`hardware-design`、`lceda`、`pcb` |
| README（安装、使用、规则、限制） | 完成 | `README.md`，含实测环境、CLI 用法、真实工程结论、17 条限制 |
| 验收表 | 完成 | `docs/ACCEPTANCE.md`，A0–A38 |
| 三个可复现案例 | 完成 | `cases/normal`、`cases/marginal`、`cases/violation`；`bash scripts/run_cases.sh` |
| 真实公开工程验证 | 完成 | `docs/REAL_CASE.md`；`real-cases/eda-pager/reports/`（已脱敏） |
| 宿主 LLM 模式真实手册运行 | 完成 | `docs/HOST_RUN.md`；IP5306 5 V / 6 V = 83.3% → 临界 |
| 单元 + 端到端测试 | 完成 | 本机 `119 passed`；无 EDA 环境 `115 passed, 4 skipped` |
| GitHub Actions（非 e2e） | 已生效 | `.github/workflows/ci.yml`，Python 3.10 / 3.12；run 47483447173 success |
| 版本统一 | 完成 | `pyproject.toml`、`margin_sentinel/__init__.py`、`margin-sentinel --version` 均为 `0.3.0` |
| 演示视频 | 完成 | `demo/margin-sentinel-demo.mp4`，3–5 分钟，独立 Xvfb `:21` 真实录制 |
| 分镜 / 旁白 / 复现说明 | 完成 | `demo/SCRIPT.md`、`demo/README.md` |
| 报告脱敏 | 完成 | 三份真实报告使用 `--redact`；不包含上游 64 器件 / 50 网络明细 |
| 明确“不替代签核” | 完成 | README 首段与限制 14；报告 Markdown 也有提示 |

## 2. 待办（需要用户/提交平台）

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 视频上传到指定平台 | 待办 | 视频文件已在 `demo/`；上传账号、标题、简介、封面由提交方填写 |
| 报名 / 参赛者信息 | 待办 | 需要用户提供并确认，工具不代填 |
| 实际提交表单 | 待办 | 仓库 URL、视频 URL、项目简介可直接取本仓库内容 |
| LICENSE | 待决策 | 当前仓库无 LICENSE；建议见第 4 节，选定后由用户确认再添加 |
| 第二个真实工程 | 可选 | 当前只验证 1 个公开工程；增加工程能提升泛化证据，但不是流程阻塞 |
| 多家模型厂商实测 | 未做 | 仅验证 `host` 模式（模型在宿主侧）与确定性 `fixture`；`openai` 兼容适配器未在本环境对接真实厂商端点，不应对外宣称“多厂商已测” |

## 3. 提交时的表述边界

建议在简介/视频说明中使用以下口径，避免过度承诺：

- “面向 JLCEDA Pro `.eprj3` 的原理图电气裕量审查工具，输出 JSON + Markdown 报告。”
- “真实工程 EDA-Pager：95 个审查项，43 项通过，1 项临界，51 项待确认；临界项为 IP5306 输入 5 V / 6 V = 83.3%。”
- “同网、零电位差、0Ω、多电源域单限值等无法可靠判定的情况标为 `unknown`，不当作通过。”
- “规则审查，不替代器件手册、热设计、EMC、安规和工程签核。”
- “公开报告已脱敏，不分发上游工程文件。”

不要使用：

- “自动完成硬件设计签核”“保证设计安全”“零漏报”；
- “已支持所有 EDA / 所有器件”；
- “多家大模型均已验证”（当前只有 host 模式真实手册运行）。

## 4. LICENSE 选项（供用户决定）

| 方案 | 优点 | 代价 / 注意 |
| --- | --- | --- |
| MIT | 最短、最宽松，便于他人复用和参赛展示 | 无专利明示许可；衍生作品可闭源 |
| Apache-2.0 | 宽松且含专利授权，适合工具/硬件周边生态 | 文件更长，需保留 NOTICE（如适用） |
| GPL-3.0 | 强 copyleft，衍生分发需开源 | 与部分商业/闭源集成不兼容，采用前需确认 |

建议：若希望广泛采用且不限制商业集成，选 **MIT**；若担心专利风险或后续企业采用，选 **Apache-2.0**；只有在明确要求衍生必须开源时才选 **GPL-3.0**。

注意：本仓库不包含 EDA-Pager 的上游工程文件；若未来引入第三方代码/数据，需单独核对其许可证，不能仅凭本仓库的 LICENSE 覆盖。

## 5. 提交前复跑

```bash
cd /data/shared/oshw-margin-agent
python3 -m pytest                 # 期望 119 passed
bash scripts/run_cases.sh         # normal / marginal / violation
margin-sentinel --version         # 0.3.0
ffprobe -v error -show_entries format=duration,size \
  -of default=noprint_wrappers=1 demo/margin-sentinel-demo.mp4
```

真实工程复跑需先按 `real-cases/README.md` 准备 `EDA-Pager.eprj3`；仓库不收录该文件。
