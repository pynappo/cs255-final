# Wi-Fi maximum k-coverage

Generates a Wi-Fi layout of clients and candidate access-point (AP) locations, picks the K APs
that serve the most clients, and writes a PNG with each chosen AP's coverage disc,
numbered APs, and the covered-client count.

Layouts can also be placed by hand: draw them on a map image in `max-fi-gui`, save them as JSON,
and solve them with `max-fi --layout`.

## Setup

```sh
uv sync --extra dev
```

The editor needs tkinter, which ships with CPython but is a separate package on many Linux
distributions (`sudo apt install python3-tk`, `sudo pacman -S tk`).

## Usage

```sh
uv run max-fi -n N -k K [options] -o out.png
```

| Option | Meaning |
| --- | --- |
| `-n, --n` | number of clients (required without `--layout`) |
| `-k, --k` | number of APs to place (required without `--layout`; defaults to the layout's own) |
| `-m, --m` | candidate AP locations to choose from (default: `n`; must be >= `k`) |
| `--seed` | layout seed (default: `0`) |
| `--radius` | coverage radius in world units (default: `125`, or the layout's own) |
| `--world` | map width in world units (default: `1000`, or the layout's own) |
| `--layout PATH` | solve the hand-placed clients and APs in this JSON layout instead of generating one |
| `--save PATH` | write the layout as JSON after solving (the chosen APs are printed, not saved) |
| `--algo` | `greedy` (default), `local`, or `exact` |
| `--exact-limit-ms` | time budget for `--algo exact`; stops early and labels the run unproven |
| `-o, --out` | output PNG path (default: `<algo>-n<n>k<k>seed<seed>r<radius>.png`, or `<algo>-layout-<file>k<k>r<radius>.png` for `--layout`) |
| `--gif [PATH]` | also write an animated GIF; without PATH it takes the PNG's stem |
| `--gif-step-ms` | how long each GIF frame is shown (default: `3000`, i.e. 3 s) |

## Placing layouts by hand

`max-fi-gui` is an editor for layouts that a generator cannot produce, such as clients on the
rooms of a floor plan:

```sh
uv run max-fi-gui --image floorplan.png      # or: uv run max-fi-gui plan.json
```

`examples/sjsu.json` is a worked example: 95 clients and 24 candidate APs placed on
`examples/sjsu-map.png`, a map of San José State's campus.

```sh
uv run max-fi-gui examples/sjsu.json
uv run max-fi --layout examples/sjsu.json -o sjsu.png
```

| Input | Effect |
| --- | --- |
| Click (Clients mode, key `1`) | place a client |
| Click (APs mode, key `2`) | place a candidate AP (placing one on a client is fine; in this mode the click places the AP rather than grabbing the client) |
| Drag a marker | move it |
| Right-click a marker | delete it |
| Move the pointer | preview the AP radius at that spot |
| `Radius` slider | coverage radius, redrawn on every AP |
| `k` spinbox | how many APs the solver may pick |
| Wheel | zoom the map around the pointer |
| `Image…` | swap in a map image; existing markers are rescaled with it |
| `Open` / `Save` | load or write the layout JSON (`Ctrl-O` / `Ctrl-S`) |
| `Solve` | run the greedy solver on the layout and show the rendered result (`Ctrl-Return`) |
| `Solve exact` | same, with the exhaustive solver; asks first because it scores every subset of candidate APs |

The image covers the map's world square, so the world side is the image's longer side and the
positions survive any later rescale of the image.

`Save` writes a layout file that `max-fi --layout` reads back:

```json
{
  "version": 1,
  "world": 800.0,
  "radius": 100.0,
  "k": 2,
  "background": {"path": "floorplan.png", "x0": 0.0, "y0": 0.0, "x1": 800.0, "y1": 800.0},
  "clients": [
    [120.0, 160.0],
    [160.0, 240.0]
  ],
  "aps": [
    [176.0, 256.0],
    [576.0, 560.0]
  ]
}
```

| Key | Meaning |
| --- | --- |
| `version` | layout format version; currently `1` |
| `world` | side of the square map in world units |
| `radius` | default coverage radius |
| `k` | default number of APs to place (`-k` overrides it) |
| `background` | optional map image, drawn on the rendered PNG too; `path` is relative to the layout file |
| `clients`, `aps` | `[x, y]` positions in world units; every AP is a candidate |

A layout holds inputs only. Neither `Save` nor `max-fi --save` records the solver's answer, so
reopening a solved layout and editing it never picks up a stale result; the choice is
printed by the solver and drawn into the PNG.

Solving a layout from the shell works the same as solving a generated one:

```sh
uv run max-fi --layout plan.json --algo local -o plan.png          # default k and radius from the file
uv run max-fi --layout plan.json --k 3 --radius 60 --save copy.json
uv run max-fi -n 30 -k 3 --save generated.json                     # a generated layout saves the same way
```

An AP placed outside the map reaches only clients inside it: the map edge acts as a wall.
Clients that no AP can reach are dropped from the instance, as for generated layouts.

## Animating the search

Add `--gif NAME.gif` to any command to animate it. Without `--gif`, the PNG is named
`<algo>-n<n>k<k>seed<seed>r<radius>.png`; without `-o`, the GIF shares that stem.

```sh
uv run max-fi -n 24 -k 3 --seed 38 --radius 300 --algo local --gif local.gif -o local.png
# Greedy + local search: 23/24 clients  APs [4, 6, 19]
# wrote local.png
# wrote local.gif (4 frames)

uv run max-fi -n 24 -k 4 --seed 4 --radius 200 --algo greedy --gif greedy.gif -o greedy.png
# Greedy: 15/19 clients  APs [12, 1, 16, 2]
# wrote greedy.png
# wrote greedy.gif (4 frames)

uv run max-fi -n 24 -k 4 --seed 4 --radius 200 --algo exact --gif exact.gif -o exact.png
# Exact: 15/19 clients  APs [1, 2, 12, 16]
# wrote exact.png
# wrote exact.gif (7 frames)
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
| `-n 40 -k 4 --seed 1 --radius 300` | greedy **34** | local **36** | exact **39** | 0.11 / 0.95 / 299.7 | +5.9% | +8.3% |
| `-n 44 -k 3 --seed 1 --radius 300` | greedy **33** | local **34** | exact **37** | 0.10 / 0.94 / 38.6 | +3.0% | +8.8% |
| `-n 24 -k 3 --seed 38 --radius 300` | greedy **19** | local **23** | exact **23** | 0.04 / 0.25 / 3.8 | +21.1% | +0.0% |
| `-n 28 -k 4 --seed 7 --radius 300` | greedy **26** | local **28** | exact **28** | 0.05 / 0.50 / 46.8 | +7.7% | +0.0% |
| `-n 100 -k 3 --seed 4 --radius 240` | greedy **67** | local **67** | exact **67** | 0.28 / 2.26 / 619.9 | +0.0% | +0.0% |

"Improvement" columns are greedy → greedy + local and greedy + local → exact, both based
on clients covered. Every command takes `uv run max-fi <parameters> --algo greedy|local|exact`.

| Exact-search cost | | |
| --- | --- | --- |
| `-n 24 -k 3 --seed 38 --radius 300` | 2,325 subsets | 3.8 ms |
| `-n 28 -k 4 --seed 7 --radius 300` | 24,158 subsets | 45.2 ms |
| `-n 44 -k 3 --seed 1 --radius 300` | 14,235 subsets | 37.5 ms |
| `-n 40 -k 4 --seed 1 --radius 300` | 102,091 subsets | 298.1 ms |
| `-n 100 -k 3 --seed 4 --radius 240` | 166,751 subsets | 613.3 ms |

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
| `n=24 k=3 seed=38 r=300` | greedy 19 → local 23 = exact 23 | local search fixes greedy's choice outright |
| `n=40 k=4 seed=1 r=300` | greedy 34 → local 36 → **exact 39** | both heuristics miss a 3-client gain |
| `n=44 k=3 seed=1 r=300` | greedy 33 → local 34 → **exact 37** | both heuristics miss a 3-client gain |

Each case is small enough for the exhaustive search to finish. `tests/test_max_fi.py` re-runs every case in
`demo/cases.json` and asserts the three numbers.

## Tests

```sh
uv run pytest
uv run pytest -k "not bench"   # skip the slow benchmark comparison
```
