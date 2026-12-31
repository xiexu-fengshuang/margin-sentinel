# 裕量哨兵 v0.9.0 · 视频演示

想先看操作，可以打开 [18 秒工作台动图](workbench.gif)，再[按步骤复算](../docs/WORKBENCH.md)。动图使用内置合成电路，电压来自假设。

## 两分钟参赛版

**[下载两分钟参赛片（音效版）](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-contest.mp4)**　·　[封面](contest-cover.png)　·　[23 句中文字幕](contest.srt)　·　[逐帧核对记录](contest-evidence.json)

[![同样是 49 V，为什么会越限？](contest-cover.png)](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-contest.mp4)

下载仓库 ZIP 并解压，打开根目录 `index.html`。默认选中参赛版，可按 8 个章节跳转，或点开字幕逐句查看。桌面上点「宽屏」放大播放器，按 Esc 还原。另有 110 秒工程演示和 54 秒本机 Agent 会话，这两部保持无声。三部均为 H.264 视频，1920 × 1080，25 fps。

首页的 R1 功率曲线可直接点选或拖动。用方向键每次调整 0.1 V，观察功率读数、距 250 mW 的余量和串联电容中点约束的变化。这里使用合成网表，电压为假设。

点播放器下方的「动手复验」打开当前片段对应的报告。视频会暂停，选「继续播放」从原处接着看，选「返回视频」保留暂停。末尾的复验入口会跳到本页对应说明。第 62 秒可直接核对手册第 10 行，第 73 秒核对 H610 的临界电压，第 97 秒查看 RA6E2 的 39% 档和相邻档。

