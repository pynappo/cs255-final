"""Draws a solved instance to PNG: grid, coverage discs, numbered APs, coverage text.

Clients inside a chosen ap's disc are drawn bright and every other client dim, so the
covered set is visible at a glance.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .layout import HAND_PLACED
from .types import Instance

_PAD = 28
#: Room on the right for AP numbers that sit at the map's edge.
_RIGHT_GUTTER = 72
#: Space the caption band must always offer, even if nothing is drawn in it.
_CAPTION_MIN_PX = 200
#: Room for both legend rows; the first row starts level with the caption band's end.
_LEGEND_PX = 300
#: Line advance for the title font.
_LINE_PX = 70
#: Vertical room the optional note line needs, including its gap above the title.
_NOTE_PX = 64
#: The optional note line under the title is set smaller than the title itself.
_NOTE_FONT_PX = 32
#: Hand-placed layouts are usually viewed as a small tile, so their origin stays readable.
_HAND_PLACED_FONT_PX = 40
#: Title size in pixels. 60 px fills the frame at the default 1600 px width, but the unit
#: labels ("APs", "·") read as lowercase once the image is scaled below ~40 px, so
#: narrower frames draw a smaller title.
_TITLE_FONT_PX = 60
#: Frames at least this wide use the full title size.
_FULL_TITLE_WIDTH = 1500
_SMALL_TITLE_FONT_PX = 30
#: Space under the last caption line before the legend starts.
_CAPTION_GAP_PX = 40
_GRID_STEP = 100

#: Client colours: pale green where a chosen AP covers it, dim blue where not.
COVERED_CLIENT = (234, 251, 231)
UNCOVERED_CLIENT = (64, 83, 107)
#: An uncovered client sits on a thin ring in this colour so it reads against the map.
UNCOVERED_RING = (96, 122, 150)

PICKED_EDGE = (11, 15, 20)
UNPICKED_FILL = (26, 36, 51)
UNPICKED_EDGE = (111, 130, 154)

LEGEND = [
    ("AP (chosen)", "ap"),
    ("AP (not chosen)", "unpicked"),
    ("client (covered)", "dot-covered"),
    ("client (uncovered)", "dot-uncovered"),
]


@dataclass
class Plan:
    """One algorithm's answer, ready to draw."""

    label: str
    chosen: list[int]
    covered: int
    color: tuple[int, int, int]


def covered_clients(inst: Instance, chosen: list[int]) -> bytearray:
    """Flags, indexed by client id, that are 1 when a chosen AP's disc covers them."""
    flags = bytearray(inst.universe_size)
    for sid in chosen:
        for c in inst.aps[sid].clients:
            flags[c] = 1
    return flags


def render_png(
    inst: Instance,
    plan: Plan,
    out: str,
    caption: str = "",
    width: int = 1600,
    background: str | None = None,
) -> str:
    """Renders `inst` with `plan`'s APs and writes a PNG to `out`.

    `background` is a path to an image covering the whole map (a floor plan, say); it is
    scaled to the map and drawn under the grid.
    """
    img = render_frame(inst, plan, caption=caption, width=width, background=background)
    img.save(out)
    return out


def render_frame(
    inst: Instance,
    plan: Plan,
    caption: str = "",
    width: int = 1600,
    changed: int | None = None,
    title: str | None = None,
    background: str | None = None,
):
    """Builds one frame of the map; the building block shared by PNG and GIF output.

    `changed` is an AP id to ring as the step that just happened, `title` overrides the
    plan label line, so a frame can say "step 2 of 3" instead of a final total, and
    `background` is an image file stretched over the map beneath the grid.
    """
    # The right gutter reserves room for edge labels, so centring the map needs an equal
    # left inset; the content (map plus gutter) is balanced across the image instead.
    map_px = width - 2 * _PAD - _RIGHT_GUTTER
    left = _PAD + _RIGHT_GUTTER // 2
    caption_px = _caption_px(inst, plan, caption, title, width)
    # Small images get a smaller title so its words stay readable at their own size.
    title_px = _TITLE_FONT_PX if width >= _FULL_TITLE_WIDTH else _SMALL_TITLE_FONT_PX
    height = _PAD + map_px + _caption_band(inst, plan, caption, title) + _LEGEND_PX + _PAD
    img = Image.new("RGB", (width, height), (18, 20, 24))
    draw = ImageDraw.Draw(img, "RGBA")
    font = _font(title_px)
    small = _font(caption_px)
    scale = map_px / inst.world

    def px(x: float, y: float) -> tuple[float, float]:
        return (left + x * scale, _PAD + y * scale)

    if background:
        img.paste(_background_tile(background, map_px), (round(left), _PAD))
    _draw_grid(draw, inst, scale, px)
    chosen = set(plan.chosen)
    covered = covered_clients(inst, plan.chosen)

    # Faint disc outlines keep the coverage radius legible without implying coverage.
    for s in inst.aps:
        x, y = px(s.x, s.y)
        if s.id not in chosen:
            r = inst.radius * scale
            draw.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255, 20), width=1)

    for s in inst.aps:
        x, y = px(s.x, s.y)
        pick = s.id in chosen
        if not pick:
            continue
        r = inst.radius * scale
        draw.ellipse(
            [x - r, y - r, x + r, y + r],
            fill=(*plan.color, 40),
            outline=(*plan.color, 230),
            width=3,
        )
        if s.id == changed:
            # A halo outside the coverage disc marks the AP added on this step.
            draw.ellipse(
                [x - r - 7, y - r - 7, x + r + 7, y + r + 7], outline=(*plan.color, 255), width=4
            )

    _draw_clients(draw, inst, covered, scale)
    _draw_aps(draw, inst, chosen, plan, px, small, changed)
    band = _caption_band(inst, plan, caption, title, caption_px)
    _draw_caption(draw, inst, plan, caption, font, small, map_px, title)
    _draw_legend(draw, plan, small, map_px, band)
    return img


