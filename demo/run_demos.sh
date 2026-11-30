#!/usr/bin/env bash
# Demos for the two ways the heuristics lose.
#
#   improvement: greedy is beaten by local search, but local search already finds
#                the exact optimum — one cheap pass closes the gap.
#   gap:         even after local search the heuristics stop short of the exact
#                optimum, which is proven by exhaustive enumeration.
#
# Cases come from demo/cases.json, produced by `python demo/find_cases.py` and
# re-checked by the test suite. Run from the repository root:
#
#   bash demo/run_demos.sh [outdir]

set -euo pipefail

cd "$(dirname "$0")/.."
OUT="${1:-demo/out}"
mkdir -p "$OUT"

solved() { uv run max-fi "$@" | head -1; }

echo "== 1. local search fixes greedy's mistake (exact adds nothing) =="
# greedy 19 -> local 23 -> exact 23.
solved -n 24 -k 3 --seed 38 --radius 300 --algo greedy -o "$OUT/1a-greedy.png"
solved -n 24 -k 3 --seed 38 --radius 300 --algo local  -o "$OUT/1b-local.png"

echo "== 2. both heuristics lose by 3 clients to exact search =="
# greedy 34 -> local 36 -> exact 39.
solved -n 40 -k 4 --seed 1 --radius 300 --algo greedy -o "$OUT/2a-greedy.png"
solved -n 40 -k 4 --seed 1 --radius 300 --algo local  -o "$OUT/2b-local.png"
solved -n 40 -k 4 --seed 1 --radius 300 --algo exact  -o "$OUT/2c-exact.png"

echo "== 3. both heuristics lose by 3 clients to exact search =="
# greedy 33 -> local 34 -> exact 37.
solved -n 44 -k 3 --seed 1 --radius 300 --algo greedy -o "$OUT/3a-greedy.png"
solved -n 44 -k 3 --seed 1 --radius 300 --algo local  -o "$OUT/3b-local.png"
solved -n 44 -k 3 --seed 1 --radius 300 --algo exact  -o "$OUT/3c-exact.png"

echo
echo "images written to $OUT"
