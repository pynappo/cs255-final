import json
import os
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wifi.exact import combinations_up_to, exact_solve  # noqa: E402
from wifi.generate import SECOND_SEED, generate_instance, scatter  # noqa: E402
from wifi.greedy import coverage_of, greedy_solve, local_search_solve  # noqa: E402
from PIL import Image  # noqa: E402
from wifi.render import COVERED_CLIENT, UNCOVERED_CLIENT, Plan, covered_clients, render_png  # noqa: E402


def test_instance_samples_both_point_sets_independently():
    inst = generate_instance(n=4, k=1, seed=4, radius=400)
    cx, cy = scatter(4, 1000.0, 4)
    sx, sy = scatter(4, 1000.0, 4 ^ SECOND_SEED)
    # Only clients reachable from some AP survive encoding, so compare as point sets.
    kept = set(zip(inst.clients_x, inst.clients_y))
    assert kept <= set(zip(cx, cy)) and kept
    assert [(s.x, s.y) for s in inst.aps] == list(zip(sx, sy))


@dataclass
class _Case:
    n: int
    k: int
    seed: int
    radius: float
    greedy: int
    local: int
    exact: int

    @classmethod
    def from_json(cls, row: dict) -> "_Case":
        keys = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in row.items() if k in keys})


def _load_cases() -> list[_Case]:
    """Demo cases pinned by demo/find_cases.py, cross-checked here."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo", "cases.json")
    with open(path) as fh:
        return [_Case.from_json(c) for c in json.load(fh)]


def test_demo_cases_are_better_than_the_weaker_heuristic():
    cases = _load_cases()
    assert len(cases) >= 3
    for c in cases:
        inst = generate_instance(n=c.n, k=c.k, seed=c.seed, radius=c.radius)
        greedy = greedy_solve(inst)
        local, local_covered = local_search_solve(inst)
        ex = exact_solve(inst)
        assert greedy.covered == c.greedy, c
        assert local_covered == c.local, c
        assert ex.complete and ex.covered == c.exact, c
        assert ex.covered >= local_covered >= greedy.covered, c
    improvements = [c for c in cases if c.local > c.greedy]
    gaps = [c for c in cases if c.exact > c.local]
    assert improvements and gaps


def test_local_search_beats_greedy_somewhere():
    assert any(c.local > c.greedy for c in _load_cases())


def test_exact_beats_heuristics_somewhere():
    assert any(c.exact > c.local for c in _load_cases())


def test_seed_changes_layout():
    a = generate_instance(n=40, k=3, seed=1)
    b = generate_instance(n=40, k=3, seed=2)
    assert (a.clients_x, a.clients_y) != (b.clients_x, b.clients_y)


def test_scatter_is_reproducible_from_seed():
    a = scatter(25, 1000.0, 7)
    b = scatter(25, 1000.0, 7)
    c = scatter(25, 1000.0, 8)
    assert a == b and a != c
    xs, ys = a
    assert all(0 <= x <= 1000 and 0 <= y <= 1000 for x, y in zip(xs, ys))


def test_candidates_independent_of_clients():
    inst = generate_instance(n=60, k=2, seed=9, radius=100)
    # Independent lattices: no candidate sits at a client position by construction.
    pairs = {(round(x, 6), round(y, 6)) for x, y in zip(inst.clients_x, inst.clients_y)}
    assert all((round(s.x, 6), round(s.y, 6)) not in pairs for s in inst.aps)


def test_selected_discs_contain_their_clients():
    r = 150
    inst = generate_instance(n=80, k=5, seed=3, radius=r)
    for sid in greedy_solve(inst).chosen:
        s = inst.aps[sid]
        for c in s.clients:
            d = ((inst.clients_x[c] - s.x) ** 2 + (inst.clients_y[c] - s.y) ** 2) ** 0.5
            assert d <= r


def test_unserved_clients_are_dropped():
    inst = generate_instance(n=40, k=2, seed=5, radius=20)
    assert inst.universe_size < 40
    assert len(inst.clients_x) == inst.universe_size


def test_k_is_capped_at_ap_count():
    assert generate_instance(n=10, k=99, seed=1).k == 10


def test_exact_matches_brute_force_on_tiny_layout():
    # On a layout this small the exact solver is a brute-force check of both heuristics.
    inst = generate_instance(n=24, k=4, seed=4, radius=200)
    ex = exact_solve(inst)
    assert ex.complete and len(ex.chosen) == 4
    assert coverage_of(inst, ex.chosen) == ex.covered
    assert ex.covered >= local_search_solve(inst)[1] >= greedy_solve(inst).covered


def test_greedy_respects_budget_and_scores_consistently():
    inst = generate_instance(n=90, k=4, seed=11)
    g = greedy_solve(inst)
    assert len(g.chosen) <= 4
    assert len(set(g.chosen)) == len(g.chosen)
    assert coverage_of(inst, g.chosen) == g.covered
    for step in g.steps:
        assert step.gain > 0


def test_never_better_than_budget_bound():
    inst = generate_instance(n=100, k=5, seed=2)
    assert greedy_solve(inst).covered <= inst.budget[inst.k]
    assert inst.lower_bound <= exact_solve(inst, time_limit_ms=50).covered


def test_timed_out_exact_is_labelled_unproven():
    inst = generate_instance(n=200, k=6, seed=4)
    assert combinations_up_to(200, 6) > 10**10
    ex = exact_solve(inst, time_limit_ms=1)
    assert ex.timed_out and not ex.complete
    assert "not proven" in ex.label


def test_aps_above_n_greedy_keeps_going():
    # More candidates than clients: every client ends up served, and greedy stops at the
    # universe instead of raising on empty AP rows.
    inst = generate_instance(n=37, k=5, seed=99, radius=300, aps=80)
    g = greedy_solve(inst)
    assert g.covered <= inst.universe_size
    if inst.universe_size == 0:
        return
    assert len(g.chosen) <= 5
    # Every chosen AP must actually have contributed clients.
    assert all(inst.aps[sid].clients for sid in g.chosen)


def test_exact_never_worse_than_heuristics():
    inst = generate_instance(n=90, k=3, seed=13, radius=200)
    ex = exact_solve(inst)
    assert ex.covered >= greedy_solve(inst).covered
    assert ex.covered >= local_search_solve(inst)[1]


def test_render_writes_png(tmp_path):
    inst = generate_instance(n=50, k=3, seed=4, radius=200)
    g = greedy_solve(inst)
    out = tmp_path / "c.png"
    render_png(inst, Plan("Greedy", g.chosen, g.covered, (64, 196, 255)), str(out))
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_second_seed_is_pinned():
    assert SECOND_SEED == 0x5BD1E995


def test_render_marks_covered_and_uncovered_clients(tmp_path):
    # A layout where the budget cannot reach every client, so both kinds of dot appear.
    inst = generate_instance(n=32, k=3, seed=51, radius=250)
    # Every client is reachable by some candidate, but the 3-AP budget cannot serve
    # them all, so both dot styles appear.
    assert inst.universe_size == 32
    g = greedy_solve(inst)
    flags = covered_clients(inst, g.chosen)
    covered = sum(flags)
    assert covered == g.covered
    assert 0 < covered < inst.universe_size
    out = tmp_path / "c.png"
    render_png(inst, Plan("Greedy", g.chosen, g.covered, (64, 196, 255)), str(out))
    img = Image.open(out).convert("RGB")
    colours = img.getcolors(maxcolors=1_000_000) or []
    palette = {c for _, c in colours}
    assert any(_close(c, COVERED_CLIENT) for c in palette)
    assert any(_close(c, UNCOVERED_CLIENT) for c in palette)


def test_uncovered_flag_matches_disc_geometry():
    inst = generate_instance(n=40, k=2, seed=3, radius=150)
    chosen = greedy_solve(inst).chosen
    flags = covered_clients(inst, chosen)
    for i, (cx, cy) in enumerate(zip(inst.clients_x, inst.clients_y)):
        near = any(
            (cx - inst.aps[s].x) ** 2 + (cy - inst.aps[s].y) ** 2 <= inst.radius**2 for s in chosen
        )
        assert bool(flags[i]) == near, i


def _close(rgb, target, tol=12):
    return all(abs(a - b) <= tol for a, b in zip(rgb, target))


def test_greedy_frames_end_at_greedy_result():
    from wifi.__main__ import _greedy_frames
    from wifi.render import Plan

    inst = generate_instance(n=32, k=3, seed=51, radius=250)
    g = greedy_solve(inst)
    frames = _greedy_frames(inst, g, Plan("Greedy", g.chosen, g.covered, (64, 196, 255)))
    assert len(frames) == len(g.steps) == 3
    for n, (plan, changed, title) in enumerate(frames, start=1):
        assert len(plan.chosen) == n
        assert plan.covered == coverage_of(inst, plan.chosen)
        assert changed == g.steps[n - 1].ap
        assert f"step {n} of 3" in title
    last = frames[-1][0]
    assert last.chosen == g.chosen and last.covered == g.covered


def test_local_frames_replay_the_swaps():
    from wifi.__main__ import _local_frames
    from wifi.greedy import local_search_steps
    from wifi.render import Plan

    # A layout local search actually improves on, so there are swaps to replay.
    inst = generate_instance(n=24, k=3, seed=38, radius=300)
    g = greedy_solve(inst)
    local, local_covered, swaps = local_search_steps(inst)
    frames = _local_frames(inst, g, swaps, Plan("local", local, local_covered, (255, 186, 73)))
    assert swaps
    # Frame 0 is greedy's own answer, with nothing marked as just changed.
    start_plan, start_changed, start_title = frames[0]
    assert sorted(start_plan.chosen) == sorted(g.chosen)
    assert start_plan.covered == g.covered == 19
    assert start_changed is None
    assert start_title == f"Starting point: {g.covered} covered (by initial greedy solution)"
    assert len(frames) == len(swaps) + 1
    current = list(g.chosen)
    for swap, (plan, changed, _title) in zip(swaps, frames[1:]):
        current = [s for s in current if s != swap["out"]] + [swap["in"]]
        assert sorted(plan.chosen) == sorted(current)
        assert plan.covered == swap["after"] == coverage_of(inst, plan.chosen)
        assert changed == swap["in"]
    assert sorted(frames[-1][0].chosen) == sorted(local)
    assert frames[-1][0].covered == local_covered == 23


def test_default_output_names(tmp_path, monkeypatch):
    from wifi.__main__ import main

    monkeypatch.chdir(tmp_path)
    assert main(["-n", "24", "-k", "4", "--seed", "4", "--radius", "200", "--algo", "greedy", "--gif"]) == 0
    assert (tmp_path / "greedy-n24k4seed4r200.png").exists()
    assert (tmp_path / "greedy-n24k4seed4r200.gif").exists()
    # An explicit -o keeps the GIF beside it under the same stem.
    assert main(["-n", "28", "-k", "3", "--seed", "13", "--radius", "300", "--algo", "local",
                 "--gif", "-o", "mine.png"]) == 0
    assert (tmp_path / "mine.png").exists() and (tmp_path / "mine.gif").exists()


def test_gif_frames_last_five_seconds(tmp_path):
    from wifi.__main__ import main

    gif = tmp_path / "a.gif"
    assert main(["-n", "24", "-k", "4", "--seed", "4", "--radius", "200", "--algo", "local",
                 "--gif", str(gif), "-o", str(tmp_path / "a.png")]) == 0
    img = Image.open(gif)
    durations = []
    while True:
        durations.append(img.info.get("duration"))
        try:
            img.seek(img.tell() + 1)
        except EOFError:
            break
    assert durations and set(durations) == {3000}


def test_gif_roundtrip(tmp_path):
    from wifi.__main__ import main

    out = tmp_path / "a.gif"
    png = tmp_path / "a.png"
    rc = main(["-n", "32", "-k", "3", "--seed", "51", "--radius", "250", "--algo", "greedy", "--gif", str(out), "-o", str(png)])
    assert rc == 0
    img = Image.open(out)
    assert img.format == "GIF"
    count = 0
    while True:
        count += 1
        try:
            img.seek(img.tell() + 1)
        except EOFError:
            break
    assert count == 3
    assert png.exists()


def _exact_run(n, k, seed, radius, aps=None):
    """Runs exact search with the CLI's improvement hook and returns its inputs."""
    from wifi.__main__ import _exact_frames  # noqa: F401
    from wifi.render import Plan

    inst = generate_instance(n=n, k=k, seed=seed, radius=radius, aps=aps)
    hits: list[dict] = []

    def hook(index, total, picked, covered):
        hits.append({"index": index, "total": total, "chosen": list(picked), "covered": covered})

    exact = exact_solve(inst, on_improvement=hook)
    plan = Plan("Exact", exact.chosen, exact.covered, (120, 230, 140))
    return inst, exact, hits, plan


