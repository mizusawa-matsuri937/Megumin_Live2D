#!/bin/zsh
set -eu
cd "$(dirname "$0")"
python3 -B common.py
B=/Applications/Blender.app/Contents/MacOS/Blender
for m in A_LBS A_DQ B_Cage C_DQ B2_Cage C2_DQ C3_DQ; do
  "$B" -b --factory-startup -noaudio -t 2 --python-exit-code 1 -P trial.py -- all "$m" --save > "bench_$m.log" 2>&1 || { tail -30 "bench_$m.log"; exit 1; }
  grep 'DONE' "bench_$m.log"
done
