"""Interactive editor for Wi-Fi layouts: place clients and APs on a map image.

    uv run max-fi-gui                 # start empty
    uv run max-fi-gui plan.json       # reopen a saved layout
    uv run max-fi-gui --image floor.png

Click to place clients or candidate APs (pick which with the toolbar or keys 1/2),
drag a marker to move it, right-click to delete. Save writes the layout JSON, and
Solve runs the ``max-fi`` solver on it and shows the rendered result in the window.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import tempfile

from PIL import Image, ImageOps, ImageTk

from .__main__ import main as solve_cli
from .exact import combinations_up_to
from .geometry import View, served_by
from .layout import Background, Layout, LayoutError

try:
    import tkinter  # noqa: F401  (checked here so --help works without the display stack)
    HAVE_TK = True
except ImportError:  # pragma: no cover - depends on how Python was built
    HAVE_TK = False

#: Widget colours, matching the renderer's dark background.
BG = "#121418"
PANEL = "#1a2433"
INK = "#e8ecf2"
DIM = "#969ca6"
#: Clients are solid green and APs solid red, whether or not a disc covers or contains them.
CLIENT_COLOR = "#00ff00"
AP_COLOR = "#ff0000"
#: Chosen APs get a thicker, brighter ring; the fill stays the same red.
CHOSEN_COLOR = "#ffffff"
HOVER_COLOR = "#ffba49"
GRID_COLOR = "#2c3442"
#: Marker sizes in pixels; both stay constant as the map zooms.
CLIENT_PX = 5.5
AP_PX = 9.0
#: Algo names for the two Solve buttons; each matches a `--algo` choice.
GENERIC_SOLVE = "greedy"
EXACT_SOLVE = "exact"
#: Pixels within which a click grabs an existing marker instead of placing a new one.
GRAB_PX = 14.0
#: Coverage-ring border widths in pixels; a chosen AP gets the heavier ring.
RING_PX = 4
CHOSEN_RING_PX = 6


class EditorState:
    """The layout being edited, free of any tkinter dependency.

    The GUI holds one of these and calls `to_layout`/`load` around file operations; it
    can be exercised without a display by driving the same methods.
    """

    def __init__(self, layout: Layout | None = None):
        self.clients: list[tuple[float, float]] = []
        self.aps: list[tuple[float, float]] = []
        #: AP ids picked by the last run and its coverage, shown on the canvas only; they
        #: are never written to the layout file and do not make the layout dirty.
        self.chosen: list[int] = []
        self.covered: int = 0
        self.background_path: str | None = None
        self.world: float = 1000.0
        self.radius: float = 125.0
        self.k: int = 3
        self.path: str | None = None
        self.dirty: bool = False
        if layout is not None:
            self.load(layout)

    def use_image(self, path: str, size: tuple[int, int], rescale: bool) -> None:
        """Makes `path` the map image; `rescale` moves the markers into the new world."""
        # A non-square image gets a square world as large as its longer side.
        new_world = float(max(size))
        if rescale:
            scale = new_world / self.world
            self.clients = [(x * scale, y * scale) for x, y in self.clients]
            self.aps = [(x * scale, y * scale) for x, y in self.aps]
            self.radius *= scale
            self.chosen = []
        else:
            # A blank canvas starts with a radius sized to the image, not the 1000 default.
            self.radius = new_world / 8
        self.background_path = path
        self.world = new_world
        self.dirty = True

    def load(self, layout: Layout) -> None:
        self.clients = list(layout.clients)
        self.aps = list(layout.aps)
        self.world = layout.world
        self.radius = layout.radius
        self.k = layout.k
        self.background_path = layout.background.path if layout.background else None
        self.chosen = []
        self.covered = 0
        self.dirty = False

    def to_layout(self) -> Layout:
        background = None
        if self.background_path:
            background = Background(self.background_path, 0.0, 0.0, self.world, self.world)
        return Layout(
            clients=list(self.clients),
            aps=list(self.aps),
            k=max(1, self.k),
            radius=self.radius,
            world=self.world,
            background=background,
        )

    def save(self, path: str) -> None:
        self.to_layout().save(path)
        self.path = path
        self.dirty = False

    def add_client(self, x: float, y: float) -> None:
        self.clients.append((x, y))
        self._changed()

    def add_ap(self, x: float, y: float) -> None:
        self.aps.append((x, y))
        self._changed()

    def move(self, kind: str, index: int, x: float, y: float) -> None:
        (self.clients if kind == "client" else self.aps)[index] = (x, y)
        self._changed()

    def remove(self, kind: str, index: int) -> None:
        if kind == "client":
            del self.clients[index]
        else:
            del self.aps[index]
        self._changed()

    def clear_result(self) -> None:
        """Drops the APs highlighted by the last solve; the layout itself is unchanged."""
        self.chosen = []
        self.covered = 0

    def coverage(self) -> list[list[int]]:
        """Which clients each AP serves under the current radius."""
        bounds = (0.0, 0.0, self.world, self.world)
        return [served_by(self.clients, ap, self.radius, bounds) for ap in self.aps]

    def _changed(self) -> None:
        # A previous solve no longer describes this layout, but it never dirtied the file.
        self.dirty = True
        self.clear_result()


def _fmt(n: float) -> str:
    return f"{n:.0f}" if float(n).is_integer() else f"{n:.1f}"


class App:
    """The tkinter window: canvas, toolbar and solver result view."""

    def __init__(self, root, state: EditorState):
        import tkinter as tk

        self.tk = tk
        self.root = root
        self.state = state
        self.mode = "client"
        self.drag: tuple[str, int] | None = None
        self.view: View | None = None
        self.photo = None
        self.background = None
        self._image_key: tuple[str, int] | None = None
        self._result_photo = None
        root.title("Wi-Fi AP placement")
        root.configure(bg=BG)

        toolbar = tk.Frame(root, bg=PANEL, padx=8, pady=6)
        toolbar.pack(side=tk.TOP, fill=tk.X)
        self.mode_buttons: dict[str, tk.Button] = {}
        for text, value, key in (("Clients [1]", "client", "1"), ("APs [2]", "ap", "2")):
            # A plain Button with a command, not a Radiobutton: Radiobutton passes its
            # variable's value to the command, which set_mode does not accept.
            button = tk.Button(
                toolbar, text=text, command=lambda v=value: self.set_mode(v),
                bg=PANEL, fg=INK, activebackground=AP_COLOR if value == "ap" else CLIENT_COLOR,
                activeforeground=BG, width=10, bd=0, pady=3,
            )
            button.pack(side=tk.LEFT, padx=2)
            self.mode_buttons[value] = button
            root.bind(key, lambda _e, v=value: self.set_mode(v))

        tk.Label(toolbar, text="  Radius", bg=PANEL, fg=INK).pack(side=tk.LEFT)
        self.radius_var = tk.DoubleVar(value=state.radius)
        self.radius_scale = tk.Scale(
            toolbar, from_=1, to=max(10, state.world), orient=tk.HORIZONTAL,
            variable=self.radius_var, command=self.on_radius,
            resolution=max(1, state.world / 500), length=200,
            bg=PANEL, fg=INK, troughcolor=BG, highlightthickness=0, showvalue=False,
        )
        self.radius_scale.pack(side=tk.LEFT, padx=4)
        self.radius_label = tk.Label(toolbar, text="", bg=PANEL, fg=INK, width=6)
        self.radius_label.pack(side=tk.LEFT)

        tk.Label(toolbar, text="k", bg=PANEL, fg=INK).pack(side=tk.LEFT, padx=(10, 2))
        self.k_var = tk.StringVar(value=str(state.k))
        self.k_var.trace_add("write", lambda *_: self.on_k())
        tk.Spinbox(
            toolbar, from_=1, to=999, width=5, textvariable=self.k_var,
            bg=BG, fg=INK, insertbackground=INK, buttonbackground=PANEL,
        ).pack(side=tk.LEFT)

        self.image_btn = tk.Button(toolbar, text="Image…", command=self.pick_image, **self._btn())
        self.image_btn.pack(side=tk.LEFT, padx=(12, 2))
        for text, cmd in (("Open", self.open_file), ("Save", self.save_file),
                          ("Solve", self.solve), ("Solve exact", self.solve_exact),
                          ("Undo all", self.new_layout)):
            tk.Button(toolbar, text=text, command=cmd, **self._btn()).pack(side=tk.LEFT, padx=2)

        body = tk.Frame(root, bg=BG)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.view_mode = True
        side = tk.Frame(body, bg=BG, padx=10, pady=10, width=280)
        side.pack(side=tk.RIGHT, fill=tk.Y)
        # Keep the sidebar width fixed instead of letting its labels widen it.
        side.pack_propagate(False)
        # The canvas takes the rest of the body; created after the sidebar so it gets it.
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tk.Label(side, text="Result", bg=BG, fg=INK, anchor="w").pack(fill=tk.X)
        self.result = tk.Label(side, bg=BG, fg=DIM, text="Solve to see the result", anchor="nw",
                               justify="left", wraplength=260)
        self.result.pack(fill=tk.X, pady=6)
        self.show_editor_btn = tk.Button(side, text="<< Back to editor", command=self.show_editor,
                                         **self._btn())
        self.show_editor_btn.pack(side=tk.BOTTOM, fill=tk.X)

        self.status = tk.Label(root, text="", bg=BG, fg=DIM, anchor="w", padx=10, pady=4)
        self.status.pack(side=tk.BOTTOM, fill=tk.X)

        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.canvas.bind("<Configure>", lambda _e: self.redraw())
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self.on_wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self.on_wheel(e, -1))
        root.bind("<Control-s>", lambda _e: self.save_file())
        root.bind("<Control-o>", lambda _e: self.open_file())
        root.bind("<Control-Return>", lambda _e: self.solve())
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.sync_controls()
        self.redraw()

    def _btn(self) -> dict:
        return dict(bg=PANEL, fg=INK, activebackground=BG, activeforeground=INK, bd=0, padx=8, pady=3)

    # --- state plumbing -------------------------------------------------------

    def sync_controls(self) -> None:
        self.radius_scale.configure(to=max(10, self.state.world))
        self.radius_var.set(self.state.radius)
        self.radius_label.configure(text=_fmt(self.state.radius))
        self.k_var.set(str(self.state.k))

    def set_mode(self, value: str) -> None:
        """Switches between placing clients and placing APs; the active button highlights."""
        self.mode = value
        for mode, button in self.mode_buttons.items():
            active = mode == value
            button.configure(
                fg=BG if active else INK,
                bg=AP_COLOR if (active and mode == "ap") else
                CLIENT_COLOR if active else PANEL,
            )

    def on_radius(self, _value=None) -> None:
        self.state.radius = max(1.0, float(self.radius_var.get()))
        self.radius_label.configure(text=_fmt(self.state.radius))
        self.redraw()

    def on_k(self) -> None:
        try:
            self.state.k = max(1, int(self.k_var.get()))
        except ValueError:
            pass

    def canvas_box(self) -> tuple[float, float, float, float]:
        w = max(1, self.canvas.winfo_width())
        h = max(1, self.canvas.winfo_height())
        pad = 12
        return (pad, pad, w - 2 * pad, h - 2 * pad)

    def world(self) -> tuple[float, float, float, float]:
        return (0.0, 0.0, self.state.world, self.state.world)

    def on_wheel(self, event, steps: int | None = None) -> None:
        """Wheel zoom: <Button-4>/<Button-5> give ±1 on X11, <MouseWheel> a delta."""
        if not self.view_mode or self.view is None:
            return
        if steps is None:
            steps = 1 if getattr(event, "delta", 0) > 0 else -1
        box = self.canvas_box()
        side = self.view.span(self.state.world) * (1.1 if steps > 0 else 1 / 1.1)
        max_side = max(box[2], box[3]) * 3
        side = min(max(side, min(box[2], box[3]) / 3), max_side)
        # Rebuild the view around the cursor so the point under it stays put.
        scale = side / self.state.world
        wx, wy = self.view.to_world(event.x, event.y)
        x0 = wx - (event.x - box[0]) / scale
        y0 = wy - (event.y - box[1]) / scale
        self.view = View(scale, box[0] - x0 * scale, box[1] - y0 * scale, x0, y0)
        self.redraw()

    # --- drawing --------------------------------------------------------------

    def redraw(self) -> None:
        if not self.view_mode:
            return
        c = self.canvas
        box = self.canvas_box()
        self.view = View.fit(box, self.world())
        c.delete("all")
        self._draw_background()
        self._draw_map_frame()
        self._draw_markers()
        self._draw_hover()
        self._update_status()

    def _draw_background(self) -> None:
        path = self.state.background_path
        if not path or not os.path.exists(path):
            return
        # Fit to the drawn map size rather than world units: tk scales images down with
        # nearest-neighbour sampling, which would band a photo.
        side = max(64, round(self.view.span(self.state.world)))
        key = (path, side)
        if key != self._image_key:
            self._image_key = key
            self.background = _fit_image(path, side)
            self.photo = ImageTk.PhotoImage(self.background, master=self.root)
        x0, y0 = self.view.to_px(0, 0)
        self.canvas.create_image(x0, y0, image=self.photo, anchor=self.tk.NW)

    def _draw_map_frame(self) -> None:
        x0, y0 = self.view.to_px(0, 0)
        side = self.view.span(self.state.world)
        self.canvas.create_rectangle(x0, y0, x0 + side, y0 + side, outline=GRID_COLOR, width=2)
        for v in range(0, int(self.state.world) + 1, max(1, int(self.state.world) // 10)):
            px, _ = self.view.to_px(v, 0)
            self.canvas.create_line(px, y0, px, y0 + side, fill="#ffffff", stipple="gray12")
            _, py = self.view.to_px(0, v)
            self.canvas.create_line(x0, py, x0 + side, py, fill="#ffffff", stipple="gray12")

    def _draw_markers(self) -> None:
        st = self.state
        served = st.coverage() if st.aps else []
        covered = {c for ids in served for c in ids}
        # Coverage discs first, so the markers sit on top of every ring.
        for i, (ax, ay) in enumerate(st.aps):
            px, py = self.view.to_px(ax, ay)
            r = self.view.span(st.radius)
            chosen = i in st.chosen
            self.canvas.create_oval(
                px - r, py - r, px + r, py + r,
                fill=AP_COLOR if chosen else "",
                stipple="gray12" if chosen else "",
                outline=CHOSEN_COLOR if chosen else AP_COLOR,
                width=CHOSEN_RING_PX if chosen else RING_PX,
            )
        for i, (cx, cy) in enumerate(st.clients):
            px, py = self.view.to_px(cx, cy)
            # Covered clients are drawn bigger, but every client stays solid green.
            r = CLIENT_PX * (2 if i in covered else 1)
            self.canvas.create_rectangle(px - r, py - r, px + r, py + r, fill=CLIENT_COLOR, outline="")
        for i, (ax, ay) in enumerate(st.aps):
            px, py = self.view.to_px(ax, ay)
            self.canvas.create_oval(px - AP_PX, py - AP_PX, px + AP_PX, py + AP_PX, fill=AP_COLOR, outline="")
            self.canvas.create_text(
                px, py + AP_PX + 10,
                text=str(i) + (f" ({len(served[i])})" if served else ""),
                fill=CLIENT_COLOR, font=("TkDefaultFont", 8),
            )

    def _draw_hover(self) -> None:
        last = getattr(self, "_hover", None)
        if not last:
            return
        px, py = last
        if self.mode == "ap":
            r = self.view.span(self.state.radius)
            self.canvas.create_oval(px - r, py - r, px + r, py + r,
                                    outline=HOVER_COLOR, dash=(6, 4), width=2)
            self.canvas.create_oval(px - AP_PX, py - AP_PX, px + AP_PX, py + AP_PX,
                                    fill="", outline=HOVER_COLOR, width=2)
        else:
            self.canvas.create_rectangle(px - CLIENT_PX, py - CLIENT_PX, px + CLIENT_PX, py + CLIENT_PX,
                                         outline=HOVER_COLOR, width=2)

    def _update_status(self) -> None:
        st = self.state
        n_clients = len(st.clients)
        reach = set(c for ids in st.coverage() for c in ids) if st.aps else set()
        word = "client" if self.mode == "client" else "AP"
        msg = (f"Click to place a {word}. Drag to move, right-click to delete.  "
               f"{len(reach)} of {n_clients} clients reachable · {len(st.aps)} APs · "
               f"radius {_fmt(st.radius)} · k {st.k}")
        if st.path:
            msg = f"{os.path.basename(st.path)}{' *' if st.dirty else ''}  —  {msg}"
        self.status.configure(text=msg)
        self.root.title(f"Wi-Fi AP placement — {os.path.basename(st.path) if st.path else 'untitled'}")

    # --- mouse ----------------------------------------------------------------

    def _event_world(self, event) -> tuple[float, float]:
        return self.view.to_world(event.x, event.y)

    def _hit(self, event) -> tuple[str, int] | None:
        """The existing marker under the cursor, preferring the kind being placed.

        Placing an AP on top of a client is the common case (the AP is where the client
        is served), so the active mode's markers win, then APs over clients.
        """
        order = (("ap", "client") if self.mode == "ap" else ("client", "ap"))
        for kind in order:
            points = self.state.aps if kind == "ap" else self.state.clients
            for i, (x, y) in enumerate(points):
                px, py = self.view.to_px(x, y)
                if (px - event.x) ** 2 + (py - event.y) ** 2 <= GRAB_PX ** 2:
                    return kind, i
        return None

    def on_press(self, event) -> None:
        if not self.view_mode:
            return
        self.canvas.focus_set()
        hit = self._hit(event)
        if hit is not None:
            self.drag = hit
            return
        x, y = self._event_world(event)
        if self.mode == "ap":
            self.state.add_ap(x, y)
        else:
            self.state.add_client(x, y)
        self.redraw()

    def on_drag(self, event) -> None:
        if self.drag is None:
            return
        x, y = self._event_world(event)
        self.state.move(self.drag[0], self.drag[1], x, y)
        self._hover = None
        self.redraw()

    def on_release(self, _event) -> None:
        self.drag = None

    def on_right_click(self, event) -> None:
        hit = self._hit(event)
        if hit is not None:
            self.state.remove(*hit)
            self.redraw()

    def on_motion(self, event) -> None:
        if self.view_mode and self.drag is None:
            self._hover = (event.x, event.y)
            self.redraw()

    # --- files ----------------------------------------------------------------

    def pick_image(self) -> None:
        from tkinter import filedialog, messagebox

        path = filedialog.askopenfilename(
            title="Choose a map image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("All files", "*")],
        )
        if not path:
            return
        try:
            self.load_image(path, confirm=True)
        except OSError as exc:
            messagebox.showerror("Image", f"Could not open {path}: {exc}")

    def load_image(self, path: str, confirm: bool = False) -> None:
        """Swaps in a map image, keeping markers lined up on the same part of the map."""
        from tkinter import messagebox

        with Image.open(path) as im:
            size = im.size
        rescale = True
        if confirm and (self.state.clients or self.state.aps):
            rescale = messagebox.askokcancel(
                "Replace image",
                "The new image rescales the map. Keep the placed markers (scaled to fit) "
                "or cancel to keep the current image?",
            )
            if not rescale:
                return
        self.state.use_image(path, size, rescale)
        self.show_editor()
        self.sync_controls()
        self.redraw()

    def open_file(self) -> None:
        from tkinter import filedialog, messagebox

        path = filedialog.askopenfilename(title="Open layout", filetypes=[("JSON layout", "*.json")])
        if not path:
            return
        try:
            layout = Layout.load(path)
        except LayoutError as exc:
            messagebox.showerror("Open layout", str(exc))
            return
        self.state.load(layout)
        self.state.path = path
        self.show_editor()
        self.sync_controls()
        if not (self.state.background_path and os.path.exists(self.state.background_path)):
            self.state.background_path = None
        self.redraw()

    def new_layout(self) -> None:
        from tkinter import messagebox

        if self.state.dirty and not messagebox.askokcancel(
            "Clear", "Discard placed markers and start over?"
        ):
            return
        keep_bg, world, radius = self.state.background_path, self.state.world, self.state.radius
        self.state.clients = []
        self.state.aps = []
        self.state.chosen = []
        self.state.covered = 0
        self.state.background_path = keep_bg
        self.state.world = world
        self.state.radius = radius
        self.state.dirty = False
        self.redraw()

    def save_file(self) -> str | None:
        from tkinter import filedialog, messagebox

        path = self.state.path
        if not path:
            path = filedialog.asksaveasfilename(
                title="Save layout", defaultextension=".json", filetypes=[("JSON layout", "*.json")]
            )
            if not path:
                return None
        try:
            self.state.save(path)
        except OSError as exc:
            messagebox.showerror("Save layout", f"Could not write {path}: {exc}")
            return None
        self._update_status()
        return path

    # --- solving --------------------------------------------------------------

    def solve(self) -> int:
        """Runs the default greedy solver on the current layout and shows the result."""
        return self.run_solver(GENERIC_SOLVE)

    def solve_exact(self) -> int:
        """Runs the exhaustive solver; it can take a long time on many candidate APs."""
        return self.run_solver(EXACT_SOLVE, exact=True)

    def run_solver(self, algo: str, exact: bool = False) -> int:
        """Saves to a temp copy, runs the CLI on it, and shows the rendered PNG.

        The result is shown here only: the layout file keeps its inputs, so its text is
        not rewritten by a solve.
        """
        from tkinter import messagebox

        st = self.state
        if not st.clients:
            messagebox.showinfo("Solve", "Place some clients first.")
            return 1
        if not st.aps:
            messagebox.showinfo("Solve", "Place some candidate APs first.")
            return 1
        if exact:
            subsets = combinations_up_to(len(st.aps), max(1, st.k))
            if not messagebox.askokcancel(
                "Solve exact",
                f"Exhaustive search scores {subsets:,} subsets of the {len(st.aps)} "
                f"candidate APs to prove the optimum, which can take a very long time.\n\n"
                "Continue?",
            ):
                return 1
        directory = os.path.dirname(os.path.abspath(st.path)) if st.path else None
        fd, layout_path = tempfile.mkstemp(suffix=".json", dir=directory)
        os.close(fd)
        png_path = os.path.splitext(layout_path)[0] + ".png"
        try:
            st.to_layout().save(layout_path)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = solve_cli(["--layout", layout_path, "--algo", algo, "-o", png_path])
            if rc != 0:
                messagebox.showerror(
                    "Solve", f"The solver reported an error:\n\n{out.getvalue().strip()}"
                )
                return rc
            return self.show_result(png_path, algo, out.getvalue())
        finally:
            for p in (layout_path, png_path):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def show_result(self, png: str, algo: str, output: str) -> int:
        """Shows the solver's PNG, and remembers which APs it picked for the editor."""
        self.view_mode = False
        self.canvas.delete("all")
        self._show_canvas_image(png)
        summary = self._solver_summary(output)
        picked = summary["aps"]
        self.state.chosen = picked
        self.state.covered = summary["covered"]
        note = summary["note"] or "Selected APs are ringed in the map image."
        self.result.configure(
            text=(f"{summary['label']}\n"
                  f"{summary['covered']} of {summary['clients']} clients covered\n"
                  f"APs: {', '.join(str(c) for c in picked) or 'none'}\n\n{note}")
        )
        self.show_editor_btn.pack(side=self.tk.BOTTOM, fill=self.tk.X)
        self._update_status()
        return 0

    def _solver_summary(self, output: str) -> dict:
        """Reads the solver's printed result line, e.g. "Greedy: 8/12 clients  APs [0, 2]"."""
        lines = [line for line in output.splitlines() if line.strip()]
        summary = {"label": "", "covered": 0, "clients": 0, "aps": [], "note": ""}
        for i, line in enumerate(lines):
            if "clients  APs" not in line:
                continue
            label, _, rest = line.partition(":")
            covered, _, rest = rest.partition("/")
            clients, _, aps = rest.partition(" clients")
            try:
                summary.update(
                    label=label.strip(),
                    covered=int(covered.strip()),
                    clients=int(clients.strip()),
                    aps=json.loads(aps.split("APs", 1)[1].strip()),
                )
            except (IndexError, TypeError, ValueError):
                # An unexpected line: keep the zeroes rather than fail the whole solve.
                pass
            # An incomplete exact run ends with its "stopped after ..." note below "wrote".
            tail = [line.strip() for line in lines[1:] if not line.startswith("wrote ")]
            if label.strip() == "Exact" and not tail:
                summary["note"] = "Optimum proven by exhaustive search."
            elif tail:
                summary["note"] = tail[-1]
            break
        return summary

    def _show_canvas_image(self, png: str) -> None:
        """Draws `png` centred in the canvas, scaled down to fit if it is too big."""
        self.root.update_idletasks()
        box = self.canvas_box()
        fit = (max(1, int(box[2] + 8)), max(1, int(box[3] + 8)))
        with Image.open(png) as im:
            im.thumbnail(fit, Image.Resampling.LANCZOS)
            self._result_photo = ImageTk.PhotoImage(im.copy(), master=self.root)
        self.canvas.create_image(box[0], box[1], image=self._result_photo, anchor=self.tk.NW)

    def show_editor(self) -> None:
        self.view_mode = True
        self.show_editor_btn.pack_forget()
        self.result.configure(text="Solve to see the result")
        self.redraw()

    def on_close(self) -> None:
        from tkinter import messagebox

        if self.state.dirty and not messagebox.askokcancel(
            "Quit", "Unsaved changes will be lost. Quit anyway?"
        ):
            return
        self.root.destroy()