参赛版有操作音效，没有旁白或配乐。第一次越限时有短促的提示音，打开图纸时能听见纸页展开，核对原文时有铅笔划线声。音效素材由 Sound 生成，按画面剪辑混音。若只想看画面，可在播放器静音。另保留[上版无声存档](https://github.com/xiexu-fengshuang/margin-sentinel/raw/b75dd5f71be31de8dddce1b2058599b6d581cd63/demo/margin-sentinel-contest.mp4)。

| 时间 | 画面和操作 | 可以复核的证据 |
| --- | --- | --- |
| 00:00 | 同样的 49 V，R1 标称阻值和下偏 5% 有什么差别 | [公差组合](corners.study.html)，功率占用 96.0% → 101.1% |
| 00:17 | 将 BUS 改为 48 V，再点“只试压差”和“违规线” | [试算页面](thresholds.html)，97.0% → 100.0% |
| 00:26 | 从图签转到 C1，再在报告里点上限工况与图中 R1 | [图纸与检查项](marginal.study.html)，[原始导出记录](walkthrough-evidence.json) |
| 00:52 | 缺三路电压，九项待确认。00:57 拒绝 Qwen 的 5.5 V，01:02 查原文第 10 行确认 6 V | [实测会话](agent.html)，[核对推荐上限与绝对极限](../docs/AGENT_SESSION.md) |
| 01:07 | 四板接地电容试算，H610 的 5 V 距临界线仅 40 mV | [逐组对比](../docs/BANKS.md)，按假设上浮 5% 后，这组十颗中五颗进入临界 |
| 01:23 | 固定 100 kΩ 下拉，四条支路中两条低于演示目标 | [四板审查记录](lab-notes.html)，外接引脚按高阻处理 |
| 01:37 | RA6E2 两臂同缩至 39%，核对相邻 47% 档和功耗 | [八次实际仿真](../docs/closed-loop.json)，标称输入功率增至 2.33 倍 |
| 01:47 | 穷举 48 个方案，核对模型选择 | [复验方法](../docs/CLOSED_LOOP.md)，独立计算 240 个工作点 |
| 01:53 | 已实现公差复算、图纸定位和手册核验。只审查设定的直流工况，示例电压未实测，投板前仍需人工复核 | 解压源码打开 `index.html`，或用 `python scripts/quickcheck.py` 离线复验。[四个独立案例](../docs/JUDGE_CASES.md) |

片头、片尾的 1206 电阻是按示例数值建模的三维示意。00:26 的纸张与铅笔也由三维渲染生成，纸面印的是自建工程导出的原始 SVG。屏幕中的电压、公差与候选值是试算条件。实际选型仍需工程师复核。

操作画面取自本机浏览器中的项目页面。第 32 秒附近，纸面 C1 的位置与报告的工况单元格对齐。第 46.64 秒从局部展开整页，使用报告自身的 SVG 缩放逻辑，按每秒 25 帧取样，时长 560 毫秒。系统开启减少动态效果时，交互报告直接切到目标视图。制片时裁取控件和报告，另加鼠标、刻度、对照图与字幕，停留时间按阅读需要调整。手册内容取自保存的文本摘录，模型回答来自本机会话。两部早期演示单独保留，参赛片没有拼接它们的画面。

## 110 秒工程演示

[观看或下载 MP4](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-v0.9.mp4) · [中文字幕](walkthrough.srt) · [封面](walkthrough-cover.png) · [六组运行记录](walkthrough-evidence.json) · [中点电压实验](bridge.html) · [四板数据](../docs/board-benchmark.json) · [引脚实验与实机对照](../docs/PIN_LIMITS.md)

[![同样是 49 V，为什么会越限？](walkthrough-cover.png)](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-v0.9.mp4)

**1 分 50 秒，1920 × 1080，25 fps，H.264。** 19 段中文字幕直接嵌入画面，没有音轨。制片脚本已用 FFmpeg 完整解码并核对 2,750 帧。下载仓库解压后打开根目录 `index.html`，可按章节跳转和查看交互报告。

## 54 秒看一次模型判断和复核

[下载无声短片](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-agent.mp4) · [11 句字幕](agent.srt) · [短片封面](agent-cover.png) · [可交互的会话记录](agent.html) · [复验步骤](../docs/AGENT_SESSION.md)

在根目录 `index.html` 选择“Agent 实测”。片下方有同步文字，展开“字幕”可点任一句跳转。110 秒工程演示中的 5.5 V 是故意错标的反向测试。**两分钟参赛版与 54 秒短片中的 5.5 V 来自本机 Qwen2.5 1.5B 的真实回答。** 两次记录相互独立。这里按[实测数据](../docs/agent-session.json)回放，三次模型推理与九次 MCP 调用由 Python 宿主组织。电压来自合成样例，未做实物测量。

| 时间 | 可以核对的结果 |
| --- | --- |
| 00:00 | 六个器件、三条缺失电压，九项暂时无法判定 |
| 00:09 | 拒绝把推荐上限 5.5 V 当作极限值。改选原文行后核对到 6 V |
| 00:19 | 两条网络各能补齐四项。模型选 VLOGIC，宿主按本例的同分规则选 BUS |
| 00:25 / 00:30 | 分别从同一快照只补 5 V 或 52 V，前者四项通过，后者发现两项违规 |
| 00:35 / 00:40 | R1 实际计算功率 270.4 mW。切换到 500 mW 候选后，占用从 108.2% 变为 54.1% |
| 00:49 | `python scripts/agent_case.py` 用已保存的回答重新调用 MCP 工具，包括两次补充对照 |

**延伸实验。** 点开[充电输入对照](operating.study.html)中的“压降过大”，对比 74.2% 耐压通过和低于工作下限 200 mV 的判定。[配置依据](../docs/OPERATING.md)说明适用范围。在 [手册复核台](model-lab.html)里查看四套本地权重处理相同手册行的结果。这里用保存的实际输出，可以看到误选和截断。视频中的 5.5 V 故意错标样例仍是独立的反向测试。[实验方法](../docs/local-runs/README.md)

## 110 秒工程主片的操作和证据

片中四板耗时来自 [12 月 15 日录制时的汇总](https://github.com/xiexu-fengshuang/margin-sentinel/blob/9cb42181cce35def2535ffc4d81f5d34d45107ee/docs/board-benchmark.json)。[当前汇总](../docs/board-benchmark.json)随新的实机复验更新。运行时间受负载影响，不能用来比较不同版本的性能。

| 时间 | 画面与操作 | 如何复核 |
| --- | --- | --- |
| 00:00 | 合成网表，在 49 V 下点选标称 10 kΩ 和下偏 5% 的 R1，再切换候选 | [公差复验](corners.study.html)显示 96.0% → 101.1% → 50.5% |
| 00:27 | 从 250 mW、9.5 kΩ 反算功率越限点 | [压差阈值](thresholds.html)约 48.734 V，仅针对该项 |
| 00:33 | 自建 `.eprj3` 的实际导出，点击 C1 上限、切换候选，再点图中 R1 | [原理图联动](marginal.study.html)显示原方案 104%、候选 65% |
| 00:59 | 故意把 5.5 V 标作极限值，随后回放宿主给出的 6 V | [章节、行号和来源摘要](../docs/DATASHEETS.md)。错误输入由脚本生成，未调用在线服务 |
| 01:13 | 从网页导出三条示例电压，CLI 实际读取下载文件并复算 | [补录前](review.study.html) 9 项未知，[复算后](rechecked.study.html) 2 项违规、1 项临界、6 项通过 |
| 01:29 | 四个公开工程的导出、定位及同网表料号资料对照 | [复验步骤](../docs/BOARD_BENCHMARK.md)。新增 663 项连续工作限值，实际电压仍未知 |
| 01:43 | 离线复验命令和适用范围 | [一键脚本](../scripts/quickcheck.py)，含预期退出码校验 |

浏览器操作由 Playwright 在本地执行。影片按分镜编排实际页面、数据摘要、说明图表与光标轨迹。自建工程导出、合成示例、反向测试和宿主回答回放在片中分别标注。没有在实物上加电测量。公开工程仅展示汇总。主片中的复算耗时来自录制时的测量，[后续四板复测](../docs/BOARD_BENCHMARK.md)的计时会随环境变化。

## 运行与制片

仅复验数值时，在仓库根目录运行 `python scripts/quickcheck.py`。无需 EDA 或 API 密钥。使用 `--live` 会探测专业版 CLI 并从自建工程副本重新导出。以下为 Windows 复刻本次视频的示例，先改成自己的安装路径和客户端允许的工程目录。制片依赖 Node.js、Chrome、Playwright Core 和 imageio-ffmpeg。

```powershell
$env:MARGIN_EDA_BINARY = 'D:\EDA\lceda-pro.exe'
$env:MARGIN_EDA_WORK_ROOT = "$HOME\Documents\LCEDA-Pro\projects"
python -m pip install -e ".[dev,demo]"
python scripts/quickcheck.py --live --work-root "$env:MARGIN_EDA_WORK_ROOT"
npm install --prefix demo/out/video-tools --ignore-scripts --no-audit --no-fund playwright-core@1.57.0
$env:NODE_PATH = (Resolve-Path 'demo/out/video-tools/node_modules').Path
$env:CHROME_PATH = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
node demo/record_walkthrough.cjs --preview
node demo/record_walkthrough.cjs
```

[制片脚本](record_walkthrough.cjs)读取 `demo/out/check/evidence.json` 与发布的四板汇总，在 `demo/out/film09/` 写入分镜图、`walkthrough.mp4` 与 `walkthrough.srt`。不带 `--live` 复拍时会标明使用已保存的导出。字体、编码器和客户端版本变化可能影响画面或字节摘要。上面命令不会替换已发布的视频。

如只复拍短片，可跳过 `--live` 和主片制片命令。准备好同一套 Node、Chrome 和 FFmpeg 环境后执行以下命令。

```powershell
node demo/record_agent.cjs --preview
node demo/record_agent.cjs
```

[短片脚本](record_agent.cjs)先校验实测记录与离线页面，再用浏览器操作页面并编排重点标注。输出位于 `demo/out/agent-film/`。发布版为 1080p、25 fps，已完整解码 1,350 帧，无音轨。三部片的封装、帧数和字幕连续性由 `tests/test_demo_video.py` 检查，入口字幕和章节由 `scripts/test_study_ui.cjs` 与 SRT 对照。

## 如何复拍两分钟参赛版

只看成片无需制片环境。重录时使用前述 Chrome、Node.js、Playwright Core 和 FFmpeg 环境。另用单独的 Python 3.11 环境运行 Blender 4.5 的 bpy 模块。无需打开 EDA 或加载模型。三维渲染耗时取决于显卡和采样数。

在仓库根目录按顺序执行。第一步复验示例，用浏览器核对报告并把实际 SVG 输出为图纸纹理。接着独立渲染电阻、图纸和片尾。最后在本地排版，合成 1080p 影片。

```powershell
node demo/record_contest.cjs --capture
py -3.11 -m venv demo/out/blender
$blenderPython = (Resolve-Path demo/out/blender/Scripts/python.exe).Path
& $blenderPython -m pip install bpy==4.5.12 "numpy<2"
& $blenderPython demo/film/resistor.py --shot cover --samples 72
& $blenderPython demo/film/resistor.py --shot open --samples 36
& $blenderPython demo/film/sheet.py --shot sheet --samples 24
& $blenderPython demo/film/resistor.py --shot end --samples 36
node demo/record_contest.cjs --reuse --preview
node demo/record_contest.cjs --reuse
python demo/film/add_sound.py
```

本片使用 Windows 字体目录中的 NotoSansSC-VF.ttf、NotoSerifSC-VF.ttf、bahnschrift.ttf 和 arialbd.ttf。字体文件不随仓库分发。其他安装路径可用 `FILM_FONTS` 指定排版字体目录，`MARKING_FONT` 和 `LEGEND_FONT` 分别指定器件标记与板上丝印的字体文件。机器和字体差异可能改变像素。

[录制脚本](record_contest.cjs)将画面、封面、SRT、核对记录输出到 `demo/out/contest-film/`。使用 `--reuse` 沿用刚才录制的浏览器素材，`--preview` 只取样构图。输入或代码有改动时应重做对应步骤。中断后可在未改变布景与参数时给三维脚本加 `--resume`。

[音轨合成脚本](film/add_sound.py)默认从仓库成片复制已混好的 AAC 音轨，不会重压画面和声音。若要换音效，可用 `--wav 你的混音.wav` 提供整段 120 秒的混音。脚本核对视频流摘要和解码后的音频长度，将成片和核对记录写入 `demo/out/contest-film/sound/`。无声母版和原核对记录留在上一级目录。分镜、字幕或操作时点调整后，应重新对齐音效。

保留合成时的无损 PNG，可运行 `node demo/record_contest.cjs --verify-render`。FFmpeg 完整解码，在相同色彩空间下把上方 902 行、下方 178 行分别与无损合成帧对照。核对记录按镜头和 23 句字幕列出相似度。这个检查用于发现编码失真和帧错位，不验证电气结论。网页字幕与 SRT 的对应关系由 `scripts/test_study_ui.cjs` 检查。替换发布文件后，运行 `node demo/film/check_player.cjs` 可在支持 H.264 和 AAC 的 Chrome 中实测十种窗口宽度、音频解码、静音状态保持、三部视频的首播、宽屏切换与逐句跳转。它还会打开 25 个不同的复验入口，在图纸里切换 C1 和 R1，并核对窄屏的选中列和返回视频时的进度。也可把解压后的离线包根目录作为参数。

## 参赛版发布文案

**标题**

同样是 49 V，为什么会越限？裕量哨兵审查嘉立创 EDA 原理图 #嘉立创EDA AI生态热身赛

**简介**

[复制完整简介（纯文本）](contest-description.txt)。第一行是 `#嘉立创EDA AI生态热身赛`。请粘贴到视频简介栏，发布后在未登录窗口展开简介，检查完整话题并试播开头、00:57 与 01:53。

## 110 秒工程演示发布文案

**标题**

同样是 49 V，为什么会越限？裕量哨兵审查嘉立创 EDA 原理图 #嘉立创EDA AI生态热身赛

**简介**

投板前，电阻阻值下偏 5%，原来的功率裕量还够吗？用嘉立创 EDA 专业版导出的原理图和合成网表，演示如何找出临界工况、核实手册数值、反查器件并复算候选方案。
片中故意构造一条错误回答，另回放已保存的宿主 Agent 抽取记录。四个公开工程共 71 页，图纸定位与电气结论分开验证。缺少电压或限值时保留待确认，实际选型仍需工程师复核。
源码及复现步骤 https://github.com/xiexu-fengshuang/margin-sentinel
#嘉立创EDA AI生态热身赛

## 短片发布文案

两条电源都能补齐四项检查，先查哪条？本机 Qwen 与裕量哨兵实测 #嘉立创EDA AI生态热身赛

一次把推荐值当作极限值，一次没有遵守同分规则。保留模型的原回答，回到手册查证，再用同一份合成网表分别补入两条电压假设，看两次结果有什么差别。三次本地推理，九次 MCP 工具调用，附离线复验命令。

源码与实测数据 https://github.com/xiexu-fengshuang/margin-sentinel

## 历史影片

[v0.7.0 无声视频](margin-sentinel-demo.mp4)保留了早期三个案例的导出过程。另见[分镜](SCRIPT.md)、[字幕](subtitles.srt)、[证据](evidence.json)和[原封面](cover.png)。以下为旧版制片流程，复刻旧版应使用对应源码。

<details><summary>旧版采集与制片</summary>

```powershell
python -m pip install -e ".[dev,demo]"
python -m pytest -ra
python demo/capture_review.py
python demo/review_film.py --preview
python demo/review_film.py
```

- `capture_review.py` 逐一打开三个工程副本，校验网表、BOM、基准结论、异常分支、手册回放与 MCP 结果。它另用 [export_page.js](export_page.js) 读取 P1 的原生 PNG。生成的材料位于 `demo/out/review/`，公开的 [evidence.json](evidence.json) 记录本次采集。重新导出时文件元数据可能变化，以结论和位号核验为准。
- `review_film.py` 使用 Windows 微软雅黑、Consolas 和 imageio-ffmpeg。按 [subtitles.srt](subtitles.srt) 的时间轴分配帧，输出无音轨视频，生成 `demo/out/review.mp4`、`cover.png`、`subtitles.srt` 并整片解码。复跑不会覆盖已发布视频。旧的 `render_demo.py` 和 Linux 录屏脚本只用于历史版本。

</details>
