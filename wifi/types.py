"""Instance and result types for the k-coverage solvers."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CandidateSite:
    """A candidate access-point site and the dense client ids it serves."""

    id: int
    x: float
    y: float
    clients: list[int]


@dataclass
class Instance:
    seed: int
    #: Number of candidate sites (``len(sites)``); solvers index by this.
    n: int
    k: int
    radius: float
    world: float
    #: Clients reachable from at least one candidate site.
    universe_size: int
    clients_x: list[float]
    clients_y: list[float]
    sites: list[CandidateSite]
    #: Client ids grouped by site, in ``non_empty`` order (CSR rows).
    sites_sorted: list[int]
    #: offset[i]..offset[i+1] is row i of ``sites_sorted``.
    offset: list[int]
    #: Site ids that serve at least one client, in id order (CSR row order).
    non_empty: list[int]
    #: When a site serves no reachable client its row is empty.
    budget: list[int] = field(default_factory=list)
    #: True if no set of <= k sites can serve every reachable client.
    needs_more_than_k: bool = False
    #: Lower bound on the optimum.
    lower_bound: int = 0


@dataclass
class GreedyStep:
    site: int
    gain: int
    remaining_before: int
    tied: int


@dataclass
class GreedyResult:
    chosen: list[int]
    steps: list[GreedyStep]
    covered: int


@dataclass
class ExactResult:
    chosen: list[int]
    covered: int
    evaluated: int
    work: int
    #: False when the scan stopped early (time limit); the result is then unproven.
    complete: bool
    timed_out: bool
    elapsed_ms: float

    @property
    def label(self) -> str:
        if self.complete:
            return "optimal"
        return (
            f"stopped after {self.evaluated:,} of {self.work:,} subsets"
            " — best found, not proven"
        )