def _fit_image(path: str, side: int) -> Image.Image:
    """Loads the map image as a `side`-square tile and dims it like the renderer does."""
    with Image.open(path) as src:
        tile = ImageOps.fit(src.convert("RGB"), (side, side), Image.Resampling.LANCZOS)
    shade = Image.new("RGB", tile.size, (18, 20, 24))
    return Image.blend(tile, shade, 0.55)


def _image_size(path: str) -> tuple[int, int]:
    with Image.open(path) as im:
        return im.size


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="max-fi-gui",
        description="Place Wi-Fi clients and candidate APs on a map, then solve them with `max-fi`.",
    )
    p.add_argument("layout", nargs="?", help="layout JSON to open")
    p.add_argument("--image", default=None, help="map image to use when no layout is given")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not HAVE_TK:
        print(
            "error: tkinter is not available; install it (e.g. python3-tk) and run again",
            file=sys.stderr,
        )
        return 2
    import tkinter as tk

    layout = None
    if args.layout:
        try:
            layout = Layout.load(args.layout)
        except LayoutError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    state = EditorState(layout)
    if args.layout:
        state.path = args.layout
    if args.image and args.image != state.background_path:
        try:
            state.use_image(args.image, _image_size(args.image), rescale=layout is not None)
        except OSError as exc:
            print(f"error: cannot open image {args.image}: {exc}", file=sys.stderr)
            return 2

    root = tk.Tk()
    root.geometry("1200x820")
    App(root, state)
    root.mainloop()
    return 0
