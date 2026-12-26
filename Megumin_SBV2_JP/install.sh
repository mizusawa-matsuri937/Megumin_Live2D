#!/bin/bash
# Run from the checkout on an Apple Silicon Mac with uv. No change to Qwen.
set -euo pipefail
cd "$(dirname "$0")/.."
venv=Megumin_Live2D_Studio/.venv_sbv2
deps=.venv_sbv2

if [[ ! -x "$venv/bin/python" ]]; then
    uv venv --python 3.11 "$venv"
fi
"$venv/bin/python" -c 'import sys; assert sys.version_info[:2] == (3, 11)'

# Keep third-party code outside Studio's recursive source/stdlib checks.
# The interpreter and its assets remain local to the Studio virtual environment.
if [[ ! -L "$venv/lib" ]]; then
    mkdir -p "$deps"
    if [[ -e "$deps/lib" || -L "$deps/lib" || -e "$deps/bin" || -L "$deps/bin" ]]; then
        echo "Existing dependency directory at $deps. Check it before installing." >&2
        exit 1
    fi
    mv "$venv/lib" "$deps/lib"
    ln -s "../../$deps/lib" "$venv/lib"
    ln -s "../$venv/bin" "$deps/bin"
fi
[[ "$venv/lib" -ef "$deps/lib" && "$venv/bin" -ef "$deps/bin" ]]
uv pip install --python "$venv/bin/python" -r Megumin_SBV2_JP/requirements.txt
uv pip check --python "$venv/bin/python"
"$venv/bin/python" Megumin_SBV2_JP/sbv2_prepare.py

