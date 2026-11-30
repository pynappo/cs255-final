"""Layout generation and encoding into a maximum-k-coverage instance.

Clients and candidate sites are placed on independent jittered lattices, then encoded
so that every client reachable from some site is numbered densely for the solvers.
"""

from __future__ import annotations

import math

import random

from .types import CandidateSite, Instance

DEFAULT_WORLD = 1000.0
DEFAULT_RADIUS = 125.0
#: Xor'd into the layout seed so candidates get a lattice independent of the clients'.
SECOND_SEED = 0x5BD1E995


def jittered_lattice(size: int, world: float, seed: int) -> tuple[list[float], list[float]]:
    """One point per cell of a ceil(sqrt(size)) lattice, jittered inside its cell."""
    rng = random.Random(seed)
    cells = math.ceil(math.sqrt(size))
    step = world / cells
    xs = [0.0] * size
    ys = [0.0] * size
    for i in range(size):
        xs[i] = (i % cells) * step + rng.random() * step
        ys[i] = (i // cells) * step + rng.random() * step
    return xs, ys


def generate_instance(
    n: int,
    k: int,
    seed: int,
    sites: int | None = None,
    radius: float = DEFAULT_RADIUS,
    world: float = DEFAULT_WORLD,
) -> Instance:
    """Produces a Wi-Fi layout and encodes it as a maximum-k-coverage instance.

    `n` is the client count and `sites` the candidate count (defaults to `n`).
    """
    client_count = max(1, int(n))
    site_count = max(1, int(n if sites is None else sites))
    clients_x, clients_y = jittered_lattice(client_count, world, seed)
    cand_x, cand_y = jittered_lattice(site_count, world, seed ^ SECOND_SEED)

    r2 = radius * radius
    served = [False] * client_count
    candidates: list[CandidateSite] = []
    for s in range(site_count):
        ids: list[int] = []
        cx, cy = cand_x[s], cand_y[s]
        for c in range(client_count):
            dx = clients_x[c] - cx
            dy = clients_y[c] - cy
            if dx * dx + dy * dy <= r2:
                ids.append(c)
                served[c] = True
        candidates.append(CandidateSite(s, cx, cy, ids))

    return encode_instance(
        seed=seed,
        k=min(max(1, int(k)), site_count),
        clients_x=clients_x,
        clients_y=clients_y,
        candidates=candidates,
        served=served,
        radius=radius,
        world=world,
    )


def compact_universe(served: list[bool], ids: list[int], candidates: list[CandidateSite]):
    """Dense ids for clients served by `ids`; positions[client] is -1 when unserved."""
    positions = [-1] * len(served)
    size = 0
    for sid in ids:
        for c in candidates[sid].clients:
            if positions[c] < 0:
                positions[c] = size
                size += 1
    return positions, size


def encode_instance(
    *,
    seed: int,
    k: int,
    clients_x: list[float],
    clients_y: list[float],
    candidates: list[CandidateSite],
    served: list[bool],
    radius: float,
    world: float = DEFAULT_WORLD,
) -> Instance:
    """Compacts clients to the universe reachable from non-empty sites and builds CSR rows."""
    client_count = len(clients_x)
    site_count = len(candidates)
    # Sites that serve nobody are never worth choosing; keep their ids so sites[id] still
    # lines up with `candidates`.
    non_empty = [s.id for s in candidates if s.clients]
    positions, universe = compact_universe(served, non_empty, candidates)
    remap_x = [0.0] * universe
    remap_y = [0.0] * universe
    for c in range(client_count):
        p = positions[c]
        if p >= 0:
            remap_x[p] = clients_x[c]
            remap_y[p] = clients_y[c]

    sizes = {sid: len(candidates[sid].clients) for sid in non_empty}
    sites = [
        CandidateSite(
            s.id,
            s.x,
            s.y,
            sorted(positions[c] for c in s.clients) if sizes.get(s.id, 0) > 0 else [],
        )
        for s in candidates
    ]

    offset = [0] * (len(non_empty) + 1)
    for i, sid in enumerate(non_empty):
        offset[i + 1] = offset[i] + len(sites[sid].clients)
    sites_sorted = [0] * offset[-1]
    for i, sid in enumerate(non_empty):
        sites_sorted[offset[i] : offset[i] + len(sites[sid].clients)] = sites[sid].clients

    kk = min(k, max(1, site_count))
    inst = Instance(
        seed=seed,
        n=site_count,
        k=kk,
        radius=radius,
        world=world,
        universe_size=universe,
        clients_x=remap_x,
        clients_y=remap_y,
        sites=sites,
        sites_sorted=sites_sorted,
        offset=offset,
        non_empty=non_empty,
    )
    inst.needs_more_than_k = greedy_facility_count(offset, sites_sorted, kk) < 0
    inst.budget = coverage_budget(inst)
    inst.lower_bound = min(inst.budget[kk], lower_bound_coverage(inst))
    return inst


def greedy_facility_count(offset: list[int], sites_sorted: list[int], k: int) -> int:
    """Sites greedy needs for full coverage, or -1 if k are not enough."""
    universe = offset[-1] if offset else 0
    covered = bytearray(universe)
    covered_count = 0
    used = 0
    rows = len(offset) - 1
    # ids in `sites_sorted` are dense client ids; they index the bit array directly.
    while covered_count < universe and used <= k:
        best = -1
        best_gain = 0
        for s in range(rows):
            gain = 0
            for p in range(offset[s], offset[s + 1]):
                b = sites_sorted[p]
                if not covered[b >> 3] & (1 << (b & 7)):
                    gain += 1
            if gain > best_gain:
                best_gain = gain
                best = s
        if best < 0:
            return -1
        for p in range(offset[best], offset[best + 1]):
            b = sites_sorted[p]
            covered[b >> 3] |= 1 << (b & 7)
        covered_count += best_gain
        used += 1
    return used if covered_count >= universe else -1


def coverage_budget(inst: Instance) -> list[int]:
    """Upper bound per budget t: each client takes min(1, t / sites in range)."""
    radius_sq = inst.radius * inst.radius
    budget = [0] * (inst.k + 1)
    sx = [0.0] * len(inst.sites)
    sy = [0.0] * len(inst.sites)
    for s in inst.sites:
        sx[s.id] = s.x
        sy[s.id] = s.y
    for c in range(inst.universe_size):
        in_range = 0
        for s in range(len(sx)):
            dx = inst.clients_x[c] - sx[s]
            dy = inst.clients_y[c] - sy[s]
            if dx * dx + dy * dy <= radius_sq:
                in_range += 1
        for t in range(1, inst.k + 1):
            budget[t] += min(1.0, t / max(1, in_range))
    for t in range(1, inst.k + 1):
        budget[t] = min(inst.universe_size, math.floor(budget[t] + 1e-9))
        budget[t] = max(budget[t], budget[t - 1])
    return budget


def lower_bound_coverage(inst: Instance) -> int:
    """The best single site is a guaranteed floor on the optimum."""
    if inst.universe_size == 0:
        return 0
    best = max((len(s.clients) for s in inst.sites), default=0)
    return min(best, inst.universe_size)
