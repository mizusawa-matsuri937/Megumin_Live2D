#!/bin/zsh
# Each Blender process terminates before the next one opens a scene.
set -eu
cd "$(dirname "$0")/.."
for stage in "$@"; do
  case "$stage" in
    rim|soft|soft2|soft3|soft4) job=(src/draw.py -- "$stage" draft "$stage" front inner back sweep dorsal) ;;
    nail|web|mix|bound|blend|chosen|profile|refine|trial|lite) job=(src/draw.py -- "$stage" draft base front inner back sweep dorsal top stride) ;;
    compare) job=(src/draw.py -- compare release base front inner back sweep dorsal top stride) ;;
    master|r1match|color|clay) job=(src/draw.py -- "$stage" release soft4) ;;
    study_*) job=(src/draw.py -- "${stage#study_}" draft soft4 front inner back sweep dorsal top stride) ;;
    *) echo "Unknown stage"; exit 2;;
  esac
  echo "START $stage"
  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "${job[@]}" >"work/${stage}.log" 2>&1 || { tail -17 "work/${stage}.log";exit 1; }
  tail -4 "work/${stage}.log"
done