def test_exact_gif_frames_are_written(tmp_path):
    from wifi.__main__ import main

    gif = tmp_path / "x.gif"
    rc = main(["-n", "24", "-k", "4", "--seed", "4", "--radius", "200", "--algo", "exact",
               "--gif", str(gif), "-o", str(tmp_path / "x.png")])
    assert rc == 0
    img = Image.open(gif)
    assert img.format == "GIF"
    count = 0
    while True:
        count += 1
        try:
            img.seek(img.tell() + 1)
        except EOFError:
            break
    # The CLI defaults m to n // 2, so mirror that when replaying the same run.
    inst, exact, hits, _plan = _exact_run(24, 4, 4, 200, aps=12)
    assert count == len(hits) + 2


def test_exact_frames_start_empty_and_end_with_completion():
    from wifi.__main__ import _exact_frames

    inst, exact, hits, plan = _exact_run(24, 4, 4, 200)
    frames = _exact_frames(inst, exact, hits, plan)
    assert len(frames) == len(hits) + 2  # empty start + improvements + completion
    start_plan, start_changed, start_title = frames[0]
    assert start_plan.chosen == [] and start_plan.covered == 0
    assert start_changed is None
    assert f"0/{exact.work}" in start_title
    covered = [f[0].covered for f in frames]
    assert covered[0] == 0 and covered == sorted(covered)
    for hit, (_p, _c, title) in zip(hits, frames[1:]):
        assert f"{hit['index']}/{hit['total']}" in title
    # The optimum was not the final subset, so the last frame confirms completion.
    assert hits[-1]["index"] < exact.work
    last_title = frames[-1][2]
    assert "Finished" in last_title and "checked all" in last_title
    assert "found at subset" in last_title
    assert frames[-1][0].covered == exact.covered == 15