def render_gif(
    inst: Instance,
    frames: list[tuple[Plan, int | None, str]],
    out: str,
    duration_ms: int = 3000,
    width: int = 1600,
    background: str | None = None,
) -> str:
    """Writes an animated GIF; each entry is (plan, AP to highlight, title line)."""
    images = [
        render_frame(inst, plan, width=width, changed=changed, title=title, background=background)
        for plan, changed, title in frames
    ]
    if not images:
        raise ValueError("render_gif needs at least one frame")
    # One shared palette, built from the first frame, keeps colours from shifting between
    # frames the way a per-frame convert("P") would.
    images[0].save(
        out,
        save_all=True,
        append_images=images[1:],
        duration=duration_ms,
        loop=0,
        disposal=2,
        optimize=True,
    )
    return out


def _background_tile(path: str, map_px: int) -> Image.Image:
    """Loads `path`, crops it for an odd map size, and fits it to the map square."""
    with Image.open(path) as src:
        tile = ImageOps.fit(
            src.convert("RGB"), (map_px, map_px), Image.Resampling.LANCZOS, centering=(0.5, 0.5)
        )
    # Dim the image so the coverage overlay keeps its contrast over busy photos.
    shade = Image.new("RGB", tile.size, (18, 20, 24))
    return Image.blend(tile, shade, 0.45)


def _diamond(x: float, y: float, r: float) -> list[tuple[float, float]]:
    """Square rotated 45 degrees: clients are diamonds so they never read as APs."""
    return [(x, y - r), (x + r, y), (x, y + r), (x - r, y)]


def _draw_clients(draw, inst: Instance, covered: bytearray, scale: float) -> None:
    """Diamonds for clients: bright where a chosen disc covers them, dim ringed where not."""
    r_in = 15.5
    r_out = 14.0
    for i, (cx, cy) in enumerate(zip(inst.clients_x, inst.clients_y)):
        x = _PAD + cx * scale
        y = _PAD + cy * scale
        if covered[i]:
            draw.polygon(_diamond(x, y, r_in), fill=(*COVERED_CLIENT, 235))
        else:
            draw.polygon(_diamond(x, y, r_out), fill=UNCOVERED_CLIENT, outline=UNCOVERED_RING)


def _draw_aps(
    draw, inst: Instance, chosen: set[int], plan: Plan, px, font, changed: int | None = None
) -> None:
    """Numbered discs for every candidate AP, chosen ones filled with the plan colour."""
    for s in inst.aps:
        x, y = px(s.x, s.y)
        if s.id in chosen:
            draw.ellipse([x - 18, y - 18, x + 18, y + 18], fill=PICKED_EDGE)
            draw.ellipse([x - 15, y - 15, x + 15, y + 15], fill=plan.color)
            _label(draw, s.id, x + 21, y - 18, _font(26), halo=(11, 15, 20), ink=(240, 246, 250))
        else:
            draw.ellipse([x - 11, y - 11, x + 11, y + 11], fill=UNPICKED_FILL, outline=UNPICKED_EDGE)
            _label(draw, s.id, x + 17, y - 16, _font(20), halo=(18, 20, 24), ink=(150, 160, 174))


def _caption_px(inst: Instance, plan: Plan, caption: str, title: str | None, width: int) -> int:
    """Size of the small line under the title.

    A hand-placed layout says "hand-placed layout" where generated ones show a seed; that
    longer text is the tile's least prominent type, so it keeps a larger size to stay
    legible when the tile is scaled down.
    """
    if caption:
        return _NOTE_FONT_PX
    if inst.description == HAND_PLACED and width >= _FULL_TITLE_WIDTH:
        return _HAND_PLACED_FONT_PX
    return _NOTE_FONT_PX


