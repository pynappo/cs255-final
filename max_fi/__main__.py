"""CLI: generate (or load) a Wi-Fi layout, solve it, and write a PNG.

    python -m max_fi --n 70 --k 3 --seed 4 --radius 220 --algo greedy -o out.png
    python -m max_fi --layout plan.json --algo local --save plan.solved.json -o out.png
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass

from .exact import exact_solve
from .generate import DEFAULT_RADIUS, DEFAULT_WORLD, generate_instance
from .greedy import coverage_of, greedy_solve, local_search_steps
from .layout import Layout, LayoutError
from .render import Plan, render_gif, render_png
from .types import Instance

_COLORS = {
    "greedy": (64, 196, 255),
    "local": (255, 186, 73),
    "exact": (120, 230, 140),
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="max-fi",
        description=(
            "Maximum-coverage AP placement for a generated layout, or for the hand-placed "
            "one in a JSON layout file (see --layout)."
        ),
    )
    src = p.add_argument_group("layout")
    src.add_argument(
        "--layout",
        metavar="PATH",
        default=None,
        help="solve the clients and candidate APs in this JSON layout instead of generating one",
    )
    src.add_argument("-n", "--n", type=int, default=None, help="number of clients (needed without --layout)")
    src.add_argument("-k", "--k", type=int, default=None, help="number of APs to place (needed without --layout)")
    src.add_argument(
        "-m",
        "--m",
        type=int,
        default=None,
        help="candidate AP locations to choose from (default: n)",
    )
    src.add_argument("--seed", type=int, default=None, help="layout seed (default: 0)")
    src.add_argument(
        "--radius",
        type=float,
        default=None,
        help=f"coverage radius (default: {DEFAULT_RADIUS:g}, or the layout's own)",
    )
    src.add_argument(
        "--world",
        type=float,
        default=None,
        help=f"map width in world units (default: {DEFAULT_WORLD:g}, or the layout's own)",
    )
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
    p.add_argument(
        "--save",
        metavar="PATH",
        default=None,
        help="write the layout as JSON after solving (the choice is printed, not saved)",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    s = _setup(args)
    if isinstance(s, int):
        return s
    inst, stem = s.inst, s.stem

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

    png_path = args.out or f"{stem}.png"
    if args.gif is True:
        # Share the PNG's stem so `-o foo.png --gif` pairs foo.png with foo.gif.
        base = png_path[:-4] if png_path.lower().endswith(".png") else png_path
        gif_path = f"{base}.gif"
    else:
        gif_path = args.gif

    background = s.layout.background.path if s.layout and s.layout.background else None
    render_png(inst, plan, png_path, caption=note, background=background)
    print(f"{plan.label}: {plan.covered}/{inst.universe_size} clients  APs {plan.chosen}")
    print(f"wrote {png_path}")

    if gif_path:
        render_gif(inst, frames, gif_path, duration_ms=args.gif_step_ms, background=background)
        print(f"wrote {gif_path} ({len(frames)} frames)")

    if args.save:
        _saved_layout(s).save(args.save)
        print(f"wrote {args.save}")
    return 0


@dataclass
class _Setup:
    """The instance to solve, its output-name stem, and the layout it came from."""

    inst: Instance
    stem: str
    layout: Layout | None


def _setup(args: argparse.Namespace) -> _Setup | int:
    """Builds the instance from --layout or from the generator; an int is an exit code."""
    if args.layout is None:
        return _generate(args)
    return _from_layout(args)


def _generate(args: argparse.Namespace) -> _Setup | int:
    if args.n is None or args.k is None:
        print("error: -n and -k are required unless --layout is given", file=sys.stderr)
        return 2
    radius = DEFAULT_RADIUS if args.radius is None else args.radius
    world = DEFAULT_WORLD if args.world is None else args.world
    seed = 0 if args.seed is None else args.seed
    # One candidate per client by default: enough positions to be interesting without
    # making the exhaustive search hopeless.
    locations = args.n if args.m is None else args.m
    if locations < args.k:
        print(
            f"error: m ({locations}) must be at least k ({args.k}): "
            f"cannot place {args.k} APs in {locations} candidate locations",
            file=sys.stderr,
        )
        return 2
    inst = generate_instance(
        n=args.n, k=args.k, seed=seed, aps=locations, radius=radius, world=world
    )
    if inst.universe_size == 0:
        print("no client is within reach of any candidate ap", file=sys.stderr)
        return 1
    return _Setup(inst, f"{args.algo}-n{args.n}k{args.k}seed{seed}r{radius:g}", None)


def _from_layout(args: argparse.Namespace) -> _Setup | int:
    """Loads --layout, letting explicit flags override its k, radius and world."""
    try:
        layout = Layout.load(args.layout)
    except LayoutError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    # An editor needs a k of, say, 3 before any AP is placed, so a k above the AP count
    # is not an error: the instance caps k at the number of candidates it has.
    k = max(1, layout.k if args.k is None else args.k)
    if not layout.clients or not layout.aps:
        # Nothing to solve: an empty canvas, or a map with no candidate APs.
        print("error: layout needs at least one client and one AP", file=sys.stderr)
        return 1
    radius = layout.radius if args.radius is None else args.radius
    world = layout.world if args.world is None else args.world
    layout = Layout(layout.clients, layout.aps, k, radius, world, layout.background)
    inst = layout.to_instance()
    if inst.universe_size == 0:
        print("no client is within reach of any candidate ap", file=sys.stderr)
        return 1
    stem = f"{args.algo}-layout-{_slug(_stem(args.layout))}k{k}r{radius:g}"
    return _Setup(inst, stem, layout)


def _saved_layout(s: _Setup) -> Layout:
    """The layout that produced `s`, so a save can be reopened and solved again."""
    if s.layout is not None:
        base = s.layout
    else:
        base = _layout_from_instance(s.inst)
    return Layout(
        clients=base.clients,
        aps=base.aps,
        k=s.inst.k,
        radius=s.inst.radius,
        world=s.inst.world,
        background=base.background,
    )


def _layout_from_instance(inst: Instance) -> Layout:
    """A layout holding every generated AP, so a saved file keeps the candidates."""
    return Layout(
        clients=list(zip(inst.clients_x, inst.clients_y)),
        aps=[(s.x, s.y) for s in inst.aps],
        k=inst.k,
        radius=inst.radius,
        world=inst.world,
    )


def _stem(path: str) -> str:
    """`path` without its directory or final extension."""
    return os.path.splitext(os.path.basename(path))[0]


def _slug(text: str) -> str:
    """Lowercase `text` with runs of non-alphanumerics collapsed to single dashes."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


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
