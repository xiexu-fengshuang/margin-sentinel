# 演示视频（demo）

本目录保存 3–5 分钟的终端演示视频、封面、字幕和可复现的录制脚本。

- 视频：`margin-sentinel-demo.mp4`（1280x720，25 fps，H.264，无配音）
- 字幕：`subtitles.srt`（中文字幕，由实际章节时间戳生成）
- 封面：`cover.png`（取自视频第 2 秒）
- 分镜与旁白文字稿：`SCRIPT.md`

## 发布文案

赛事要求视频的发布话题或简介完整保留统一参赛话题。建议标题：

```text
裕量哨兵：嘉立创EDA .eprj3 电气安全裕量审查 Agent #嘉立创EDA AI生态热身赛
```

简介模板与注意事项见 [`docs/SUBMISSION.md`](../docs/SUBMISSION.md) 第 4 节。上传后请确认话题未被平台截断或改写。

## 录制方式

终端画面来自独立的 Xvfb `:21`，由 `xterm` 运行 `run_demo.sh`，`ffmpeg` 直接抓取该 display。
视频里的每条命令都真实执行，输出未剪辑、未后期改写；标题卡和结尾卡由 `ffmpeg` 生成后拼接。

不使用桌面 `:1`，避免干扰共享桌面上的其他操作。

## 依赖

| 依赖 | 用途 |
| --- | --- |
| `ffmpeg` / `ffprobe` | 抓屏、拼接、压制、读取时长 |
| `Xvfb` | 独立虚拟显示 `:21` |
| `xterm` | 终端窗口 |
| Noto Sans CJK | 标题卡与中文字幕字体 |
| `pdftotext`（poppler-utils） | 从 IP5306 手册 PDF 提取文本 |
| Python 3.10+、已安装的 `margin-sentinel` | 运行审查命令 |
| JLCEDA Pro CLI（`lceda-pro`） | doctor、headless 打开工程 |

真实工程演示还需要：

- `real-cases/eda-pager/EDA-Pager.eprj3`：按 `real-cases/README.md` / `scripts/fetch_real_case.sh` 自行下载并转换，仓库不收录上游源文件。
- `docs/host-run/IP5306_datasheet.pdf`：公开器件手册，仓库不收录，可按 `docs/HOST_RUN.md` 获取。
- `docs/host-run/ip5306-responses.json`：已提交的宿主抽取结果，无需 PDF 也能跑 host 模式。

## 复现

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev]'
bash demo/record.sh
```

脚本会：

1. 启动或复用 Xvfb `:21`（1280x720x24）；
2. 在 `xterm` 中运行 `demo/run_demo.sh`，同时用 `ffmpeg` 抓屏；
3. 生成 11 秒标题卡和 12 秒结尾卡，拼接终端录像；
4. 调用 `demo/make_subtitles.py`，按章节时间戳生成 `subtitles.srt`；
5. 压制字幕，输出 `demo/margin-sentinel-demo.mp4` 和 `demo/cover.png`。

可用环境变量覆盖：

| 变量 | 默认值 |
| --- | --- |
| `DEMO_DISPLAY` | `:21` |
| `DEMO_OUT` | `demo/out`（中间文件，已 gitignore） |
| `DEMO_FINAL` | `demo/margin-sentinel-demo.mp4` |
| `DEMO_COVER` | `demo/cover.png` |
| `DEMO_DRIVER` | `demo/run_demo.sh` |

## 检查产物

```bash
ffprobe -v error -show_entries format=duration,size -of default=noprint_wrappers=1 \
  demo/margin-sentinel-demo.mp4
ffmpeg -hide_banner -loglevel error -ss 00:00:45 -i demo/margin-sentinel-demo.mp4 \
  -frames:v 1 -update 1 /tmp/demo-frame.png
```

`demo/out/terminal.mp4` 是未经标题卡/字幕的原始终端录像，可用于核对“无剪辑”。

## 边界

- 视频只演示工具输出，不展示或分发 EDA-Pager 的上游原理图、PCB 和工程文件。
- 视频和字幕中的数字来自当次真实报告；若代码或案例数据变化，应重新录制，而不是手改字幕。
- 演示用于说明流程和可复核性，不构成对任何设计的签核结论。
