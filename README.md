# Wi-Fi maximum k-coverage

Generates a Wi-Fi layout of clients and candidate access-point sites, picks the K sites
that serve the most clients, and writes a PNG with each chosen site's coverage disc,
numbered sites, and the covered-client count.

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
| `-k, --k` | number of sites to place (required) |
| `--sites` | candidate sites to choose from (default: `n`) |
| `--seed` | layout seed (default: `0`) |
| `--radius` | coverage radius in world units (default: `125`) |
| `--world` | map width in world units (default: `1000`) |
| `--algo` | `greedy` (default), `local`, or `exact` |
| `--exact-limit-ms` | time budget for `--algo exact`; stops early and labels the run unproven |
| `-o, --out` | output PNG path (default: `coverage.png`) |
| `--gif` | also write an animated GIF of the search (greedy or local only) |
| `--gif-step-ms` | how long each GIF frame is shown (default: `900`) |

## Examples

Outputs below are what these commands actually print.

Greedy on a default-radius layout:

```sh
uv run wifi -n 70 -k 3 --seed 4 --radius 220 -o greedy.png
# Greedy: 40/70 clients  sites [50, 11, 56]
```

Greedy plus one-swap local search, which beats plain greedy here:

```sh
uv run wifi -n 80 -k 4 --seed 20 --radius 270 --algo local -o local.png
# Greedy + local search: 66/80 clients  sites [13, 28, 52, 66]
```

Exact search, which beats both heuristics by 3 clients:

```sh
uv run wifi -n 100 -k 3 --seed 4 --radius 240 --algo exact -o exact.png
# Exact: 56/100 clients  sites [24, 58, 73]
```

A tiny layout solved to proven optimality:

```sh
uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo exact -o tiny.png
# Exact: 15/24 clients  sites [0, 9, 13, 16]
```

More candidate sites than clients, so the budget runs out before the map does:

```sh
uv run wifi -n 37 -k 5 --seed 99 --radius 300 --sites 80 -o dense.png
# Greedy: 36/37 clients  sites [30, 25, 36, 42, 1]
```

Bound an exact run that would take minutes, and read the label it prints:

```sh
uv run wifi -n 200 -k 6 --seed 4 --algo exact --exact-limit-ms 500 -o partial.png
# Exact: 45/200 clients  sites [0, 1, 2, 5, 111, 130]
# caption: stopped after 126,976 of 85,010,294,791 subsets — best found, not proven
```

Different map size, for a layout in a denser world:

```sh
uv run wifi -n 120 -k 6 --seed 123 --radius 175 --world 500 -o small-world.png
# Greedy: 120/120 clients  sites [49, 79, 96, 13, 9]
```

Without `-o`, the image is written to `coverage.png`:

```sh
uv run wifi -n 50 -k 3
# Greedy: 13/50 clients  sites [13, 9, 19]
```

## Animating the search

Add `--gif NAME.gif` to any command to animate it:

```sh
uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo greedy --gif greedy.gif
# Greedy: 15/24 clients  sites [16, 9, 0, 13]
# wrote coverage.png
# wrote greedy.gif (4 frames)
```

`--gif` writes a frame for every step of the run: one per greedy pick, or one per
accepted 1-swap for local search. The site that changed on that step is ringed and the
caption reports the running total, so the GIF shows coverage growing.

```sh
uv run wifi -n 32 -k 3 --seed 51 --radius 250 --algo greedy --gif greedy.gif -o greedy.png
# Greedy: 18/32 clients  sites [13, 9, 10]
# wrote greedy.gif (3 frames)

uv run wifi -n 28 -k 3 --seed 13 --radius 300 --algo local --gif local.gif -o local.png
# Greedy + local search: 27/28 clients  sites [1, 10, 25]
# wrote local.gif (3 frames)
```

Local search starts from greedy's own answer, so its first frame shows what greedy
achieved and each later frame replays one accepted swap.

Exact search animates too: the gif opens with no sites chosen, adds one frame for every
subset that improves on the best so far (captioned with its position, e.g.
`Exact search: 1355/12951 subsets`), and closes with a frame confirming the whole
enumeration finished. An exact run cut short by `--exact-limit-ms` ends on an
"unproven" frame instead.

```sh
uv run wifi -n 24 -k 4 --seed 4 --radius 200 --algo exact --gif exact.gif -o exact.png
# wrote exact.gif (12 frames)
```

## Demos: where the heuristics lose

`demo/` holds layouts that separate greedy, local search and exact search.

```sh
bash demo/run_demos.sh          # renders every case to demo/out/
uv run python demo/find_cases.py  # re-searches and rewrites demo/cases.json
```

| Case | Result | Shows |
| --- | --- | --- |
| `n=28 k=3 seed=13 r=300` | greedy 23 → local 27 = exact 27 | local search fixes greedy's choice outright |
| `n=28 k=4 seed=7 r=300` | greedy 25 → local 26 → **exact 28** | both heuristics miss a 2-client gain |
| `n=32 k=3 seed=51 r=250` | greedy 18 → local 19 → **exact 21** | both heuristics miss a 3-client gain |

Each case is small enough for the exhaustive search to finish, so the exact number is a
proven optimum rather than a budget-limited best. `tests/test_wifi.py` re-runs every case
in `demo/cases.json` and asserts the three numbers.

## Tests

```sh
uv run pytest
```
