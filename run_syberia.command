#!/bin/sh
# One-step launcher (macOS/Linux): pass the game folder and output folder.
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$DIR/run_syberia.py" "$@"
