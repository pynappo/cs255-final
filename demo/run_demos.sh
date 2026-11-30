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
# greedy 23/28 -> local search 27/28, which is also the proven optimum.
solved -n 28 -k 3 --seed 13 --radius 300 --algo greedy -o "$OUT/1a-greedy.png"
solved -n 28 -k 3 --seed 13 --radius 300 --algo local  -o "$OUT/1b-local.png"

echo
echo "== 2. both heuristics lose by 2 clients to exact search =="
# greedy 25 -> local 26 -> exact 28 (full coverage).
solved -n 28 -k 4 --seed 7 --radius 300 --algo greedy -o "$OUT/2a-greedy.png"
solved -n 28 -k 4 --seed 7 --radius 300 --algo local  -o "$OUT/2b-local.png"
solved -n 28 -k 4 --seed 7 --radius 300 --algo exact  -o "$OUT/2c-exact.png"

echo
echo "== 3. both heuristics lose by 3 clients to exact search =="
# greedy 18 -> local 19 -> exact 21.
solved -n 32 -k 3 --seed 51 --radius 250 --algo greedy -o "$OUT/3a-greedy.png"
solved -n 32 -k 3 --seed 51 --radius 250 --algo local  -o "$OUT/3b-local.png"
solved -n 32 -k 3 --seed 51 --radius 250 --algo exact  -o "$OUT/3c-exact.png"

echo
echo "images written to $OUT"