def _caption_band(
    inst: Instance, plan: Plan, caption: str, title: str | None, small_px: int = _NOTE_FONT_PX
) -> int:
    """Pixels the caption band needs: one line per wrapped title line, plus the note."""
    needed = 14 + len(_caption_lines(inst, plan, title)) * _LINE_PX
    if caption:
        needed += _NOTE_PX
    # Text hangs below its line's advance, so the gap under the last line is explicit.
    return max(14 + _CAPTION_MIN_PX, needed + _CAPTION_GAP_PX)


def _caption_lines(inst: Instance, plan: Plan, title: str | None) -> list[str]:
    """The wrapped title line(s) shared by drawing and height reservation.

    `plan` is unused but kept so drawing and reservation take the same arguments.
    """
    if title:
        return _wrap(title)
    # A hand-placed layout has no seed to report, so it describes itself instead.
    origin = inst.description or f"seed {inst.seed}"
    return _wrap(
        f"{plan.label}: {plan.covered} of {inst.universe_size} reachable clients covered"
        f"  ·  k = {inst.k} of {inst.n} APs  ·  radius {inst.radius:g}  ·  {origin}"
    )


def _draw_caption(
    draw, inst: Instance, plan: Plan, caption: str, font, small, map_px: int, title: str | None = None
) -> None:
    y = _PAD + map_px + 14
    for line in _caption_lines(inst, plan, title):
        draw.text((_PAD, y), line, font=font, fill=(232, 236, 242))
        y += _LINE_PX
    if caption:
        # Always on its own line: sharing a line with a wrapped title would overlap it.
        draw.text((_PAD, y + 10), caption, font=small, fill=(150, 156, 166))


def _wrap(line: str, limit: int = 52) -> list[str]:
    """Splits a caption on its ' · ' separators so it fits the image width."""
    out: list[str] = []
    current = ""
    for part in line.split("  ·  "):
        candidate = part if not current else f"{current}  ·  {part}"
        if len(candidate) > limit and current:
            out.append(current)
            current = part
        else:
            current = candidate
    if current:
        out.append(current)
    return out


def _draw_legend(draw, plan: Plan, font, map_px: int, band: int) -> None:
    """Key for the four marker styles, laid out two per row under the caption."""
    y = _PAD + map_px + band + 14
    legend_font = _font(56)
    per_row = (len(LEGEND) + 1) // 2
    for row, group in enumerate((LEGEND[:per_row], LEGEND[per_row:])):
        x = _PAD
        for text, kind in group:
            x = _legend_item(draw, x, y + row * 92, kind, text, plan, legend_font) + 92


def _legend_item(draw, x: float, y: float, kind: str, text: str, plan: Plan, font) -> float:
    """Draws one legend entry at (x, y) and returns the x of its right edge."""
    if kind == "ap":
        draw.ellipse([x, y - 18, x + 36, y + 18], fill=plan.color, outline=PICKED_EDGE, width=4)
        x += 52
    elif kind == "unpicked":
        draw.ellipse([x + 6, y - 14, x + 34, y + 14], fill=UNPICKED_FILL, outline=UNPICKED_EDGE, width=3)
        x += 52
    elif kind == "dot-covered":
        draw.polygon(_diamond(x + 24, y, 14), fill=(*COVERED_CLIENT, 235))
        x += 52
    elif kind == "dot-uncovered":
        draw.polygon(_diamond(x + 24, y, 14), fill=UNCOVERED_CLIENT, outline=UNCOVERED_RING)
        x += 52
    else:
        draw.ellipse([x + 6, y - 14, x + 34, y + 14], fill=UNCOVERED_CLIENT, outline=UNCOVERED_RING)
        x += 52
    draw.text((x, y - 34), text, font=font, fill=(196, 202, 212))
    return x + draw.textlength(text, font=font)


def _draw_grid(draw, inst: Instance, scale: float, px) -> None:
    """Faint sub-grid plus axis labels in world units."""
    # Axis ticks stay small: at caption size they would collide with the AP markers.
    small = _font(20)
    left, _top = px(0, 0)
    side = inst.world * scale
    for v in range(0, int(inst.world) + 1, _GRID_STEP):
        x, y = px(v, v)
        draw.line([(x, _PAD), (x, _PAD + side)], fill=(255, 255, 255, 40), width=2)
        draw.line([(left, y), (left + side, y)], fill=(255, 255, 255, 40), width=2)
        if v % 200 == 0:
            draw.text((left - 24, y - 10), str(v), font=small, fill=(110, 116, 126))


def _font(size: int):
    for name in ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _label(draw, text: int, x: float, y: float, font, halo, ink) -> None:
    """Draws an AP number with a halo so it stays readable over any disc."""
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        draw.text((x + dx, y + dy), str(text), font=font, fill=halo)
    draw.text((x, y), str(text), font=font, fill=ink)


__all__ = ["Plan", "render_png", "covered_clients", "LEGEND"]
