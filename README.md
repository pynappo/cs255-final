# Wi-Fi maximum k-coverage

Generates a Wi-Fi layout of clients and candidate access-point (AP) locations, picks the K APs
that serve the most clients, and writes a PNG with each chosen AP's coverage disc,
numbered APs, and the covered-client count.

## Setup

```sh
uv sync --extra dev
```

## Usage

```sh
uv run wifi -n N -k K [options] -o out.png
```

| Option | Meaning |
| --- | --- |
| `-n, --n` | number of clients (required) |
| `-k, --k` | number of APs to place (required) |
| `-m, --m` | candidate AP locations to choose from (default: `n`; must be >= `k`) |
| `--seed` | layout seed (default: `0`) |
| `--radius` | coverage radius in world units (default: `125`) |
| `--world` | map width in world units (default: `1000`) |
| `--algo` | `greedy` (default), `local`, or `exact` |
| `--exact-limit-ms` | time budget for `--algo exact`; stops early and labels the run unproven |
| `-o, --out` | output PNG path (default: `<algo>-n<n>k<k>seed<seed>r<radius>.png`) |
| `--gif [PATH]` | also write an animated GIF; without PATH it takes the PNG's stem |
| `--gif-step-ms` | how long each GIF frame is shown (default: `5000`, i.e. 5 s) |

## Examples

Outputs below are what these commands actually print.

Greedy on a default-radius layout:

```sh
uv run wifi -n 70 -k 3 --seed 4 --radius 220 -o greedy.png
# Greedy: 40/70 clients  APs [50, 11, 56]
```

Greedy plus one-swap local search, which beats plain greedy here:

```sh
uv run wifi -n 80 -k 4 --seed 20 --radius 270 --algo local -o local.png
# Greedy + local search: 66/80 clients  APs [13, 28, 52, 66]
```

Exact search on the layout where greedy also happens to be optimal:

```sh
uv run wifi -n 100 -k 3 --seed 4 --radius 240 --algo exact -o exact.png
# Exact: 56/100 clients  APs [24, 58, 73]
```

A tiny layout solved to proven optimality:

```sh
uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo exact -o tiny.png
# Exact: 15/24 clients  APs [0, 9, 13, 16]
```

More candidate AP locations than clients, so the budget runs out before the map does:

```sh
uv run wifi -n 37 -k 5 --seed 99 --radius 300 -m 80 -o dense.png
# Greedy: 36/37 clients  APs [30, 25, 36, 42, 1]
```

Bound an exact run that would take minutes, and read the label it prints:

```sh
uv run wifi -n 200 -k 6 --seed 4 --algo exact --exact-limit-ms 500 -o partial.png
# Exact: 45/200 clients  APs [0, 1, 2, 5, 111, 130]
# caption: stopped after 126,976 of 85,010,294,791 subsets — best found, not proven
```

Different map size, for a layout in a denser world:

```sh
uv run wifi -n 120 -k 6 --seed 123 --radius 175 --world 500 -o small-world.png
# Greedy: 120/120 clients  APs [49, 79, 96, 13, 9]
```

Without `-o`, the image is written to `coverage.png`:

```sh
uv run wifi -n 50 -k 3
# Greedy: 13/50 clients  APs [13, 9, 19]
```

## Animating the search

Add `--gif NAME.gif` to any command to animate it. Without `--gif`, the PNG is named
`<algo>-n<n>k<k>seed<seed>r<radius>.png`; without `-o`, the GIF shares that stem.

```sh
uv run wifi -n 28 -k 3 --seed 13 --radius 300 --algo local --gif local.gif -o local.png
# Greedy + local search: 27/28 clients  APs [1, 10, 25]
# wrote local.png
# wrote local.gif (3 frames)

uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo greedy --gif greedy.gif -o greedy.png
# Greedy: 15/24 clients  APs [16, 9, 0, 13]
# wrote greedy.png
# wrote greedy.gif (4 frames)

uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo exact --gif exact.gif -o exact.png
# Exact: 15/24 clients  APs [0, 9, 13, 16]
# wrote exact.png
# wrote exact.gif (12 frames)
```

- Greedy adds a frame per pick; the newest AP is ringed.
- Local search starts on greedy's answer, then adds a frame per accepted 1-swap.
- Exact search starts with no APs chosen, adds a frame per subset that improves the
  best so far (captioned with its position, e.g. `Exact search: 1355/12951 subsets`),
  and closes with a frame confirming the enumeration finished. A run cut short by
  `--exact-limit-ms` ends on an "unproven" frame instead.

## Algorithm comparison

| Problem | Coverage | | | Runtime (ms) | Improvement | |
| --- | --- | --- | --- | --- | --- | --- |
| `-n 28 -k 4 --seed 7 --radius 300` | greedy **25** | local **26** | exact **28** | greedy 0.08 / local 0.81 / exact 63.4 | +4.0% | +7.7% |
| `-n 32 -k 3 --seed 51 --radius 250` | greedy **18** | local **19** | exact **21** | greedy 0.06 / local 0.30 / exact 10.1 | +5.6% | +10.5% |
| `-n 28 -k 3 --seed 13 --radius 300` | greedy **23** | local **27** | exact **27** | greedy 0.06 / local 0.43 / exact 8.5 | +17.4% | +0.0% |
| `-n 24 -k 4 --seed 4 --radius 200` | greedy **15** | local **15** | exact **15** | greedy 0.05 / local 0.26 / exact 18.2 | +0.0% | +0.0% |
| `-n 100 -k 3 --seed 4 --radius 240` | greedy **56** | local **56** | exact **56** | greedy 0.35 / local 2.45 / exact 705.1 | +0.0% | +0.0% |

