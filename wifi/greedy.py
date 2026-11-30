"""Greedy and local-search heuristics for maximum k-coverage."""

from __future__ import annotations

from .types import GreedyResult, GreedyStep, Instance


class CoverageSet:
    """Bitmask over client ids, used to make coverage checks O(clients)."""

    __slots__ = ("bits", "count", "words")

    def __init__(self, bits: int):
        self.bits = bits
        self.count = 0
        self.words = [0] * ((bits + 31) >> 5)

    def gain_range(self, data: list[int], start: int, end: int) -> int:
        """How many clients in [start, end) are still uncovered."""
        gain = 0
        words = self.words
        for p in range(start, end):
            b = data[p]
            if not words[b >> 5] & (1 << (b & 31)):
                gain += 1
        return gain

    def add_range(self, data: list[int], start: int, end: int) -> int:
        gain = 0
        words = self.words
        for p in range(start, end):
            b = data[p]
            w = b >> 5
            bit = 1 << (b & 31)
            if not words[w] & bit:
                words[w] |= bit
                gain += 1
        self.count += gain
        return gain


def coverage_of(inst: Instance, chosen) -> int:
    """Clients covered by a set of site ids."""
    row_of = [-1] * inst.n
    for i, sid in enumerate(inst.non_empty):
        row_of[sid] = i
    cov = CoverageSet(inst.universe_size)
    for sid in chosen:
        row = row_of[sid]
        if row >= 0:
            cov.add_range(inst.sites_sorted, inst.offset[row], inst.offset[row + 1])
    return cov.count


def greedy_solve(inst: Instance, k: int | None = None) -> GreedyResult:
    """Repeatedly add the site serving the most still-uncovered clients.

    Matches the 1 - (1 - 1/k)^k >= 1 - 1/e guarantee and is optimal when k = 1.
    """
    k = inst.k if k is None else k
    cov = CoverageSet(inst.universe_size)
    rows = len(inst.offset) - 1
    chosen: list[int] = []
    steps: list[GreedyStep] = []
    for _ in range(k):
        best = -1
        best_gain = 0
        tied = 0
        for s in range(rows):
            if inst.non_empty[s] in chosen:
                continue
            gain = cov.gain_range(inst.sites_sorted, inst.offset[s], inst.offset[s + 1])
            if gain > best_gain:
                best_gain, best, tied = gain, s, 1
            elif gain == best_gain and gain > 0:
                tied += 1
        if best < 0 or best_gain == 0:
            break
        remaining_before = inst.universe_size - coverage_of(inst, chosen)
        cov.add_range(inst.sites_sorted, inst.offset[best], inst.offset[best + 1])
        sid = inst.non_empty[best]
        chosen.append(sid)
        steps.append(GreedyStep(sid, best_gain, remaining_before, tied))
    return GreedyResult(chosen, steps, coverage_of(inst, chosen))


def local_search_solve(
    inst: Instance, k: int | None = None, start_from: list[int] | None = None
) -> tuple[list[int], int]:
    """First-improvement 1-swap search from greedy; returns (site ids, covered)."""
    chosen, covered, _ = local_search_steps(inst, k, start_from)
    return chosen, covered


def local_search_steps(
    inst: Instance, k: int | None = None, start_from: list[int] | None = None
) -> tuple[list[int], int, list[dict]]:
    """Same search, also returning every swap it made so a caller can replay it.

    Each entry is ``{"out": site id dropped, "in": site id added, "before"/"after":
    covered counts}``. The starting selection is greedy's, so replaying means starting
    from ``greedy_solve(inst, k).chosen`` and applying each swap in order.
    """
    k = inst.k if k is None else k
    start = greedy_solve(inst, k).chosen if start_from is None else start_from
    selected = set(start[:k])
    covered = coverage_of(inst, selected)
    rows = len(inst.offset) - 1
    swaps: list[dict] = []
    improved = True
    rounds = 0
    while improved and rounds < 50:
        improved = False
        rounds += 1
        for out in sorted(selected):
            for cand in range(rows):
                in_id = inst.non_empty[cand]
                if in_id in selected:
                    continue
                trial = [s for s in selected if s != out]
                trial.append(in_id)
                value = coverage_of(inst, trial)
                if value > covered:
                    swaps.append({"out": out, "in": in_id, "before": covered, "after": value})
                    selected = set(trial)
                    covered = value
                    improved = True
                    break
            if improved:
                break
    chosen = [s for s in inst.non_empty if s in selected]
    return chosen, covered, swaps