def test_readme_comparison_table_numbers():
    # The README's algorithm-comparison table; these must stay in sync with it.
    table = [
        (40, 4, 1, 300, 34, 36, 39),
        (44, 3, 1, 300, 33, 34, 37),
        (24, 3, 38, 300, 19, 23, 23),
        (28, 4, 7, 300, 26, 28, 28),
        (100, 3, 4, 240, 67, 67, 67),
    ]
    for n, k, seed, radius, g_exp, l_exp, e_exp in table:
        inst = generate_instance(n=n, k=k, seed=seed, radius=radius)
        g = greedy_solve(inst).covered
        _local_aps, l = local_search_solve(inst)
        e = exact_solve(inst)
        assert (g, l, e.covered) == (g_exp, l_exp, e_exp), (n, k, seed, radius)
        assert e.complete, (n, k, seed, radius)
        # Ties mean equal coverage, not an identical AP set, so only counts are compared.
        assert e.covered >= l >= g


def test_m_validation_requires_m_at_least_k(tmp_path, capsys):
    from wifi.__main__ import main

    rc = main(["-n", "40", "-k", "5", "-m", "4", "-o", str(tmp_path / "x.png")])
    assert rc == 2
    err = capsys.readouterr().err
    assert "must be at least k" in err
    assert not (tmp_path / "x.png").exists()
    # m == k is the boundary case and is allowed.
    assert main(["-n", "40", "-k", "4", "-m", "4", "-o", str(tmp_path / "ok.png")]) == 0


