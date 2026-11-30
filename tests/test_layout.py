"""Tests for JSON layouts, the hand-placed CLI path, and the editor's non-GUI logic."""

import json
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image  # noqa: E402
from max_fi.geometry import View, served_by  # noqa: E402
from max_fi.gui import EditorState  # noqa: E402
from max_fi.layout import Background, Layout, LayoutError  # noqa: E402

#: Two clusters of clients, each served by exactly one AP.
PLAN = {
    "version": 1,
    "world": 1000,
    "radius": 200,
    "k": 2,
    "clients": [[100, 100], [150, 120], [140, 90], [800, 800], [820, 760], [850, 820]],
    "aps": [[120, 100], [400, 400], [820, 790], [980, 20]],
}


def _write(tmp_path, data, name="plan.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data))
    return str(path)


def _run(tmp_path, *argv):
    from max_fi.__main__ import main

    return main([*argv, "-o", str(tmp_path / "out.png")])


def test_layout_round_trips_through_json(tmp_path):
    layout = Layout.from_json(PLAN)
    path = str(tmp_path / "a.json")
    layout.save(path)
    again = Layout.load(path)
    assert again.clients == [tuple(p) for p in PLAN["clients"]]
    assert again.aps == [tuple(p) for p in PLAN["aps"]]
    assert (again.k, again.radius, again.world) == (2, 200.0, 1000.0)


def test_saved_json_keeps_one_point_per_line(tmp_path):
    path = str(tmp_path / "a.json")
    Layout.from_json(PLAN).save(path)
    lines = open(path).read().splitlines()
    assert "    [100.0, 100.0]," in lines
    assert not any(line.strip() == "[" for line in lines)


def test_instance_serves_clients_inside_the_radius_only():
    inst = Layout.from_json(PLAN).to_instance()
    assert len(inst.aps) == 4
    assert [sorted(s.clients) for s in inst.aps] == [[0, 1, 2], [], [3, 4, 5], []]
    assert inst.universe_size == 6
    # Every client is reachable, so k = 2 covers them all.
    from max_fi.exact import exact_solve

    assert exact_solve(inst).covered == 6


def test_aps_outside_the_map_only_reach_clients_inside_it():
    # The map edge is a wall: an AP outside it reaches only clients that are inside the
    # map, not ones also placed outside it.
    layout = Layout(
        clients=[(50.0, 50.0), (1300.0, 50.0)], aps=[(1150.0, 50.0)], radius=1200.0
    )
    inst = layout.to_instance()
    assert inst.universe_size == 1
    only = inst.clients_x[0]
    assert only == 50.0


def test_layout_rejects_malformed_documents():
    bad = [
        {"clients": [[1, 2, 3]]},
        {"clients": [["x", 1]]},
        {"clients": [[float("inf"), 1]]},
        {"world": -1},
        {"radius": 0},
        {"k": 0},
        {"k": 2.5},
        {"background": {"path": 3}},
        {"version": 99},
    ]
    for data in bad:
        with pytest.raises(LayoutError):
            Layout.from_json(data)
    with pytest.raises(LayoutError):
        Layout.from_json([1, 2])


def test_load_reports_unreadable_files(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    with pytest.raises(LayoutError, match="not valid JSON"):
        Layout.load(str(bad))
    with pytest.raises(LayoutError, match="cannot read"):
        Layout.load(str(tmp_path / "missing.json"))


def test_background_path_is_relative_to_the_layout_file(tmp_path):
    image = tmp_path / "map.png"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(image)
    layout = Layout(clients=[(1.0, 1.0)], aps=[(1.0, 1.0)], background=Background(str(image)))
    path = str(tmp_path / "a.json")
    layout.save(path)
    assert json.loads(open(path).read())["background"]["path"] == "map.png"
    assert Layout.load(path).background.path == str(image)


def test_cli_solves_a_layout_and_saves_the_choice(tmp_path):
    plan = _write(tmp_path, PLAN)
    saved = tmp_path / "solved.json"
    assert _run(tmp_path, "--layout", plan, "--save", str(saved)) == 0
    assert (tmp_path / "out.png").exists()
    result = Layout.load(str(saved))
    # The layout file keeps inputs only; the choice is printed by the solver instead.
    assert not any(key == "solution" for key in json.loads(saved.read_text()))
    assert (result.k, result.radius) == (2, 200.0)
    # Reopening a solved file solves it again without complaint.
    assert _run(tmp_path, "--layout", str(saved), "--algo", "local") == 0


def test_cli_flags_override_layout_parameters(tmp_path):
    plan = _write(tmp_path, PLAN)
    from max_fi.__main__ import _from_layout, parse_args

    setup = _from_layout(parse_args(["--layout", plan, "--radius", "250", "--k", "1"]))
    assert (setup.inst.k, setup.inst.radius) == (1, 250.0)
    # The layout itself still says k = 2 with radius 200.
    assert Layout.load(plan).k == 2 and Layout.load(plan).radius == 200.0


def test_cli_rejects_an_empty_layout_and_bad_json(tmp_path, capsys):
    rc = _run(tmp_path, "--layout", _write(tmp_path, {"clients": [], "aps": []}))
    assert rc == 1
    assert "at least one client and one AP" in capsys.readouterr().err
    rc = _run(tmp_path, "--layout", _write(tmp_path, {"clients": [["a", "b"]]}))
    assert rc == 2
    assert "must be an [x, y] pair" in capsys.readouterr().err


def test_cli_generates_and_saves_a_reloadable_layout(tmp_path):
    assert _run(tmp_path, "-n", "20", "-k", "2", "--seed", "3", "--save", str(tmp_path / "g.json")) == 0
    layout = Layout.load(str(tmp_path / "g.json"))
    assert len(layout.clients) and len(layout.aps) == 20
    assert "solution" not in json.loads((tmp_path / "g.json").read_text())
    assert _run(tmp_path, "--layout", str(tmp_path / "g.json")) == 0


def test_n_and_k_are_required_without_a_layout(tmp_path, capsys):
    assert _run(tmp_path, "-n", "10") == 2
    assert "--layout" in capsys.readouterr().err


def test_render_draws_the_background_image(tmp_path):
    from max_fi.render import Plan, render_png

    image = tmp_path / "bg.png"
    Image.new("RGB", (10, 10), (255, 0, 0)).save(image)
    inst = Layout(clients=[(100.0, 100.0)], aps=[(100.0, 200.0)], radius=300.0).to_instance(
        "hand-placed layout"
    )
    plain = render_png(inst, Plan("x", [0], 0, (0, 0, 0)), str(tmp_path / "plain.png"))
    shaded = render_png(
        inst, Plan("x", [0], 0, (0, 0, 0)), str(tmp_path / "bg.png"), background=str(image)
    )
    with Image.open(plain) as a, Image.open(shaded) as b:
        # The background tints the empty map area beyond the grid lines.
        assert a.size == b.size
        # A pixel between grid lines and away from markers picks up the background tint.
        assert a.convert("RGB").getpixel((100, 100)) != b.convert("RGB").getpixel((100, 100))


def test_caption_names_a_hand_placed_layout_instead_of_a_seed():
    from max_fi.render import _caption_lines

    from max_fi.render import Plan

    inst = Layout(clients=[(1.0, 1.0)], aps=[(1.0, 1.0)]).to_instance("layout plan.json")
    text = " ".join(_caption_lines(inst, Plan("Greedy", [0], 1, (0, 0, 0)), None))
    assert "layout plan.json" in text and "seed" not in text
    generated = Layout(clients=[(1.0, 1.0)], aps=[(1.0, 1.0)]).to_instance(description="")
    text = " ".join(_caption_lines(generated, Plan("Greedy", [0], 1, (0, 0, 0)), None))
    assert "seed 0" in text


def test_view_maps_world_to_pixels_and_back():
    view = View.fit((0.0, 0.0, 800.0, 600.0), (0.0, 0.0, 1000.0, 1000.0))
    assert view.scale == pytest.approx(0.6)
    x, y = view.to_px(500.0, 0.0)
    assert view.to_world(x, y) == pytest.approx((500.0, 0.0))
    assert view.span(100.0) == pytest.approx(60.0)


def test_served_by_uses_an_inclusive_radius():
    clients = [(0.0, 0.0), (10.0, 0.0), (10.1, 0.0)]
    assert served_by(clients, (0.0, 0.0), 10.0, (0.0, 0.0, 100.0, 100.0)) == [0, 1]


def test_editor_state_places_moves_and_removes_markers(tmp_path):
    state = EditorState()
    state.add_client(10.0, 10.0)
    state.add_client(20.0, 20.0)
    state.add_ap(15.0, 15.0)
    assert state.dirty
    assert state.coverage() == [[0, 1]]
    state.move("client", 0, 500.0, 500.0)
    assert state.coverage() == [[1]]
    state.remove("ap", 0)
    assert state.aps == []
    path = str(tmp_path / "e.json")
    state.save(path)
    assert not state.dirty
    assert Layout.load(path).clients == [(500.0, 500.0), (20.0, 20.0)]


def test_editor_result_is_not_saved_and_is_dropped_when_editing(tmp_path):
    state = EditorState(Layout.from_json(PLAN))
    state.chosen = [0, 2]
    state.covered = 6
    path = str(tmp_path / "e.json")
    state.save(path)
    # The highlighted result is display state, never part of the saved layout.
    assert "solution" not in json.loads(open(path).read())
    assert state.chosen == [0, 2]  # saving does not clear what is on screen
    state.move("client", 0, 1.0, 1.0)
    assert state.chosen == [] and state.covered == 0


def test_editor_state_scales_markers_into_a_new_image():
    state = EditorState()
    state.add_client(250.0, 250.0)
    state.radius = 250.0
    state.use_image("/nonexistent.png", (500, 400), rescale=True)
    assert state.world == 500.0
    assert state.clients == [(125.0, 125.0)]
    assert state.radius == 125.0


def test_editor_state_gives_a_blank_canvas_a_fitting_radius():
    state = EditorState()
    state.use_image("/nonexistent.png", (1600, 1200), rescale=False)
    assert (state.world, state.radius) == (1600.0, 200.0)


def test_hand_placed_caption_is_legible_in_a_full_width_render():
    from max_fi.render import Plan, _caption_px

    layout = Layout(clients=[(50.0, 50.0)], aps=[(50.0, 50.0)], radius=100.0, world=800.0)
    plan = Plan("Greedy", [0], 1, (64, 196, 255))
    hand = layout.to_instance()
    seed = layout.to_instance(description="seed 0")
    # At full width the longer hand-placed label keeps the larger caption size, so it
    # stays legible when the rendered tile is scaled down for display.
    assert _caption_px(hand, plan, "", None, 1600) == 40
    assert _caption_px(seed, plan, "", None, 1600) == 32
    # Narrow frames fall back to the small size so the note cannot overflow them.
    assert _caption_px(hand, plan, "", None, 800) == 32
    # The exact-optimum note always stays at the small size.
    assert _caption_px(hand, plan, "optimal", None, 1600) == _caption_px(seed, plan, "optimal", None, 1600)


def test_placing_an_ap_on_a_client_places_the_ap():
    # Hit testing is what turns a click into a drag; the mode being placed must win, so an
    # AP can be placed right on top of the client it serves.
    from max_fi.geometry import View
    from max_fi.gui import App

    state = EditorState()
    state.add_client(100.0, 100.0)
    state.add_ap(100.0, 100.0)
    view = View(scale=1.0, ox=0.0, oy=0.0)
    click = SimpleNamespace(x=101.0, y=101.0)

    class Probe(App):
        """App methods without building the tkinter window."""

        def __init__(self, mode):
            self.mode, self.state, self.view = mode, state, view

    assert Probe("ap")._hit(click) == ("ap", 0)
    assert Probe("client")._hit(click) == ("client", 0)
