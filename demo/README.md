# 演示视频（demo）

[v0.7.0 离线交互报告](bus.study.html)请下载后本地打开。[复现命令与结果](../docs/STUDY.md)包含基准、升压、换料假设和撤除手册证据四种操作。

下方视频记录 v0.6.0，2026-12-13 已用 FFmpeg 整片解码通过。

本目录保存 3 分钟左右的终端演示视频、封面和可复现的渲染脚本。

- 视频：`margin-sentinel-demo.mp4`（1280x720，25 fps，H.264，无音轨，184.4 s / 4609 帧，3,997,635 字节）
- 封面：`cover.png`（与视频 0–10 s 的标题卡一致；可用 `ffmpeg -ss 00:00:03` 截取，或用 `render_demo.render_card` 以同样的三行文字重绘）
- 分镜与旁白文字稿：`SCRIPT.md`

当前视频由 `render_demo.py` 生成：命令在渲染机上真实执行、捕获输出后逐帧回放渲染，字幕烧入画面。它不依赖 `lceda-pro`、Xvfb 或 `xterm`，Windows/Linux 都能复现。

## 发布文案

赛事要求视频的发布话题或简介完整保留统一参赛话题。建议标题：

```text
裕量哨兵：嘉立创EDA .eprj3 电气安全裕量审查 Agent #嘉立创EDA AI生态热身赛
```

简介模板与注意事项见 [`docs/SUBMISSION.md`](../docs/SUBMISSION.md) 第 4 节。上传后请确认话题未被平台截断或改写。

## 录制方式

两条路径并存，产物都是 `demo/margin-sentinel-demo.mp4`：

| 路径 | 脚本 | 依赖 | 说明 |
| --- | --- | --- | --- |
| **当前** | `render_demo.py` | Python、`imageio-ffmpeg`、`Pillow` | 执行命令并捕获输出，逐帧回放渲染，字幕烧入 |
| 历史 | `record.sh` | `ffmpeg`、`Xvfb`、`xterm`、Linux + `lceda-pro` | Xvfb `:21` 抓屏，字幕由 `make_subtitles.py` 生成后压制 |

`subtitles.srt` 与 `make_subtitles.py` 只对应历史抓屏路径，当前视频的字幕已在画面里。

## 依赖

| 依赖 | 用途 | 哪条路径需要 |
| --- | --- | --- |
| Python 3.10+、已安装的 `margin-sentinel` | 运行审查命令 | 两者 |
| `imageio-ffmpeg`、`Pillow` | 画帧与编码 | `render_demo.py` |
| `ffmpeg` / `ffprobe` | 抓屏、拼接、压制、读取时长 | `record.sh` |
| `Xvfb`、`xterm`、Noto Sans CJK | 虚拟显示与终端窗口 | `record.sh` |
| `pdftotext`（poppler-utils） | 从 IP5306 手册 PDF 提取文本 | 旧 host 演示 |
| JLCEDA Pro CLI（`lceda-pro`） | doctor、headless 打开工程 | 旧演示 |

历史路径下的真实工程演示还需要：

- `real-cases/eda-pager/EDA-Pager.eprj3`：按 `real-cases/README.md` / `scripts/fetch_real_case.sh` 自行下载并转换，仓库不收录上游源文件。
- `docs/host-run/IP5306_datasheet.pdf`：公开器件手册，仓库不收录，可按 `docs/HOST_RUN.md` 获取。
- `docs/host-run/ip5306-responses.json`：已提交的宿主抽取结果，无需 PDF 也能跑 host 模式。

## 复现（当前路径）

```bash
git clone https://github.com/xiexu-fengshuang/margin-sentinel.git
cd margin-sentinel
python3 -m pip install -e '.[dev,demo]'
python3 demo/render_demo.py --check     # 只执行命令并测量时长，不渲染
python3 demo/render_demo.py             # 渲染完整视频
```

`render_demo.py` 会：

1. 执行脚本里每条命令并捕获输出（`demo/out/baseline`、`demo/out/current` 是中间产物）；
2. 逐帧渲染终端画面、标题卡和结尾卡，字幕直接画进画面；
3. 先写入 `margin-sentinel-demo.mp4.part`，`ffmpeg` 返回 0 后改名为最终文件。

可用参数：

| 参数 | 说明 |
| --- | --- |
| `--out PATH` | 输出路径，默认 `demo/margin-sentinel-demo-v0.6.0.mp4` |
| `--check` | 只执行命令并打印预计时长，不渲染 |

## 复现（历史抓屏路径）

```bash
bash demo/record.sh
```

该脚本会启动/复用 Xvfb `:21`、用 `xterm` 运行 `demo/run_demo.sh`、`ffmpeg` 抓屏，再生成标题卡与字幕并压制。可用环境变量覆盖：

| 变量 | 默认值 |
| --- | --- |
| `DEMO_DISPLAY` | `:21` |
| `DEMO_OUT` | `demo/out`（中间文件，已 gitignore） |
| `DEMO_FINAL` | `demo/margin-sentinel-demo.mp4` |
| `DEMO_COVER` | `demo/cover.png` |
| `DEMO_DRIVER` | `demo/run_demo.sh` |

## 检查产物

```bash
# 完整性：解码整片，能解码才说明 moov 完整
ffmpeg -v error -i demo/margin-sentinel-demo.mp4 -f null -

# 规格
ffmpeg -hide_banner -i demo/margin-sentinel-demo.mp4 2>&1 | grep -E 'Duration|Video:'

# 抽帧核对
ffmpeg -hide_banner -loglevel error -ss 00:01:20 -i demo/margin-sentinel-demo.mp4 \
  -frames:v 1 -update 1 /tmp/demo-frame.png
```

只检查文件大小不足以判断成品：`moov` 缺失的文件大小也可能正常，但任何播放器都打不开。

## 边界

- 视频只演示工具输出，不展示或分发 EDA-Pager 的上游原理图、PCB 和工程文件。
- 视频和字幕中的数字来自当次真实报告；若代码或案例数据变化，应重新渲染，而不是手改画面或字幕。
- 演示用于说明流程和可复核性，不构成对任何设计的签核结论。
