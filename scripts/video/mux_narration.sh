#!/usr/bin/env bash
# Mux an owner-recorded narration file into the silent master WITHOUT re-encoding video.
# Usage: mux_narration.sh <narration audio file> [silent_master.mp4]
# Output: <master dir>/hauntgraph-demo-final.mp4 (video stream copied; AAC 48 kHz stereo 192k).
set -euo pipefail
MAX_TOTAL=175   # 2:55
TOL=1           # seconds of tolerance
FFMPEG="${FFMPEG:-$(command -v ffmpeg || echo /opt/homebrew/bin/ffmpeg)}"
FFPROBE="${FFPROBE:-$(command -v ffprobe || echo /opt/homebrew/bin/ffprobe)}"
aud="${1:-}"
[ -n "$aud" ] || { echo "usage: mux_narration.sh <narration audio file> [silent_master.mp4]"; exit 2; }
[ -f "$aud" ] || { echo "ERROR: narration file not found: $aud"; exit 1; }
master="${2:-}"
if [ -z "$master" ]; then
  master=$(ls -t /tmp/hg-video/20*/hauntgraph-demo-silent-master.mp4 2>/dev/null | head -1 || true)
fi
[ -n "$master" ] && [ -f "$master" ] || { echo "ERROR: silent master missing; run 'make video-master'"; exit 1; }
case "$(basename "$aud")" in *REHEARSAL-TTS*) echo "ERROR: refusing REHEARSAL-TTS audio as the deliverable"; exit 1;; esac
adur=$("$FFPROBE" -v error -show_entries format=duration -of csv=p=0 "$aud" || true)
[ -n "$adur" ] || { echo "ERROR: ffprobe cannot read audio duration from $aud"; exit 1; }
"$FFPROBE" -v error -select_streams a -show_entries stream=codec_type -of csv=p=0 "$aud" | grep -q audio \
  || { echo "ERROR: $aud has no audio stream"; exit 1; }
vdur=$("$FFPROBE" -v error -show_entries format=duration -of csv=p=0 "$master")
python3 - "$adur" "$vdur" "$MAX_TOTAL" "$TOL" <<'PY' || exit 1
import sys
a, v, mx, tol = map(float, sys.argv[1:])
print(f"narration {a:.2f}s, video {v:.2f}s, limit {mx:.0f}s (+{tol:.0f}s tolerance)")
if a > v + tol:
    sys.exit(f"ERROR: narration ({a:.2f}s) is longer than the video ({v:.2f}s)")
if max(a, v) > mx + tol:
    sys.exit(f"ERROR: total {max(a, v):.2f}s exceeds {mx:.0f}s")
PY
out="$(dirname "$master")/hauntgraph-demo-final.mp4"
"$FFMPEG" -hide_banner -loglevel error -y -i "$master" -i "$aud" -map 0:v:0 -map 1:a:0 \
  -c:v copy -c:a aac -ar 48000 -ac 2 -b:a 192k -movflags +faststart -t "$vdur" "$out"
echo "final: $out"
"$FFPROBE" -v error -show_entries stream=codec_type,codec_name,profile,width,height,r_frame_rate,pix_fmt,sample_rate,channels \
  -show_entries format=duration -of default=nw=1 "$out"
"$FFPROBE" -v error -select_streams a -show_entries stream=codec_name -of csv=p=0 "$out" | grep -q aac \
  && echo "audio present: yes" || { echo "audio present: NO"; exit 1; }
