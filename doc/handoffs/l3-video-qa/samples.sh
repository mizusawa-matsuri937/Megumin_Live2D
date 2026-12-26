#!/bin/bash
set -eu
cd "$(dirname "$0")"
env -i HOME="$HOME" PATH="$PATH" TMPDIR="$TMPDIR" DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer "$HOME/.local/bin/python3" -B run_audio.py "$@"
