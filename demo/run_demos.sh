#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
OUT="${1:-demo/out}"
mkdir -p "$OUT"

solved() { uv run wifi "$@" | head -1; }

solved -n 44 -k 3 --seed 1 --radius 300 --algo greedy -o "$OUT/a-greedy.png"
solved -n 44 -k 3 --seed 1 --radius 300 --algo local  -o "$OUT/b-local.png"
solved -n 44 -k 3 --seed 1 --radius 300 --algo exact  -o "$OUT/c-exact.png"

echo
echo "images written to $OUT"
