#!/bin/zsh
# The model uses meshoptimizer 1.3.0 for independent decoding.
# The viewer builder uses the 0.24.0 browser bundle, also external to the project.
set -euo pipefail
if (( $# != 2 )); then
  print -u2 "Usage: zsh replay.sh /path/to/meshoptimizer-1.3.0 /path/to/meshoptimizer-0.24.0"
  exit 2
fi
src=${0:A:h}
export MESHOPTIMIZER_DIR=${1:A}
web=${2:A}
dir=$(mktemp -d "${TMPDIR:-/tmp}/face-r3.XXXXXX")
print "Replay folder $dir"
r2="$src/../../refinement01/model/Megumin_04_Head_R2.glb"
prefix=$(brew --prefix)
cd "$dir"
clang++ -O3 -std=c++17 -I"$prefix/include" -L"$prefix/lib" "$src/patch.cpp" -lpng -o repair
node "$src/angles/decode.mjs" "$r2" 81b9022dd3fab2ce76a9836c4aadb9efd9f21e6e7d0aa83a00fc983a845b64fa | ./repair
node "$src/pack.cjs" "$r2" color.png R3.glb
node "$src/viewer/build.cjs" "$r2" "$dir/R3.glb" "$dir/compare.html" "$web"
cmp R3.glb "$src/../model/Megumin_04_Head_R3.glb"
cmp compare.html "$src/../review/compare.html"
print "R3 GLB and comparison HTML identical to delivery"
