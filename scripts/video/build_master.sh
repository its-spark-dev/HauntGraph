#!/usr/bin/env bash
# Build the SILENT narration-ready master from the latest (or given) capture directory.
# Output: <repo>/video-out/<capture timestamp>-silent-master/hauntgraph-demo-silent-master.mp4
# (1920x1080, 30 fps CFR, H.264 high, yuv420p, faststart, no audio), plus timings.json and beat PNGs.
# video-out/ is gitignored. Refuses to overwrite an existing master.
# Usage: build_master.sh [capture_dir]
# Env MASTER_OUT_DIR=<dir> directs output to an explicit new folder (default as above).
set -euo pipefail
FFMPEG="${FFMPEG:-$(command -v ffmpeg || echo /opt/homebrew/bin/ffmpeg)}"
[ -x "$FFMPEG" ] || { echo "ERROR: ffmpeg not found (brew install ffmpeg)"; exit 1; }
dir="${1:-}"
if [ -z "$dir" ]; then
  dir=$(ls -dt /tmp/hg-video/20*/ 2>/dev/null | while read -r d; do
    ls "$d"video/*.webm >/dev/null 2>&1 && { echo "${d%/}"; break; }; done)
fi
[ -n "$dir" ] && [ -d "$dir" ] || { echo "ERROR: no capture directory with video/*.webm under /tmp/hg-video"; exit 1; }
webm=$(ls "$dir"/video/*.webm | head -1)
# Trim the page-load lead-in so the master starts at beat 1 (offset recorded in timings.json).
start=$(python3 -c "import json,sys;print(json.load(open('$dir/timings.json'))['beats'][0]['start_offset_s'])")
# End at the last beat's end so the context-close tail is not included.
len=$(python3 -c "import json;t=json.load(open('$dir/timings.json'))['beats'];print(round(t[-1]['start_offset_s']+t[-1]['actual_s']-t[0]['start_offset_s'],3))")
root="$(cd "$(dirname "$0")/../.." && pwd)"
odir="${MASTER_OUT_DIR:-$root/video-out/$(basename "$dir")-silent-master}"
out="$odir/hauntgraph-demo-silent-master.mp4"
[ ! -e "$out" ] || { echo "ERROR: $out already exists; refusing to overwrite"; exit 1; }
mkdir -p "$odir"
cp -p "$dir/timings.json" "$odir/"
cp -p "$dir"/beat-*.png "$odir/" 2>/dev/null || true
"$FFMPEG" -hide_banner -loglevel error -y -ss "$start" -t "$len" -i "$webm" \
  -vf "scale=1920:1080:flags=lanczos,fps=30,format=yuv420p" -r 30 -fps_mode cfr \
  -c:v libx264 -profile:v high -preset slow -crf 16 -pix_fmt yuv420p -an \
  -movflags +faststart "$out"
echo "silent master: $out (trimmed ${start}s lead-in)"
