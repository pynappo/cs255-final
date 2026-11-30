"""Exhaustive maximum coverage for small instances.

Never refuses a run for being large: a time limit bounds the scan, and a stopped run is
reported with `complete=False` so the caller can label it unproven.
"""

from __future__ import annotations

import time

from .greedy import CoverageSet, greedy_solve
from .types import ExactResult, Instance

#: Subsets scored between two clock reads; reading the clock per subset would dominate.
_CHECK_EVERY = 2048
_MAX_SAFE = 2**53


def combinations_up_to(n: int, k: int) -> int:
    """Number of subsets of size 0..k taken from n items."""
    total = 0
    c = 1
    for i in range(0, min(k, n) + 1):
        total += c
        if total > _MAX_SAFE / 4:
            return _MAX_SAFE
        c = (c * (n - i)) // (i + 1)
    return total


def exact_solve(
    inst: Instance,
    k: int | None = None,
    time_limit_ms: float | None = None,
    on_improvement=None,
) -> ExactResult:
    """Scores every k-subset of the non-empty sites and returns the best one.

    Subsets are scored with the heuristics' own coverage routine. If `time_limit_ms`
    elapses the scan stops and the best subset so far is returned with
    `complete=False` and `timed_out=True`.

    `on_improvement(index, total, chosen, covered)` is called for each subset that beats
    the best so far, where `index` is 1-based among scored subsets, so a caller can replay
    the search.
    """
    started = time.perf_counter()
    sites = list(inst.non_empty)
    num_sites = len(sites)
    target = max(1, min(inst.k if k is None else k, max(1, num_sites)))
    deadline = None if time_limit_ms is None else started + time_limit_ms / 1000.0
    row_of = {sid: i for i, sid in enumerate(sites)}

    picked: list[int] = []
    evaluated = 0
    best = -1
    best_set: list[int] = []
    stopped = False

    def score() -> int:
        cov = CoverageSet(inst.universe_size)
        for sid in picked:
            row = row_of[sid]
            cov.add_range(inst.sites_sorted, inst.offset[row], inst.offset[row + 1])
        return cov.count

    def visit(start: int) -> None:
        nonlocal evaluated, best, best_set, stopped
        if stopped:
            return
        if len(picked) == target:
            evaluated += 1
            if deadline is not None and evaluated % _CHECK_EVERY == 0 and time.perf_counter() >= deadline:
                stopped = True
                return
            value = score()
            if value > best:
                best, best_set = value, picked.copy()
                if on_improvement is not None:
                    on_improvement(evaluated, work_total, picked, value)
            return
        if num_sites - start < target - len(picked):
            return
        for i in range(start, num_sites):
            picked.append(sites[i])
            visit(i + 1)
            picked.pop()
            if stopped:
                return

    work = combinations_up_to(num_sites, target)
    # Bound before the scan so the improvement callback can report its position.
    work_total = work
    visit(0)

    if best < 0:
        fallback = greedy_solve(inst, target)
        best, best_set = fallback.covered, fallback.chosen

    return ExactResult(
        chosen=best_set,
        covered=best,
        evaluated=evaluated,
        work=work,
        complete=not stopped,
        timed_out=stopped,
        elapsed_ms=(time.perf_counter() - started) * 1000.0,
    )
