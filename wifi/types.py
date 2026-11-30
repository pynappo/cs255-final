"""Instance and result types for the k-coverage solvers."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AP:
    """A candidate access-point ap and the dense client ids it serves."""

    id: int
    x: float
    y: float
    clients: list[int]


@dataclass
class Instance:
    seed: int
    #: Number of candidate aps (``len(aps)``); solvers index by this.
    n: int
    k: int
    radius: float
    world: float
    #: Clients reachable from at least one candidate ap.
    universe_size: int
    clients_x: list[float]
    clients_y: list[float]
    aps: list[AP]
    #: Client ids grouped by ap, in ``non_empty`` order (CSR rows).
    aps_sorted: list[int]
    #: offset[i]..offset[i+1] is row i of ``aps_sorted``.
    offset: list[int]
    #: Site ids that serve at least one client, in id order (CSR row order).
    non_empty: list[int]
    #: When a ap serves no reachable client its row is empty.
    budget: list[int] = field(default_factory=list)
    #: True if no set of <= k aps can serve every reachable client.
    needs_more_than_k: bool = False
    #: Lower bound on the optimum.
    lower_bound: int = 0


@dataclass
class GreedyStep:
    ap: int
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