"Improvement" columns are greedy → greedy + local and greedy + local → exact, both based
on clients covered. Every command takes `uv run wifi <parameters> --algo greedy|local|exact`.

| Exact-search cost | | |
| --- | --- | --- |
| `-n 28 -k 4 --seed 7 --radius 300` | 24,158 subsets | 63.4 ms |
| `-n 32 -k 3 --seed 51 --radius 250` | 5,489 subsets | 10.1 ms |
| `-n 28 -k 3 --seed 13 --radius 300` | 3,683 subsets | 8.5 ms |
| `-n 24 -k 4 --seed 4 --radius 200` | 12,951 subsets | 18.2 ms |
| `-n 100 -k 3 --seed 4 --radius 240` | 166,751 subsets | 705.1 ms |

Exact search enumerates every k-subset, so its cost grows with C(m, k); the heuristics
are near-linear in the number of AP locations. On `-n 200 -k 6` that enumeration is 85 billion
subsets, which is why `--exact-limit-ms` exists.

## Runtime comparison

`uv run python demo/bench.py` regenerates this. Layouts use `--seed 4`; exact search is
capped at 3 s per row, so `> 3000` means it did not finish. Timings are the fastest of
five runs on one machine.

Baseline is `n = 200, k = 5, m = 200`; each table moves one axis.

Clients (k = m = 200):

| n | k | m | clients | greedy (ms) | +local (ms) | exact (ms) | exact subsets |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 50 | 5 | 200 | 50 | 0.32 | 5.76 | > 3000 | 1.86e+09 |
| 100 | 5 | 200 | 98 | 0.38 | 6.22 | > 3000 | 2.60e+09 |
| 200 | 5 | 200 | 200 | 0.71 | 9.47 | > 3000 | 2.60e+09 |
| 400 | 5 | 200 | 389 | 1.16 | 13.08 | > 3000 | 2.60e+09 |
| 800 | 5 | 200 | 798 | 2.29 | 22.77 | > 3000 | 2.60e+09 |

Budget k (n = m = 200):

| n | k | m | clients | greedy (ms) | +local (ms) | exact (ms) | exact subsets |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 200 | 2 | 200 | 200 | 0.27 | 2.19 | 42 | 20,101 |
| 200 | 3 | 200 | 200 | 0.41 | 4.06 | > 3000 | 1,333,501 |
| 200 | 5 | 200 | 200 | 0.71 | 9.47 | > 3000 | 2.60e+09 |
| 200 | 8 | 200 | 200 | 1.13 | 20.25 | > 3000 | 5.75e+13 |
| 200 | 12 | 200 | 200 | 1.73 | 39.23 | > 3000 | 9.01e+15 |

Candidate AP locations m (n = 200, k = 5):

| n | k | m | clients | greedy (ms) | +local (ms) | exact (ms) | exact subsets |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 200 | 5 | 20 | 156 | 0.07 | 0.49 | 67 | 21,700 |
| 200 | 5 | 50 | 188 | 0.17 | 1.58 | > 3000 | 2,369,936 |
| 200 | 5 | 100 | 200 | 0.31 | 3.40 | > 3000 | 64,593,561 |
| 200 | 5 | 200 | 200 | 0.71 | 9.47 | > 3000 | 2.60e+09 |
| 200 | 5 | 400 | 200 | 1.26 | 24.49 | > 3000 | 7.62e+10 |

Exact search enumerates C(reachable APs, k) subsets, so k dominates: going from k = 2 to
k = 3 turns 20 thousand subsets into 1.3 million, and k = 12 is 9e15. The heuristics grow
far more gently, and local search's cost tracks the number of swaps it takes rather than
the search space. Raising m beyond n keeps the heuristics linear (more candidates to scan)
while adding nothing to the client universe, and once every client is reachable the extra
locations only add candidate pairs for the local search to try.

Two rows are worth reading together: `m = 200` and `m = 400` both hold coverage at 200
clients, but m = 400 costs local search 3x more for slightly worse coverage, because denser
candidate spacing puts more sites in contention.

## Demos: where the heuristics lose

`demo/` holds layouts that separate greedy, local search and exact search.

```sh
bash demo/run_demos.sh          # renders every case to demo/out/
uv run python demo/find_cases.py  # re-searches and rewrites demo/cases.json
```

| Case | Result | Shows |
| --- | --- | --- |
| `n=28 k=3 seed=13 r=300` | greedy 23 → local 27 = exact 27 | local search fixes greedy's choice outright |
| `n=40 k=4 seed=27 r=250` | greedy 32 → local 33 → **exact 36** | both heuristics miss a 3-client gain |
| `n=52 k=3 seed=47 r=300` | greedy 41 → local 43 → **exact 47** | both heuristics miss a 4-client gain |

Each case is small enough for the exhaustive search to finish, so the exact number is a
proven optimum rather than a budget-limited best. `tests/test_wifi.py` re-runs every case
in `demo/cases.json` and asserts the three numbers.

## Tests

```sh
uv run pytest
```
