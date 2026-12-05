# 离线复核示例（无需 lceda-pro）

`demo.enet` 与 `demo_bom.csv` 是按 lceda-pro 导出的 JLCEDA JSON 网表 / BOM 结构手工构造的**合成示例**，器件型号、料号和制造商均为 `TEST-*` / `Synthetic Example`，不是真实器件数据。它用于在没有嘉立创 EDA 桌面版的环境中验证：

- 网表属性 → 器件类型识别（电阻 / 电容 / 二极管）；
- 默认 80% 降额阈值与违规、临界、通过、待确认四类结论；
- 功率 `P = U²/R` 与耐压 `U / 额定` 计算；
- 未映射自动网络（`$1N5`）进入「待人工确认」，不会静默通过；
- JSON + Markdown 报告与 `--fail-on` 退出码。

## 运行

```bash
margin-sentinel scan \
  --netlist examples/offline/demo.enet \
  --bom examples/offline/demo_bom.csv \
  --out reports \
  --report-name offline-demo
```

预期结果（与 `case.json` 一致）：

```text
verdict=fail total=8 violation=2 critical=1 unknown=2 pass=3
D1 耐压 48/40 = 120.0% violation
R1 功率 2.304 W/0.1 W = 2304.0% violation
C1 耐压 40/50 = 80.0% critical
R3 耐压/功率 unknown（$1N5 未映射）
```

## 用真实工程导出网表后离线复核

在有 lceda-pro 的机器上执行一次实时扫描，并保留导出目录：

```bash
margin-sentinel scan \
  --project /path/to/MyBoard.eprj3 \
  --out reports --report-name myboard \
  --keep-work --work-root /tmp/margin-export
```

`/tmp/margin-export/<工程名>-<随机后缀>/exports/` 下会得到 `*_netlist.enet` 和 `*_bom.csv`。把这两个文件复制到任意机器后，用上面的 `--netlist/--bom` 命令即可离线复跑；报告中的 `EDA 版本` 会标记为 `offline (no lceda-pro)`，其余规则、诊断和待确认项与实时扫描一致。

注意：离线模式只读取已导出的网表/BOM，不会重新打开工程；如果工程变更，必须重新导出。
