# 演示视频分镜、旁白与录制说明

- 文件：`demo/margin-sentinel-demo.mp4`
- 规格：1280×720，25 fps，H.264，无音轨；`ffprobe` 实测 203.08 秒（3:23），1,823,349 字节
- 录制现场：独立 Xvfb `:21` + `xterm` + `ffmpeg x11grab`；终端命令全部真实执行，未剪辑、未替换输出
- 生成部分：11 秒标题卡、12 秒结尾卡由 `ffmpeg` 生成；字幕由实际章节时间戳生成后压制
- 发布话题：标题或简介须完整保留 `#嘉立创EDA AI生态热身赛`；模板见 [`docs/SUBMISSION.md`](../docs/SUBMISSION.md) 第 4 节
- 版本说明：本文件对应已录制视频；录制时测试数为 119，v0.4.0 当前为 193。视频中的真实工程片段为录制时输出（95 项、43 通过、1 临界、51 待确认）；当前版本因新增多电源域守卫及 50% 下界为 42 通过 / 52 待确认（Q1 16.7% 按正常通过，U2 76.9% 仍待确认）。视频未包含新增的离线网表模式与厂商适配器演示；如需在视频中展示，按本文件重新录制。

## 时间轴

| 时间 | 段落 | 画面内容 | 中文字幕（旁白文字稿） |
| --- | --- | --- | --- |
| 0:00–0:11 | 标题卡 | 产品名与一句话定位 | 裕量哨兵 MarginSentinel / 原理图电气安全裕量审查 Agent |
| 0:11–0:23 | 开场 | 终端逐行说明录制环境 | 本视频在独立 Xvfb :21 中真实录制；命令实际执行，终端输出未经剪辑 |
| 0:23–0:36 | 环境自检 | `margin-sentinel doctor --display :21` 返回 `connected: true`、`versionMatch: true` | 第一步：确认 JLCEDA Pro CLI 连接；doctor 返回 connected=true，版本匹配 |
| 0:36–1:26 | 三个案例 | 实际运行 `scripts/run_cases.sh`，再展示关键项 | 三个可复现案例；normal 全部通过，marginal 80% 临界；violation：R1 功率 2304%，C1 耐压 96%；所有数字直接取自 JSON |
| 1:26–1:55 | 真实工程 | 真实执行 `scan --redact`，展示 95 项、43 通过、1 临界、51 待确认 | 真实公开工程 EDA-Pager；64 个元件、50 个网络，不展示上游源文件；IP5306 5 V / 6 V = 83.3% 判临界；另有 51 项待确认，未被静默判为通过 |
| 1:55–2:41 | 宿主模式 | 从 IP5306 手册 PDF 提取文本，展示宿主返回的 6 V 与证据，再执行 CLI 应用 | 宿主模式：模型在 Agent 侧，CLI 不调外部 API；宿主返回 6 V 和原文证据；CLI 校验并应用；power/current 无依据则保持 null |
| 2:41–3:09 | 输出与仓库 | 列出三份案例报告与真实报告，显示 `git remote` 和仓库地址 | 输出 JSON + Markdown 报告；公开仓库可复现；119 项测试通过，真实工程结论可复核 |
| 3:11–3:23 | 结尾卡 | 结论语与 GitHub 地址 | 用真实数据，做可复核的裕量审查；GitHub: github.com/xiexu-fengshuang/margin-sentinel |

## 实际执行的命令

完整驱动见 `demo/run_demo.sh`，关键命令如下（视频中为可读的多行显示，Shell 实际按单行执行）：

```bash
margin-sentinel doctor --display :21

bash scripts/run_cases.sh 2>&1 \
  | grep --line-buffered -E '"(verdict|total|violation|critical|unknown|pass)"'
python3 demo/summarize_cases.py

python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports \
  --report-name eda-pager-host \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --llm-requests-out docs/host-run/ip5306-requests.json \
  --redact \
  --display :21
python3 demo/show_real.py

pdftotext -layout docs/host-run/IP5306_datasheet.pdf - \
  | sed -n '/6 极限参数/,+9p'
cat docs/host-run/ip5306-responses.json

mkdir -p /tmp/margin-demo-host && python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out /tmp/margin-demo-host \
  --report-name host \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --display :21
python3 demo/show_host.py /tmp/margin-demo-host/host.json

ls -lh reports/normal.md reports/marginal.md reports/violation.md \
  real-cases/eda-pager/reports/eda-pager-host.md
git remote get-url origin
```

## 录制与复现

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev]'
bash demo/record.sh
```

脚本先启动/复用 Xvfb `:21`，录制 `demo/out/terminal.mp4`，再生成标题卡、结尾卡、字幕并压制为最终 MP4。
依赖、环境变量和产物检查见 `demo/README.md`。

## 真实性说明

- 终端画面来自 `ffmpeg -f x11grab` 对 `:21` 的实时抓屏，`demo/out/terminal.mp4` 是未加标题卡/字幕的原片。
- 命令输出直接来自当次运行；案例报告在 `reports/`，真实工程报告在 `real-cases/eda-pager/reports/`，可逐项核对。
- 视频不展示、不附带 EDA-Pager 的上游原理图/PCB/工程文件；真实报告使用 `--redact`。
- 标题卡和结尾卡是唯一生成的画面；没有虚拟配音、没有后期篡改命令或输出。
- 演示只说明流程与可复核性，不构成对任何设计的工程签核。
