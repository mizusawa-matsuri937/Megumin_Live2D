#!/bin/zsh
# Read-only GLB review. All renders and binaries stay in a new temporary directory.
set -euo pipefail
unsetopt BG_NICE
if (( $# != 1 )); then
    print -u2 "Usage: zsh replay.sh <path-to-node_modules/meshoptimizer>"
    exit 2
fi
export MESHOPTIMIZER_DIR=${1:A}
[[ -f "$MESHOPTIMIZER_DIR/meshopt_decoder.mjs" ]] || { print -u2 "Missing meshoptimizer decoder"; exit 2; }
src=${0:A:h}
revision=${src:h:h}
original="$revision/../refinement01/model/Megumin_04_Head_R2.glb"
revised="$revision/model/Megumin_04_Head_R3.glb"
hash2=81b9022dd3fab2ce76a9836c4aadb9efd9f21e6e7d0aa83a00fc983a845b64fa
hash3=a017f1d17baa429fc72e21dac2c29ab8dcbfc5aaf3692d08f1835bc775104708
run=$(mktemp -d "${TMPDIR:-/tmp}/glb-r3-review.XXXXXX")
print "Temporary review directory: $run"
cd "$run"
mkdir r2 r3
prefix=$(brew --prefix)
flags=(-std=c++17 -O3 "-I$prefix/include" "-L$prefix/lib" -lpng)
clang++ "$src/render.cpp" "${flags[@]}" -lturbojpeg -o render
clang++ "$src/layout.mm" "${flags[@]}" -fobjc-arc -framework Foundation -framework CoreGraphics -framework CoreText -o layout
source "$src/cameras.zsh"
(cd r2; model=$original; digest=$hash2; renderDetails) &
r2details=$!
(cd r3; model=$revised; digest=$hash3; renderDetails) &
r3details=$!
(cd r3; model=$revised; digest=$hash3; renderFaces)
wait "$r2details"
wait "$r3details"
"$run/layout"
print "Review PNGs: $run/detail.png and $run/board.png"
