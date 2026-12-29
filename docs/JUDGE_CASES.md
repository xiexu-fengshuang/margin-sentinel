# 裕量哨兵 · 评委离线复验

安装 Python 3.10 或更高版本，下载并解压[完整项目](https://github.com/xiexu-fengshuang/margin-sentinel/archive/refs/heads/main.zip)。在包含 `index.html`、`margin_sentinel/` 和 `scripts/` 的根目录打开终端。直接运行源码，无需安装第三方包、嘉立创 EDA 或配置模型密钥。

以下命令适用于 Windows PowerShell、macOS 和 Linux。先运行 `python --version`。若系统使用 `py -3` 或 `python3`，请用它替换下文的 `python`。四个案例可单独运行，电压为假设，图纸和宿主回复来自仓库保存的记录。已取得离线复验包时，直接在解压后的根目录执行同一组命令即可。

## 一次核对全部预期

```shell
python scripts/quickcheck.py
```

预期依次出现 `1/6` 至 `6/6` 和多行 `+` 补充检查，末行包含 `OK   All expectations verified.`，退出码 **0**。复验数据见 `demo/out/check/evidence.json`。脚本会自动验证误把 5.5 V 推荐上限当作绝对最大值的回答被拒绝，并核对正确的 6 V 来自手册摘录第 10 行。

## 分别运行四个案例

单项命令直接输出 JSON。案例 2 至 4 刻意包含越限项，使用 `--fail-on violation`，所以预期为 `"ok": true` 且退出码 **1**。报告仍会写入 `demo/out/judge/`，可双击 HTML 查看。紧接命令输入 PowerShell 的 `$LASTEXITCODE` 或 macOS、Linux 终端的 `echo $?` 可查看退出码。

### 1. 从自建工程的图纸导出记录定位 C1

```shell
python -m margin_sentinel.cli locate --report demo/marginal.study.html --ref C1
```

预期退出 **0**。终端显示 `Board1 / P1`，`location.x` 为 650，`location.y` 为 610。`live` 为 `false`，表示使用已保存的图纸坐标。

### 2. 同一电压下，阻值下偏会使功率越限吗？

```shell
python -m margin_sentinel.cli scan --netlist examples/study/bus.enet --config examples/study/config.json --study examples/study/corners.json --llm host --llm-responses docs/host-run/ip5306-bound.json --report-name corners --out demo/out/judge --fail-on violation
```

预期退出 **1**。打开 `corners.study.html`，查看 R1 功率。49 V 下，标称阻值时为 **96.0%**，边界 3 下偏 5% 时为 **101.1%**。切换到 500 mW 候选方案后为 **50.5%**，原方案仍保留违规。

### 3. 补录三路电压后，九项待确认如何变化？

```shell
python -m margin_sentinel.cli recheck --report demo/review.study.html --inputs demo/rails.json --out demo/out/judge --fail-on violation
```

预期退出 **1**。`recheck.resolved` 为 9，`summary.by_severity` 显示 **2 项违规、1 项临界、6 项通过、0 项待确认**。打开 `study.html` 字段给出的 `review-*.study.html`，核对 C1 耐压和 R1 功率违规。

### 4. 器件耐压通过，栅源压差会越限吗？

```shell
python -m margin_sentinel.cli scan --netlist examples/pins/bench.enet --config examples/pins/config.json --study examples/pins/plan.json --report-name pins --out demo/out/judge --fail-on violation
```

预期退出 **1**。打开 `pins.study.html`，选择「源极下移」工况。Q1 器件耐压占用 **26.7%**，栅源压差为 13 V，VGS 占用 **108.3%**，判定违规。

## 异常输入与恢复

```shell
python -m margin_sentinel.cli locate --report demo/marginal.study.html --ref NO_SUCH_REF
```

预期退出 **2**，标准错误输出含 `"ok": false` 和 `missing or ambiguous schematic target: NO_SUCH_REF`。把位号改回 `C1`，重跑案例 1 即可恢复。若提示找不到模块，请先确认终端位于解压后的项目根目录。
