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
| `--gif-step-ms` | how long each GIF frame is shown (default: `3000`, i.e. 3 s) |

## Animating the search

Add `--gif NAME.gif` to any command to animate it. Without `--gif`, the PNG is named
`<algo>-n<n>k<k>seed<seed>r<radius>.png`; without `-o`, the GIF shares that stem.

```sh
uv run wifi -n 24 -k 4 --seed 49 --radius 300 --algo local --gif local.gif -o local.png
# Greedy + local search: 24/24 clients  APs [2, 4, 17, 19]
# wrote local.png
# wrote local.gif (3 frames)

uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo greedy --gif greedy.gif -o greedy.png
# Greedy: 15/23 clients  APs [11, 6, 0, 13]
# wrote greedy.png
# wrote greedy.gif (4 frames)

uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo exact --gif exact.gif -o exact.png
# Exact: 15/23 clients  APs [0, 6, 11, 13]
# wrote exact.png
# wrote exact.gif (11 frames)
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
| `-n 48 -k 3 --seed 59 --radius 300` | greedy **33** | local **35** | exact **39** | 0.10 / 1.15 / 49.9 | +6.1% | +11.4% |
| `-n 44 -k 4 --seed 41 --radius 300` | greedy **37** | local **38** | exact **42** | 0.11 / 1.34 / 455.2 | +2.7% | +10.5% |
| `-n 24 -k 4 --seed 49 --radius 300` | greedy **20** | local **24** | exact **24** | 0.04 / 0.62 / 23.1 | +20.0% | +0.0% |
| `-n 28 -k 4 --seed 7 --radius 300` | greedy **24** | local **26** | exact **26** | 0.05 / 0.53 / 47.5 | +8.3% | +0.0% |
| `-n 100 -k 3 --seed 4 --radius 240` | greedy **56** | local **56** | exact **56** | 0.29 / 2.05 / 627.6 | +0.0% | +0.0% |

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

Measured costs as n, k and m change, plus what dominates each solver: see
[`bench/runtime.md`](bench/runtime.md). Regenerate with `uv run python demo/bench.py`.

## Demos: where the heuristics lose

`demo/` holds layouts that separate greedy, local search and exact search.

```sh
bash demo/run_demos.sh          # renders every case to demo/out/
uv run python demo/find_cases.py  # re-searches and rewrites demo/cases.json
```

| Case | Result | Shows |
| --- | --- | --- |
| `n=24 k=4 seed=49 r=300` | greedy 20 → local 24 = exact 24 | local search fixes greedy's choice outright |
| `n=44 k=4 seed=41 r=300` | greedy 37 → local 38 → **exact 42** | both heuristics miss a 4-client gain |
| `n=48 k=3 seed=59 r=300` | greedy 33 → local 35 → **exact 39** | both heuristics miss a 4-client gain |

Each case is small enough for the exhaustive search to finish. `tests/test_wifi.py` re-runs every case in
`demo/cases.json` and asserts the three numbers.

## Tests

```sh
uv run pytest
```
