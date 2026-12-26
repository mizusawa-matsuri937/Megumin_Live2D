#!/bin/zsh
# Explicit queue. Only one Blender process, one high-resolution model at any time.
set -eu
cd "$(dirname "$0")/.."
for item in "$@"; do
 case "$item" in
  arc|curve|fit|raw|master) job=(src/detail.py -- "$item" release) ;;
  color|clay|e02) job=(src/frames.py -- "$item") ;;
  satin|velvet|check|selected|fine) job=(src/detail.py -- "$item" draft) ;;
  *) exit 2 ;;
 esac
 echo "START $item"
 /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "${job[@]}" > "work/set-$item.log" 2>&1 || { tail -18 "work/set-$item.log"; exit 1; }
 tail -4 "work/set-$item.log"
done
