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

solved() { uv run wifi "$@" | head -1; }

echo "== 1. local search fixes greedy's mistake (exact adds nothing) =="
# greedy 20/24 -> local search 24/24, which is also the proven optimum.
solved -n 24 -k 4 --seed 49 --radius 300 --algo greedy -o "$OUT/1a-greedy.png"
solved -n 24 -k 4 --seed 49 --radius 300 --algo local  -o "$OUT/1b-local.png"

echo
echo "== 2. both heuristics lose by 4 clients to exact search =="
# greedy 37 -> local 38 -> exact 42.
solved -n 44 -k 4 --seed 41 --radius 300 --algo greedy -o "$OUT/2a-greedy.png"
solved -n 44 -k 4 --seed 41 --radius 300 --algo local  -o "$OUT/2b-local.png"
solved -n 44 -k 4 --seed 41 --radius 300 --algo exact  -o "$OUT/2c-exact.png"

echo
echo "== 3. both heuristics lose by 4 clients to exact search =="
# greedy 33 -> local 35 -> exact 39.
solved -n 48 -k 3 --seed 59 --radius 300 --algo greedy -o "$OUT/3a-greedy.png"
solved -n 48 -k 3 --seed 59 --radius 300 --algo local  -o "$OUT/3b-local.png"
solved -n 48 -k 3 --seed 59 --radius 300 --algo exact  -o "$OUT/3c-exact.png"

echo
echo "images written to $OUT"
