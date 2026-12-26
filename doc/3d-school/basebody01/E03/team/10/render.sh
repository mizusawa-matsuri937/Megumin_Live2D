#!/bin/zsh
set -eu
cd "$(dirname "$0")"
B=/Applications/Blender.app/Contents/MacOS/Blender
"$B" -b --factory-startup -noaudio -t 2 --python-exit-code 1 -P render.py -- "$@" > "render_${1}_${2:-final}.log" 2>&1 || { tail -30 "render_${1}_${2:-final}.log"; exit 1; }
grep 'RENDER' "render_${1}_${2:-final}.log"
