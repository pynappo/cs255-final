"""Times each solver across layouts, for the README's runtime comparison table.

Run with `uv run python demo/bench.py`. Exact search is bounded by a time limit, so a
row that reports `timeout` means the run was stopped rather than showing a number that
took minutes to produce.
"""

from __future__ import annotations

import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wifi.exact import combinations_up_to, exact_solve  # noqa: E402
from wifi.generate import generate_instance  # noqa: E402
from wifi.greedy import greedy_solve, local_search_solve  # noqa: E402

#: Wall-clock cap for a single exact run; rows past this are reported as timed out.
EXACT_LIMIT_MS = 3000
#: Timings are repeated so a single scheduler hiccup does not set the number.
REPEATS = 5

# (n, k, m) triples: vary each axis in turn from a baseline.
BASELINE = (200, 5, 200)
CASES = sorted({
    # vary n
    (50, 5, 200), (100, 5, 200), (200, 5, 200), (400, 5, 200), (800, 5, 200),
    # vary k
    (200, 2, 200), (200, 3, 200), (200, 5, 200), (200, 8, 200), (200, 12, 200),
    # vary m
    (200, 5, 20), (200, 5, 50), (200, 5, 100), (200, 5, 200), (200, 5, 400),
})


def best_ms(fn, repeats: int = REPEATS) -> float:
    """Fastest of several runs; the minimum is the least noisy estimate of the cost."""
    times = []
    for _ in range(repeats):
        t = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t) * 1000.0)
    return min(times)


def measure(n: int, k: int, m: int) -> dict:
    inst = generate_instance(n=n, k=k, seed=4, aps=m)
    greedy = greedy_solve(inst)
    local, local_covered = local_search_solve(inst)

    t_greedy = best_ms(lambda: greedy_solve(inst))
    t_local = best_ms(lambda: local_search_solve(inst))

    work = combinations_up_to(len(inst.non_empty), inst.k)
    exact = exact_solve(inst, time_limit_ms=EXACT_LIMIT_MS)
    # A stopped run reports the best subset it saw, which is not the optimum, so its
    # coverage is reported as missing rather than alongside the heuristic answers.
    exact_covered = exact.covered if exact.complete else None

    return {
        "n": n,
        "k": k,
        "m": m,
        "universe": inst.universe_size,
        "reachable": len(inst.non_empty),
        "work": work,
        "greedy": greedy.covered,
        "local": local_covered,
        "exact": exact_covered,
        "t_greedy": t_greedy,
        "t_local": t_local,
        "t_exact": None if not exact.complete else exact.elapsed_ms,
        "exact_complete": exact.complete,
        "exact_evaluated": exact.evaluated,
    }


def main() -> int:
    rows = [measure(*case) for case in CASES]
    print("| n | k | m | clients | greedy (ms) | +local (ms) | exact (ms) | exact subsets |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in rows:
        exact_cell = "> 3000" if r["t_exact"] is None else f"{r['t_exact']:.0f}"
        work = f"{r['work']:,}" if r["work"] < 10**9 else f"{r['work']:.2e}"
        print(
            f"| {r['n']} | {r['k']} | {r['m']} | {r['universe']} | {r['t_greedy']:.2f} | "
            f"{r['t_local']:.2f} | {exact_cell} | {work} |"
        )
    print()
    for r in rows:
        print(
            f"n={r['n']} k={r['k']} m={r['m']}: covered {r['greedy']}/{r['local']}/{r['exact']}"
            f"  reachable APs {r['reachable']}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
