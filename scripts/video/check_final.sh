#!/usr/bin/env bash
# Structural check of a final demo export. Does NOT replace watching it with sound.
# Usage: check_final.sh <final.mp4>
# Frames for a visual spot check go to video-out/final/<name>-frames/.
set -uo pipefail
FFMPEG="${FFMPEG:-$(command -v ffmpeg || echo /opt/homebrew/bin/ffmpeg)}"
FFPROBE="${FFPROBE:-$(command -v ffprobe || echo /opt/homebrew/bin/ffprobe)}"
f="${1:-}"
[ -n "$f" ] && [ -f "$f" ] || { echo "usage: check_final.sh <final.mp4> (file not found: ${f:-})"; exit 2; }
root="$(cd "$(dirname "$0")/../.." && pwd)"
fail=0; warn=0
ok(){ echo "  PASS  $*"; }
bad(){ echo "  FAIL  $*"; fail=$((fail+1)); }
wn(){ echo "  WARN  $*"; warn=$((warn+1)); }

echo "== $f"
fmt=$("$FFPROBE" -v error -show_entries format=format_name,duration -of default=nw=1 "$f")
echo "$fmt" | grep -q 'format_name=.*mp4' && ok "container mp4" || bad "container is not mp4"
dur=$(echo "$fmt" | sed -n 's/^duration=//p')

# faststart: moov atom must appear before mdat
order=$(python3 - "$f" <<'PY'
import struct, sys
f = open(sys.argv[1], 'rb'); pos = 0; seen = []
size_total = f.seek(0, 2); f.seek(0)
while pos < size_total:
    f.seek(pos); h = f.read(8)
    if len(h) < 8: break
    sz, t = struct.unpack('>I4s', h); t = t.decode('latin1')
    if sz == 1: sz = struct.unpack('>Q', f.read(8))[0]
    if t in ('moov', 'mdat'): seen.append(t)
    if sz == 0: break
    pos += sz
print(','.join(seen))
PY
)
case "$order" in moov,mdat*) ok "faststart (moov before mdat)";; *) bad "not faststart (atom order: $order)";; esac

v=$("$FFPROBE" -v error -select_streams v:0 -show_entries stream=codec_name,profile,pix_fmt,width,height,r_frame_rate,avg_frame_rate -of default=nw=1 "$f")
g(){ echo "$v" | sed -n "s/^$1=//p"; }
[ "$(g codec_name)" = h264 ] && ok "video h264" || bad "video codec $(g codec_name)"
[ "$(g profile)" = High ] && ok "profile High" || bad "profile $(g profile)"
[ "$(g pix_fmt)" = yuv420p ] && ok "yuv420p" || bad "pix_fmt $(g pix_fmt)"
[ "$(g width)x$(g height)" = 1920x1080 ] && ok "1920x1080" || bad "size $(g width)x$(g height)"
if [ "$(g r_frame_rate)" = 30/1 ] && [ "$(g avg_frame_rate)" = 30/1 ]; then ok "30/1 fps constant"; else bad "frame rate r=$(g r_frame_rate) avg=$(g avg_frame_rate)"; fi

a=$("$FFPROBE" -v error -select_streams a:0 -show_entries stream=codec_name,sample_rate,channels,duration -of default=nw=1 "$f")
adur=""
if [ -z "$a" ]; then
  bad "NO audio stream"
else
  ag(){ echo "$a" | sed -n "s/^$1=//p"; }
  [ "$(ag codec_name)" = aac ] && ok "audio AAC" || bad "audio codec $(ag codec_name)"
  [ "$(ag sample_rate)" = 48000 ] && ok "48 kHz" || bad "sample rate $(ag sample_rate)"
  [ "$(ag channels)" = 2 ] && ok "stereo" || bad "channels $(ag channels)"
  adur=$(ag duration)
fi

python3 - "$dur" "${adur:-}" <<'PY'
import sys
d = float(sys.argv[1]); a = sys.argv[2]
r = []
if d > 180: r.append(("FAIL", f"duration {d:.1f}s exceeds 180s"))
elif d > 175: r.append(("WARN", f"duration {d:.1f}s above 175s (target 170-175s)"))
elif d < 170: r.append(("WARN", f"duration {d:.1f}s below 170s target"))
else: r.append(("PASS", f"duration {d:.1f}s within 170-175s"))
if a:
    a = float(a)
    r.append(("PASS" if abs(a - d) <= 1 else "FAIL", f"audio {a:.2f}s vs video {d:.2f}s (limit 1s)"))
for k, m in r: print(f"  {k}  {m}")
sys.exit(sum(1 for k, _ in r if k == "FAIL"))
PY
rc=$?; fail=$((fail+rc))

# Frame extraction at beat midpoints (storyboard slots: starts 0,20,34,61,78,97,131,151; lengths 20,14,27,17,19,34,20,21)
name=$(basename "${f%.*}")
fd="$root/video-out/final/$name-frames"
mkdir -p "$fd"
i=0
for mid in 10 27 47.5 69.5 87.5 114 141 161.5; do
  i=$((i+1))
  "$FFMPEG" -hide_banner -loglevel error -y -ss "$mid" -i "$f" -frames:v 1 "$fd/beat-$i-mid.png" 2>/dev/null
done
echo "  frames: $(ls "$fd" | wc -l | tr -d ' ') beat-midpoint PNGs in ${fd#$root/}/ (open them and look)"

if [ -n "$a" ]; then
  echo "== audio hints (not a verdict)"
  "$FFMPEG" -hide_banner -nostats -i "$f" -vn -af volumedetect -f null - 2>&1 | grep -E 'mean_volume|max_volume' | sed 's/^.*\] /  /'
  sil=$("$FFMPEG" -hide_banner -nostats -i "$f" -vn -af silencedetect=noise=-40dB:d=3 -f null - 2>&1 | grep -E 'silence_(start|end)')
  if [ -n "$sil" ]; then echo "  silences > 3 s (-40 dB):"; echo "$sil" | sed 's/^.*\] /    /'; else echo "  no silences > 3 s at -40 dB"; fi
fi

echo
if [ "$fail" -eq 0 ]; then echo "RESULT: structural checks PASSED ($warn warning(s))"; else echo "RESULT: structural checks FAILED ($fail failure(s))"; fi
echo "NOTE: this does NOT replace watching the video end to end WITH SOUND (intelligibility, sync, labels)."
[ "$fail" -eq 0 ]
