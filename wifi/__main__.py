"""CLI: generate a Wi-Fi layout, solve it greedily, and write a PNG.

    python -m wifi --n 70 --k 3 --seed 4 --radius 220 --algo greedy -o out.png
"""

from __future__ import annotations

import argparse
import sys

from .exact import exact_solve
from .generate import DEFAULT_RADIUS, DEFAULT_WORLD, generate_instance
from .greedy import coverage_of, greedy_solve, local_search_steps
from .render import Plan, render_gif, render_png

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
    p.add_argument("-k", "--k", type=int, required=True, help="number of APs to place")
    p.add_argument(
        "-m",
        "--m",
        type=int,
        default=None,
        help="candidate AP locations to choose from (default: n // 2)",
    )
    p.add_argument("--seed", type=int, default=0, help="layout seed (default: 0)")
    p.add_argument("--radius", type=float, default=DEFAULT_RADIUS, help="coverage radius")
    p.add_argument("--world", type=float, default=DEFAULT_WORLD, help="map width in world units")
    p.add_argument(
        "--algo",
        choices=sorted(_COLORS),
        default="greedy",
        help="which solver's aps to draw (default: greedy)",
    )
    p.add_argument(
        "--exact-limit-ms",
        type=float,
        default=None,
        help="time budget for --algo exact; the run is labelled unproven if it stops early",
    )
    p.add_argument(
        "-o",
        "--out",
        default=None,
        help="output PNG path (default: {algo}-n{n}k{k}seed{seed}r{radius}.png)",
    )
    p.add_argument(
        "--gif",
        nargs="?",
        const=True,
        default=None,
        metavar="PATH",
        help="animated GIF of the search (default path: same stem as --out, .gif)",
    )
    p.add_argument(
        "--gif-step-ms",
        type=int,
        default=3000,
        help="how long each GIF frame is shown (default: 3000)",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # Half the clients by default: enough candidate positions to be interesting
    # without making the exhaustive search hopeless.
    locations = args.n // 2 if args.m is None else args.m
    if locations < args.k:
        print(
            f"error: m ({locations}) must be at least k ({args.k}): "
            f"cannot place {args.k} APs in {locations} candidate locations",
            file=sys.stderr,
        )
        return 2
    inst = generate_instance(
        n=args.n,
        k=args.k,
        seed=args.seed,
        aps=locations,
        radius=args.radius,
        world=args.world,
    )

    if inst.universe_size == 0:
        print("no client is within reach of any candidate ap", file=sys.stderr)
        return 1

    greedy = greedy_solve(inst)
    local, local_covered, swaps = local_search_steps(inst)
    note = ""
    frames: list[tuple[Plan, int | None, str]] = []
    if args.algo == "greedy":
        plan = Plan("Greedy", greedy.chosen, greedy.covered, _COLORS["greedy"])
        frames = _greedy_frames(inst, greedy, plan)
    elif args.algo == "local":
        plan = Plan("Greedy + local search", local, local_covered, _COLORS["local"])
        frames = _local_frames(inst, greedy, swaps, plan)
    else:
        hits: list[dict] = []
        hook = None
        if args.gif:
            def hook(index: int, total: int, picked: list[int], covered: int) -> None:
                hits.append(
                    {"index": index, "total": total, "chosen": list(picked), "covered": covered}
                )
        exact = exact_solve(inst, time_limit_ms=args.exact_limit_ms, on_improvement=hook)
        plan = Plan("Exact", exact.chosen, exact.covered, _COLORS["exact"])
        note = exact.label
        frames = _exact_frames(inst, exact, hits, plan)

    stem = f"{args.algo}-n{args.n}k{args.k}seed{args.seed}r{args.radius:g}"
    png_path = args.out or f"{stem}.png"
    if args.gif is True:
        # Share the PNG's stem so `-o foo.png --gif` pairs foo.png with foo.gif.
        base = png_path[:-4] if png_path.lower().endswith(".png") else png_path
        gif_path = f"{base}.gif"
    else:
        gif_path = args.gif

    render_png(inst, plan, png_path, caption=note)
    print(f"{plan.label}: {plan.covered}/{inst.universe_size} clients  APs {plan.chosen}")
    print(f"wrote {png_path}")

    if gif_path:
        render_gif(inst, frames, gif_path, duration_ms=args.gif_step_ms)
        print(f"wrote {gif_path} ({len(frames)} frames)")
    return 0


def _greedy_frames(inst, greedy, plan: Plan) -> list[tuple[Plan, int | None, str]]:
    """One frame per greedy step: the APs chosen so far, with the newest ringed."""
    frames: list[tuple[Plan, int | None, str]] = []
    so_far: list[int] = []
    for i, step in enumerate(greedy.steps, start=1):
        so_far.append(step.ap)
        covered = coverage_of(inst, so_far)
        title = f"Greedy step {i} of {len(greedy.steps)}: AP {step.ap}, +{step.gain} clients → {covered} covered"
        frames.append((Plan(plan.label, list(so_far), covered, plan.color), step.ap, title))
    if not frames:
        frames.append((plan, None, plan.label))
    return frames


def _local_frames(inst, greedy, swaps: list[dict], plan: Plan) -> list[tuple[Plan, int | None, str]]:
    """Starts on greedy's solution, then one frame per accepted 1-swap."""
    if not swaps:
        title = f"Greedy + local search: no swap improved on greedy's {greedy.covered}"
        return [(plan, None, title)]
    frames: list[tuple[Plan, int | None, str]] = [
        (
            Plan(plan.label, list(greedy.chosen), greedy.covered, plan.color),
            None,
            f"Starting point: {greedy.covered} covered (by initial greedy solution)",
        )
    ]
    current = list(greedy.chosen)
    for i, swap in enumerate(swaps, start=1):
        current = [s for s in current if s != swap["out"]] + [swap["in"]]
        title = (
            f"Local search swap {i} of {len(swaps)}: AP {swap['out']} → {swap['in']}, "
            f"{swap['before']} → {swap['after']} covered"
        )
        frames.append((Plan(plan.label, list(current), swap["after"], plan.color), swap["in"], title))
    return frames


def _exact_frames(inst, exact, hits: list[dict], plan: Plan) -> list[tuple[Plan, int | None, str]]:
    """One frame per improving subset, starting from no APs chosen.

    If the optimum was found before the last subset, a closing frame restates it with the
    running subset counter, so the gif does not end on a stale intermediate answer.
    """
    frames: list[tuple[Plan, int | None, str]] = [
        (Plan(plan.label, [], 0, plan.color), None, f"No APs chosen, 0 covered (0/{exact.work} subsets)")
    ]
    for hit in hits:
        n = len(hit["chosen"])
        title = (
            f"Exact search: {hit['index']}/{hit['total']} subsets"
            f"  ·  new best {hit['covered']} covered with {n} AP{'s' if n != 1 else ''}"
        )
        frames.append((Plan(plan.label, hit["chosen"], hit["covered"], plan.color), None, title))
    last = hits[-1]["index"] if hits else 0
    if not exact.complete:
        title = (
            f"Stopped after {exact.evaluated}/{exact.work} subsets"
            f"  ·  best found {exact.covered} covered, not proven"
        )
    elif last < exact.work:
        title = (
            f"Finished: checked all {exact.work} subsets"
            f"  ·  optimum {exact.covered} covered, found at subset {last}"
        )
    else:
        title = f"Finished: checked all {exact.work} subsets  ·  optimum {exact.covered} covered"
    frames.append((Plan(plan.label, list(exact.chosen), exact.covered, plan.color), None, title))
    return frames


if __name__ == "__main__":
    raise SystemExit(main())
