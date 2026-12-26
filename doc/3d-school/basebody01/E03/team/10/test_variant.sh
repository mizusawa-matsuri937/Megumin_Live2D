#!/bin/zsh
set -eu
cd "$(dirname "$0")"
python3 -B common.py
m=$1
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -noaudio -t 2 --python-exit-code 1 -P trial.py -- all "$m" --save > "bench_$m.log" 2>&1 || { tail -30 "bench_$m.log"; exit 1; }
grep 'DONE' "bench_$m.log"
zsh render.sh all --test
python3 -B measure.py | grep "$m"
