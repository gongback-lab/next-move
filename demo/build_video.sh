#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
rm -rf seg && mkdir -p seg

card() {
  ffmpeg -y -v error -loop 1 -framerate 30 -i "cards/${1}.png" -t "${2}" \
    -vf "scale=1920:1080,format=yuv420p" -c:v libx264 -crf 20 -preset veryfast -r 30 "seg/${3}.mp4"
}

card 01_intro 9 a1
card 02_problem 20 a2
ffmpeg -y -v error -i demo-recording.webm -vf "scale=1920:1080,fps=30,format=yuv420p" -an \
  -c:v libx264 -crf 20 -preset veryfast -r 30 seg/a3.mp4
card 03_control 30 a4
card 04_rubric 35 a5
card 05_reproduce 28 a6

cat > seg/list.txt <<'LIST'
file 'a1.mp4'
file 'a2.mp4'
file 'a3.mp4'
file 'a4.mp4'
file 'a5.mp4'
file 'a6.mp4'
LIST

ffmpeg -y -v error -f concat -safe 0 -i seg/list.txt -c copy seg/joined.mp4
ffprobe -v error -show_entries format=duration -of default=nw=1 seg/joined.mp4