def test_cli_defaults_m_to_half_the_clients(tmp_path):
    from wifi.__main__ import main

    # Without -m the CLI places candidates at n // 2, so "k = 3 of 20 APs" for n = 40.
    out = tmp_path / "a.png"
    assert main(["-n", "40", "-k", "3", "--seed", "1", "--radius", "300", "-o", str(out)]) == 0
    assert out.exists()
    assert generate_instance(n=40, k=3, seed=1, radius=300, aps=20).n == 20


def test_m_controls_candidate_locations():
    inst = generate_instance(n=50, k=3, seed=7, aps=12)
    assert inst.n == 12
    assert len(inst.aps) == 12
    # The generator's own default is still one candidate per client; the CLI overrides it.
    assert generate_instance(n=50, k=3, seed=7).n == 50


def test_bench_reports_exact_only_when_complete():
    from demo.bench import measure

    row = measure(200, 5, 20)
    assert row["exact_complete"]
    assert row["t_exact"] is not None and row["exact"] is not None
    # A capped run must not report a partial result as an exact answer.
    capped = measure(200, 12, 200)
    assert not capped["exact_complete"]
    assert capped["t_exact"] is None and capped["exact"] is None


def _ap_strings_from_frames():
    """Every caption and legend line the renderer can draw for a small layout."""
    import re

    from wifi.__main__ import _exact_frames, _greedy_frames, _local_frames
    from wifi.greedy import local_search_steps
    from wifi.render import LEGEND, Plan

    inst = generate_instance(n=24, k=4, seed=4, radius=200)
    greedy = greedy_solve(inst)
    local, covered, swaps = local_search_steps(inst)
    plan = Plan("x", local, covered, (0, 0, 0))
    frames = _greedy_frames(inst, greedy, plan) + _local_frames(inst, greedy, swaps, plan)
    hits = []
    exact = exact_solve(inst, on_improvement=lambda i, t, p, c: hits.append(
        {"index": i, "total": t, "chosen": list(p), "covered": c}))
    frames += _exact_frames(inst, exact, hits, plan)
    return [f[2] for f in frames] + [text for text, _kind in LEGEND]


