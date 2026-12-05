#!/usr/bin/env bash
# Record the real terminal demo on an isolated Xvfb display and render the MP4.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
OUT="${DEMO_OUT:-$ROOT/demo/out}"
D="${DEMO_DISPLAY:-:21}"
SOCKET="/tmp/.X11-unix/X${D#:}"
FONT="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FINAL="${DEMO_FINAL:-$ROOT/demo/margin-sentinel-demo.mp4}"
DRIVER="${DEMO_DRIVER:-$ROOT/demo/run_demo.sh}"
COVER="${DEMO_COVER:-$ROOT/demo/cover.png}"

for tool in ffmpeg ffprobe xterm Xvfb; do
  command -v "$tool" >/dev/null || { echo "missing $tool" >&2; exit 1; }
done

mkdir -p "$OUT"
if [ ! -S "$SOCKET" ]; then
  Xvfb "$D" -screen 0 1280x720x24 -ac +extension GLX +render -noreset -nolisten tcp \
    >"$OUT/xvfb.log" 2>&1 &
  sleep 2
fi
[ -S "$SOCKET" ] || { echo "Xvfb $D did not start" >&2; exit 1; }

pkill -f "xterm -geometry 150x.*${D}" 2>/dev/null || true
rm -f /tmp/margin-demo-go /tmp/margin-demo-video-start /tmp/margin-demo-sections.log
rm -f "$OUT"/terminal.mp4 "$OUT"/terminal_pad.mp4 "$OUT"/title.mp4 "$OUT"/end.mp4 "$OUT"/concat.txt

DISPLAY="$D" xterm -geometry 150x27+0+0 \
  -fa 'DejaVu Sans Mono' -fs 15 \
  -bg '#0b0f14' -fg '#d8dee9' -cr '#7ee787' \
  -xrm 'XTerm*scrollBar: false' -xrm 'XTerm*utf8: 2' \
  -e bash "$DRIVER" >"$OUT/xterm.log" 2>&1 &
XTERM_PID=$!

sleep 2
START="$(date +%s.%N)"
printf '%s\n' "$START" >/tmp/margin-demo-video-start
ffmpeg -hide_banner -loglevel warning -y \
  -f x11grab -draw_mouse 0 -framerate 25 -video_size 1280x640 -i "${D}+0,0" \
  -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 25 \
  "$OUT/terminal.mp4" >"$OUT/ffmpeg-terminal.log" 2>&1 &
FFMPEG_PID=$!

touch /tmp/margin-demo-go
wait "$XTERM_PID"
sleep 2
kill -TERM "$FFMPEG_PID" 2>/dev/null || true
wait "$FFMPEG_PID" 2>/dev/null || true
[ -s "$OUT/terminal.mp4" ] || { echo "terminal recording missing" >&2; exit 1; }

for name in intro doctor cases real host end done; do
  grep -q " ${name}$" /tmp/margin-demo-sections.log || {
    echo "missing section mark: $name" >&2
    exit 1
  }
done

ffmpeg -hide_banner -loglevel warning -y \
  -f lavfi -i "color=c=0x0b0f14:s=1280x720:d=11:r=25" \
  -vf "drawtext=fontfile=${FONT}:text='裕量哨兵 MarginSentinel':fontcolor=0xffffff:fontsize=58:x=(w-text_w)/2:y=235,drawtext=fontfile=${FONT}:text='原理图电气安全裕量审查 Agent':fontcolor=0xc9d1d9:fontsize=30:x=(w-text_w)/2:y=335,drawtext=fontfile=${FONT}:text='真实终端演示 · 可复核的规则与报告':fontcolor=0x8b949e:fontsize=20:x=(w-text_w)/2:y=400" \
  -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 25 "$OUT/title.mp4"

ffmpeg -hide_banner -loglevel warning -y \
  -f lavfi -i "color=c=0x0b0f14:s=1280x720:d=12:r=25" \
  -vf "drawtext=fontfile=${FONT}:text='用真实数据，做可复核的裕量审查':fontcolor=0xffffff:fontsize=38:x=(w-text_w)/2:y=280,drawtext=fontfile=${FONT}:text='GitHub\\: github.com/xiexu-fengshuang/margin-sentinel':fontcolor=0x7ee787:fontsize=26:x=(w-text_w)/2:y=370" \
  -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 25 "$OUT/end.mp4"

ffmpeg -hide_banner -loglevel warning -y \
  -i "$OUT/terminal.mp4" \
  -vf "pad=1280:720:0:0:color=0x0b0f14" \
  -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 25 "$OUT/terminal_pad.mp4"

python3 demo/make_subtitles.py "$OUT/terminal.mp4"

cat >"$OUT/concat.txt" <<EOF
file '$OUT/title.mp4'
file '$OUT/terminal_pad.mp4'
file '$OUT/end.mp4'
EOF

ffmpeg -hide_banner -loglevel warning -y \
  -f concat -safe 0 -i "$OUT/concat.txt" \
  -vf "subtitles=filename='$ROOT/demo/subtitles.srt':force_style='FontName=Noto Sans CJK SC,FontSize=21,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3,Outline=1,Shadow=0,MarginV=12'" \
  -c:v libx264 -preset medium -crf 21 -pix_fmt yuv420p -r 25 -movflags +faststart \
  "$FINAL"

ffmpeg -hide_banner -loglevel error -y -ss 00:00:02 -i "$FINAL" -frames:v 1 -update 1 "$COVER"
ffprobe -v error -show_entries format=duration,size -of default=noprint_wrappers=1 "$FINAL"
echo "wrote $FINAL"
