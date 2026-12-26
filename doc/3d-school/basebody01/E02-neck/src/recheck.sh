#!/bin/zsh
set -eu
cd "$(dirname "$0")/.."
blender=/Applications/Blender.app/Contents/MacOS/Blender
for test in "$@";do
  print "START $test"
  case "$test" in
    reopen|contacts) run=("$blender" -b --factory-startup --disable-autoexec --python-exit-code 1 -P "src/$test.py") ;;
    geometry) run=(python3 -B src/geometry.py) ;;
    localqa) run=(python3 -B src/localqa.py readback) ;;
    *) exit 3 ;;
  esac
  "${run[@]}" > "work/$test.log" 2>&1 || { tail -16 "work/$test.log";exit 1; }
  tail -5 "work/$test.log"
done
