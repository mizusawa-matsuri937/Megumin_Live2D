#!/bin/zsh
# Render to a fresh temporary directory and leave both GLBs and the review untouched.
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
original="$revision/../round1/model/Megumin_04_Head_R1.glb"
revised="$revision/model/Megumin_04_Head_R2.glb"
hash1=af316743785c972338cf158d05059f3b1a07ea72ab6185516bb685cf55a65a92
hash2=81b9022dd3fab2ce76a9836c4aadb9efd9f21e6e7d0aa83a00fc983a845b64fa

run=$(mktemp -d "${TMPDIR:-/tmp}/glb-static-review.XXXXXX")
print "Temporary review directory: $run"
cd "$run"
prefix=$(brew --prefix)
flags=(-std=c++17 -O3 "-I$prefix/include" "-L$prefix/lib" -lpng)
clang++ "$src/render.cpp" "${flags[@]}" -lturbojpeg -o render
clang++ "$src/layout.mm" "${flags[@]}" -fobjc-arc -framework Foundation -framework CoreGraphics -framework CoreText -o layout
clang++ "$src/verify.cpp" "${flags[@]}" -o verify

function renderOneView {
    node "$src/decode.mjs" "$model" "$digest" | "$run/render" "$@"
}

function renderDetails {
    renderOneView eyes    2280 780  2 90 0   .156 .22 .582 0 detail
    renderOneView jaw     1800 1020 2 90 0   .170 .22 .431 0 detail
    renderOneView jaw-low 1800 1020 2 90 -25 .170 .22 .403 0 detail
    renderOneView bottom  1800 1020 2 90 -25 .170 .22 .403 0 bottom
}

function renderFull {
    # Convert horizontal offsets from the +X front to azimuths measured from +Z.
    renderOneView "angles/$1" 960 1200 3 "$((90+$2))" "$3" 1.065 0 .4903564455 0 full
}

model=$original
digest=$hash1
renderDetails
mkdir -p r2/angles
cd r2
model=$revised
digest=$hash2
renderDetails &
details=$!
renderFull front 0 0
renderFull back 180 0
for a in 30 45 60 90; do
    renderFull "yaw-m$a" "-$a" 0
    renderFull "yaw-p$a" "$a" 0
done
renderFull pitch-p25 0 25
renderFull pitch-m25 0 -25
wait "$details"
"$run/layout"
"$run/verify"
print "Review PNGs: $run/r2"
