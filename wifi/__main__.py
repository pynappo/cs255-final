"""CLI: generate a Wi-Fi layout, solve it greedily, and write a PNG.

    python -m wifi --n 70 --k 3 --seed 4 --radius 220 --algo greedy -o out.png
"""

from __future__ import annotations

import argparse
import sys

from .exact import exact_solve
from .generate import DEFAULT_RADIUS, DEFAULT_WORLD, generate_instance
from .greedy import greedy_solve, local_search_solve
from .render import Plan, render_png

_COLORS = {
    "greedy": (64, 196, 255),
    "local": (255, 186, 73),
    "exact": (120, 230, 140),
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="wifi",
        description="Greedy maximum-coverage placement for a generated Wi-Fi layout.",
    )
    p.add_argument("-n", "--n", type=int, required=True, help="number of clients")
    p.add_argument("-k", "--k", type=int, required=True, help="number of sites to place")
    p.add_argument("--sites", type=int, default=None, help="candidate sites (default: n)")
    p.add_argument("--seed", type=int, default=0, help="layout seed (default: 0)")
    p.add_argument("--radius", type=float, default=DEFAULT_RADIUS, help="coverage radius")
    p.add_argument("--world", type=float, default=DEFAULT_WORLD, help="map width in world units")
    p.add_argument(
        "--algo",
        choices=sorted(_COLORS),
        default="greedy",
        help="which solver's sites to draw (default: greedy)",
    )
    p.add_argument(
        "--exact-limit-ms",
        type=float,
        default=None,
        help="time budget for --algo exact; the run is labelled unproven if it stops early",
    )
    p.add_argument("-o", "--out", default="coverage.png", help="output PNG path")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    inst = generate_instance(
        n=args.n,
        k=args.k,
        seed=args.seed,
        sites=args.sites,
        radius=args.radius,
        world=args.world,
    )

    if inst.universe_size == 0:
        print("no client is within reach of any candidate site", file=sys.stderr)
        return 1

    greedy = greedy_solve(inst)
    local, local_covered = local_search_solve(inst)
    note = ""
    if args.algo == "greedy":
        plan = Plan(f"Greedy", greedy.chosen, greedy.covered, _COLORS["greedy"])
    elif args.algo == "local":
        plan = Plan("Greedy + local search", local, local_covered, _COLORS["local"])
    else:
        exact = exact_solve(inst, time_limit_ms=args.exact_limit_ms)
        plan = Plan("Exact", exact.chosen, exact.covered, _COLORS["exact"])
        note = exact.label

    render_png(inst, plan, args.out, caption=note)
    print(f"{plan.label}: {plan.covered}/{inst.universe_size} clients  sites {plan.chosen}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
