"""Searches parameter space for layouts showing heuristics losing to exact search.

Writes demo/cases.json, which the test suite re-checks. Two kinds of case are collected:

- improvement: local search beats greedy (greedy leaves gains on the table)
- gap:         exact search beats local search (the heuristics are genuinely suboptimal)

The two kinds overlap when exact also beats local. Runs are kept small enough that the
exhaustive search finishes, so every case is a *proven* optimum.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from max_fi.exact import combinations_up_to, exact_solve  # noqa: E402
from max_fi.generate import generate_instance  # noqa: E402
from max_fi.greedy import greedy_solve, local_search_solve  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
#: Kept low so every case enumerates in well under a second.
MAX_WORK = 200_000


def scan(ns=range(24, 69, 4), ks=(3, 4), seeds=range(0, 60), radii=(150, 200, 250, 300)):
    both: list[dict] = []
    improvements: list[dict] = []
    gaps: list[dict] = []
    for n in ns:
        for k in ks:
            for radius in radii:
                for seed in seeds:
                    inst = generate_instance(n=n, k=k, seed=seed, radius=radius)
                    if inst.universe_size == 0 or inst.non_empty.__len__() < k + 1:
                        continue
                    if combinations_up_to(len(inst.non_empty), k) > MAX_WORK:
                        continue
                    g = greedy_solve(inst).covered
                    local, l = local_search_solve(inst)
                    if l == g:
                        continue
                    ex = exact_solve(inst)
                    if not ex.complete:
                        continue
                    case = {
                        "n": n,
                        "k": k,
                        "seed": seed,
                        "radius": radius,
                        "universe": inst.universe_size,
                        "greedy": g,
                        "local": l,
                        "exact": ex.covered,
                        "local_aps": local,
                        "exact_aps": ex.chosen,
                    }
                    # Prefer the strongest demonstrations.
                    if ex.covered > l:
                        both.append(case)
                    elif len(improvements) < 200:
                        improvements.append(case)
                    if ex.covered > l and len(gaps) < 200:
                        gaps.append(case)
        print(f"n={n}: {len(improvements)} improvements, {len(gaps)} gaps so far", file=sys.stderr)
        if len(improvements) >= 200 and len(gaps) >= 200:
            break
    return improvements, gaps, both


def main() -> int:
    improvements, gaps, both = scan()
    if not improvements or not gaps:
        print("no case found; widen the scan", file=sys.stderr)
        return 1

    # Ranked by relative gap, ties broken toward smaller layouts.
    def rank_gap(c):
        return (-(c["exact"] - c["local"]) / c["universe"], c["n"], c["k"])

    def rank_improve(c):
        return (-(c["local"] - c["greedy"]) / c["universe"], c["n"], c["k"])

    # Greedy's own shortfall: local search improves on it and comes no closer to exact.
    strict_improvement = sorted((c for c in improvements if c["exact"] <= c["local"]), key=rank_improve)
    gaps.sort(key=rank_gap)
    if not strict_improvement or len(gaps) < 2:
        print("scan did not separate the two categories; widen it", file=sys.stderr)
        return 1
    # Spread the picks by size and by k so the demos are not all one shape.
    first = strict_improvement[0]
    used = {(first["n"], first["k"])}
    rest = []
    for c in gaps:
        if (c["n"], c["k"]) in used:
            continue
        used.add((c["n"], c["k"]))
        rest.append(c)
        if len(rest) == 2:
            break
    if len(rest) < 2:
        rest = gaps[:2]
    # Tag each pick with the behaviour it demonstrates, so demos and docs can label them.
    first = dict(first, kind="improvement")
    rest = [dict(c, kind="gap") for c in rest]
    picks = sorted([first, *rest], key=lambda c: (c["n"], c["k"]))

    out = os.path.join(HERE, "cases.json")
    with open(out, "w") as fh:
        json.dump(picks, fh, indent=2)
        fh.write("\n")
    for c in picks:
        print(
            f"n={c['n']} k={c['k']} seed={c['seed']} r={c['radius']}: "
            f"greedy {c['greedy']} -> local {c['local']} -> exact {c['exact']} of {c['universe']}",
            file=sys.stderr,
        )
    print(f"wrote {out}", file=sys.stderr)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
