#!/usr/bin/env bash
# Real terminal driver used by demo/record.sh. Every command is executed live.
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
TS=/tmp/margin-demo-sections.log
GO=/tmp/margin-demo-go
: >"$TS"

mark() { printf '%s %s\n' "$(date +%s.%N)" "$1" >>"$TS"; }

banner() {
  clear
  printf '\033[1;36m%s\033[0m\n' "$1"
  printf '\033[0;90m%s\033[0m\n\n' "$2"
}

run() {
  printf '\033[1;32m$ \033[0m%s\n' "$1"
  sleep 0.8
  eval "$1"
  printf '\033[0;90m[exit %d]\033[0m\n' "$?"
  return 0
}

run_cmd() {
  printf '\033[1;32m$ \033[0m%s\n' "$1"
  sleep 0.8
  eval "$2"
  printf '\033[0;90m[exit %d]\033[0m\n' "$?"
  return 0
}

while [ ! -f "$GO" ]; do sleep 0.1; done

mark intro
clear
printf '\033[1;36m裕量哨兵 MarginSentinel\033[0m\n'
printf '原理图电气安全裕量审查 Agent\n\n'
printf '真实终端录制：所有命令均在本机实际执行，输出未经剪辑。\n'
printf 'EDA：JLCEDA Pro 4.1.126 · 独立 Xvfb :21\n'
sleep 12

mark doctor
banner "[1/5] 环境自检" "确认 JLCEDA Pro CLI 可以在 headless Xvfb 下连接"
run "margin-sentinel doctor --display :21"
sleep 11

mark cases
banner "[2/5] 三个可复现案例" "normal / marginal / violation"
run "bash scripts/run_cases.sh 2>&1 | grep --line-buffered -E '\"(verdict|total|violation|critical|unknown|pass)\"'"
sleep 2
run "python3 demo/summarize_cases.py"
sleep 16

mark real
banner "[3/5] 真实公开工程" "EDA-Pager；只展示审查结论，不展示或分发上游源文件"
run_cmd 'python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out real-cases/eda-pager/reports \
  --report-name eda-pager-host \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --llm-requests-out docs/host-run/ip5306-requests.json \
  --redact \
  --display :21 \
  > /tmp/margin-demo-real.log 2>&1 \
  && python3 demo/show_real.py' 'python3 -m margin_sentinel.cli scan --project real-cases/eda-pager/EDA-Pager.eprj3 --config configs/eda-pager.json --out real-cases/eda-pager/reports --report-name eda-pager-host --llm host --llm-responses docs/host-run/ip5306-responses.json --llm-requests-out docs/host-run/ip5306-requests.json --redact --display :21 > /tmp/margin-demo-real.log 2>&1 && python3 demo/show_real.py'
sleep 17

mark host
banner "[4/5] 宿主模式" "器件手册 PDF → 宿主抽取 JSON → CLI 校验并纳入报告"
run "pdftotext -layout docs/host-run/IP5306_datasheet.pdf - | sed -n '/6 极限参数/,+9p'"
sleep 9
run "cat docs/host-run/ip5306-responses.json"
sleep 9
run_cmd 'mkdir -p /tmp/margin-demo-host \
  && python3 -m margin_sentinel.cli scan \
  --project real-cases/eda-pager/EDA-Pager.eprj3 \
  --config configs/eda-pager.json \
  --out /tmp/margin-demo-host \
  --report-name host \
  --llm host \
  --llm-responses docs/host-run/ip5306-responses.json \
  --display :21 \
  > /tmp/margin-demo-host.log 2>&1 \
  && python3 demo/show_host.py /tmp/margin-demo-host/host.json' 'mkdir -p /tmp/margin-demo-host && python3 -m margin_sentinel.cli scan --project real-cases/eda-pager/EDA-Pager.eprj3 --config configs/eda-pager.json --out /tmp/margin-demo-host --report-name host --llm host --llm-responses docs/host-run/ip5306-responses.json --display :21 > /tmp/margin-demo-host.log 2>&1 && python3 demo/show_host.py /tmp/margin-demo-host/host.json'
sleep 15

mark end
banner "[5/5] 输出与仓库" "JSON + Markdown 报告；公开仓库可复现"
run_cmd 'ls -lh reports/normal.md reports/marginal.md reports/violation.md \
  real-cases/eda-pager/reports/eda-pager-host.md' 'ls -lh reports/normal.md reports/marginal.md reports/violation.md real-cases/eda-pager/reports/eda-pager-host.md'
sleep 7
run "git remote get-url origin"
sleep 6
printf '\n\033[1;32mGitHub: https://github.com/xiexu-fengshuang/margin-sentinel\033[0m\n'
sleep 13

mark done