def test_ap_is_always_uppercase_in_rendered_text():
    import re

    for text in _ap_strings_from_frames():
        # Any standalone 'ap'/'aps' (not part of another word) must be capitalised.
        assert not re.search(r"(?<![A-Za-z])aps?(?![A-Za-z])", text), text


def test_ap_is_uppercase_in_cli_output(capsys, tmp_path):
    import re

    from wifi.__main__ import main

    for algo in ("greedy", "local", "exact"):
        main(["-n", "24", "-k", "4", "--seed", "4", "--radius", "200", "--algo", algo,
              "-o", str(tmp_path / f"{algo}.png")])
    out = "\n".join(
        line for line in capsys.readouterr().out.splitlines() if not line.startswith("wrote ")
    )
    assert "APs [" in out
    assert not re.search(r"(?<![A-Za-z])aps?(?![A-Za-z])", out), out


def test_caption_note_does_not_overlap_legend(tmp_path):
    """The exact 'optimal' note must sit in its own band, clear of the legend rows.

    Regression: with a fixed-height caption band the note was drawn onto the legend's
    first row. Band detection is restricted to the caption area because map markers are
    also text-coloured and would otherwise swamp the measurement.
    """
    from wifi.render import Plan, _caption_band

    inst = generate_instance(n=24, k=4, seed=4, radius=200)
    plan = Plan("Exact", [0, 9, 13, 16], 15, (0, 0, 0))
    out = tmp_path / "exact.png"
    render_png(inst, plan, str(out), caption="optimal")

    img = Image.open(out).convert("RGB")
    px = img.load()
    w, h = img.size
    # Only look under the map: the caption begins where the note's own band starts.
    rows = [y for y in range(int(h * 0.78), h) if any(min(px[x, y]) > 110 for x in range(20, 700))]
    bands, band = [], [rows[0]] if rows else []
    for a, b in zip(rows, rows[1:]):
        # A blank gap of 4+ rows ends a band; the note sits only ~8 px above the legend.
        if b - a <= 3:
            band.append(b)
        else:
            bands.append((band[0], band[-1]))
            band = [b]
    if band:
        bands.append((band[0], band[-1]))
    bands = [b for b in bands if b[1] - b[0] >= 20]

    # At least three separate text bands: title tail, the note, and the legend rows.
    # Before the fix the note was drawn onto the legend's first row, merging them.
    assert len(bands) >= 3, bands
    gaps = [b[0] - a[1] for a, b in zip(bands, bands[1:])]
    assert min(gaps) >= 8, (bands, gaps)


def test_caption_band_reserves_room_for_the_note():
    """The band grows by a line for the exact note, so the note never lands on the legend.

    This is the arithmetic the pixel test cannot reach: at 78% of a tall image the note
    and legend rows are far apart, but with a fixed band height they are painted on the
    same line.
    """
    from wifi.render import LEGEND, Plan, _caption_band

    inst = generate_instance(n=24, k=4, seed=4, radius=200)
    plan = Plan("Exact", [0, 9, 13, 16], 15, (0, 0, 0))
    with_note = _caption_band(inst, plan, "optimal", None)
    without = _caption_band(inst, plan, "", None)
    assert with_note > without
    # The note is drawn below the wrapped title and must fit inside the band, before the
    # legend rows that start at the band's end.
    lines = len(__import__("wifi.render", fromlist=["_caption_lines"])._caption_lines(inst, plan, None))
    note_top = 14 + lines * 70 + 10
    note_bottom = note_top + 40
    assert note_bottom <= with_note, (note_bottom, with_note)


def test_bench_humanises_durations():
    from demo.bench import human

    assert human(45) == "45 ms"
    assert human(2_500) == "2 s"
    assert human(90_000) == "2 minutes"
    assert human(7.2e6) == "2 hours"
    assert human(2.6e9) == "about a month or more"
    assert human(9.0e15) == "beyond a year"
