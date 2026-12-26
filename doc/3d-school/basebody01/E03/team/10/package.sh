#!/bin/zsh
set -eu
cd "$(dirname "$0")"
B=/Applications/Blender.app/Contents/MacOS/Blender
"$B" -b --factory-startup -noaudio -t 2 --python-exit-code 1 -P trial.py -- all all --save --package-only > package.log 2>&1 || { tail -24 package.log; exit 1; }
grep PACKAGE package.log
