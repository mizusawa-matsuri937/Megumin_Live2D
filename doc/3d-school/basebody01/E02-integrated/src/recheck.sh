#!/bin/zsh
# Only one memory-intensive verification process at a time.
set -eu
cd "$(dirname "$0")/.."
blender=/Applications/Blender.app/Contents/MacOS/Blender
for stage in "$@";do
  print "START $stage"
  case "$stage" in
    reopen_body|interfaces) job=("$blender" -b --factory-startup --disable-autoexec --python-exit-code 1 -P "src/$stage.py");;
    audit_body) job=(python3 -B src/audit_body.py);;
    hands) job=(python3 -B team/07/check_readback.py);;
    *) exit 2;;
  esac
  "${job[@]}" >"work/${stage}.log" 2>&1 || { tail -16 "work/${stage}.log"; exit 1; }
  tail -4 "work/${stage}.log"
done
