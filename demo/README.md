# 裕量哨兵 · v0.7.0 演示

[播放或下载 MP4](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/margin-sentinel-demo.mp4) · [字幕](subtitles.srt) · [分镜](SCRIPT.md) · [运行证据](evidence.json) · [影片中的工况报告](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/marginal.study.html)

[![50 V 电容在 52 V 下会怎样？](cover.png)](margin-sentinel-demo.mp4)

**2 分 21 秒** · 1920 × 1080 · 25 fps · H.264 + AAC · 普通话合成旁白与内嵌中文字幕

本片面向投板前核对器件裕量的硬件工程师。画面由实际运行结果、EDA 导出的原理图局部和计算图表编排而成，命令行显示关键输入与输出摘录。原理图来自仓库自建的测试工程。手册环节用合成网表回放已保存的宿主响应。片中没有发起新的在线模型调用，也没有对实物通电测量。

## 先复验片中的 C1

下载 [marginal.study.html](https://github.com/xiexu-fengshuang/margin-sentinel/raw/refs/heads/main/demo/marginal.study.html) 到本地打开，选择 **C1 → 上限 → 候选复验**。原方案的 52 V / 50 V 为 104%，假设改为 80 V 耐压后为 65%。复验只改动额定值假设，原工程保持不变。[bus.study.html](bus.study.html) 是另一个包含手册抽取的合成示例。

在仓库根目录使用 Windows PowerShell，第一行填写实际支持 CLI 的嘉立创 EDA 专业版路径。实测版本 4.1.128.eafc08c8。

```powershell
$env:MARGIN_EDA_BINARY = 'D:\EDA\lceda-pro.exe'
python -m margin_sentinel.cli doctor --probe
python -m margin_sentinel.cli scan --project cases/marginal/MarginMarginal1205033104.eprj3 --study demo/conditions.json --out demo/out --report-name marginal --fail-on violation
```

第二条命令只在临时会话连通、版本匹配且成功关闭后返回成功。第三条命令写出报告并按预期返回 **1**，因为被拦截的是原方案。输入或执行错误返回 **2**。在 Linux 上使用相同参数，先准备 X11 环境。

## 重新采集并制片

```powershell
python -m pip install -e ".[dev,demo]"
python -m pytest -ra
python demo/capture_review.py
.\demo\speech.ps1
python demo/review_film.py --preview
python demo/review_film.py
```

- `capture_review.py` 逐一打开三个工程副本，校验网表、BOM、基准结论、异常分支、手册回放与 MCP 结果。它另用 [export_page.js](export_page.js) 读取 P1 的原生 PNG。生成的材料位于 `demo/out/review/`，公开的 [evidence.json](evidence.json) 记录本次采集。重新导出时文件元数据可能变化，以结论和位号核验为准。
- `speech.ps1` 使用 Windows PowerShell 5.1 和本机 Microsoft Huihui Desktop 中文语音。需要本机允许执行该脚本。每段音频对应 [narration.json](narration.json) 中的一条字幕和一条读音稿。
- `review_film.py` 使用 Windows 微软雅黑、Consolas 和 imageio-ffmpeg。按实际音频长度分配帧，生成 `demo/out/review.mp4`、`cover.png`、`subtitles.srt` 并整片解码。复跑不会覆盖已发布视频。旧的 `render_demo.py` 和 Linux 录屏脚本只用于历史版本。

## 发布文案

**标题**

50 V 电容接上 52 V 会怎样？裕量哨兵自动审查嘉立创 EDA 原理图 #嘉立创EDA AI生态热身赛

**简介**

投板前，怎样发现原理图里的器件越限？本片用嘉立创 EDA 专业版打开三个测试工程，导出网表与 BOM，逐项核对耐压、功耗，再切换工况验证候选额定值。另用已保存的 AI 手册抽取记录演示证据缺失时的处理。所有示例与报告可在仓库复验。实际选型仍需工程师核实。

https://github.com/xiexu-fengshuang/margin-sentinel

#嘉立创EDA AI生态热身赛
