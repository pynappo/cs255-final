"""Draws a solved instance to PNG: grid, coverage discs, numbered sites, coverage text.

Clients inside a chosen site's disc are drawn bright and every other client dim, so the
covered set is visible at a glance.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from .types import Instance

_PAD = 28
#: Room on the right for site numbers that sit at the map's edge.
_RIGHT_GUTTER = 72
_CAPTION_PX = 200
_LEGEND_PX = 168
#: Line advance for the 60 px caption font.
_LINE_PX = 70
_GRID_STEP = 100

#: Client colours: pale green where a chosen site covers it, dim blue where not.
COVERED_CLIENT = (234, 251, 231)
UNCOVERED_CLIENT = (64, 83, 107)
#: An uncovered client sits on a thin ring in this colour so it reads against the map.
UNCOVERED_RING = (96, 122, 150)

PICKED_EDGE = (11, 15, 20)
UNPICKED_FILL = (26, 36, 51)
UNPICKED_EDGE = (111, 130, 154)

LEGEND = [
    ("site (chosen)", "site"),
    ("site (not chosen)", "unpicked"),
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
    """Flags, indexed by client id, that are 1 when a chosen site's disc covers them."""
    flags = bytearray(inst.universe_size)
    for sid in chosen:
        for c in inst.sites[sid].clients:
            flags[c] = 1
    return flags


def render_png(
    inst: Instance,
    plan: Plan,
    out: str,
    caption: str = "",
    width: int = 1600,
) -> str:
    """Renders `inst` with `plan`'s sites and writes a PNG to `out`."""
    img = render_frame(inst, plan, caption=caption, width=width)
    img.save(out)
    return out


def render_frame(
    inst: Instance,
    plan: Plan,
    caption: str = "",
    width: int = 1600,
    changed: int | None = None,
    title: str | None = None,
):
    """Builds one frame of the map; the building block shared by PNG and GIF output.

    `changed` is a site id to ring as the step that just happened, and `title` overrides
    the plan label line, so a frame can say "step 2 of 3" instead of a final total.
    """
    # The right gutter reserves room for edge labels, so centring the map needs an equal
    # left inset; the content (map plus gutter) is balanced across the image instead.
    map_px = width - 2 * _PAD - _RIGHT_GUTTER
    left = _PAD + _RIGHT_GUTTER // 2
    height = _PAD + map_px + _CAPTION_PX + _LEGEND_PX + _PAD
    img = Image.new("RGB", (width, height), (18, 20, 24))
    draw = ImageDraw.Draw(img, "RGBA")
    font = _font(60)
    small = _font(40)
    scale = map_px / inst.world

    def px(x: float, y: float) -> tuple[float, float]:
        return (left + x * scale, _PAD + y * scale)

    _draw_grid(draw, inst, scale, px)
    chosen = set(plan.chosen)
    covered = covered_clients(inst, plan.chosen)

    # Faint disc outlines keep the coverage radius legible without implying coverage.
    for s in inst.sites:
        x, y = px(s.x, s.y)
        if s.id not in chosen:
            r = inst.radius * scale
            draw.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255, 20), width=1)

    for s in inst.sites:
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
            # A halo outside the coverage disc marks the site added on this step.
            draw.ellipse(
                [x - r - 7, y - r - 7, x + r + 7, y + r + 7], outline=(*plan.color, 255), width=4
            )

    _draw_clients(draw, inst, covered, scale)
    _draw_sites(draw, inst, chosen, plan, px, small, changed)
    _draw_caption(draw, inst, plan, caption, font, small, map_px, title)
    _draw_legend(draw, plan, small, map_px)
    return img


def render_gif(
    inst: Instance,
    frames: list[tuple[Plan, int | None, str]],
    out: str,
    duration_ms: int = 900,
    width: int = 1600,
) -> str:
    """Writes an animated GIF; each entry is (plan, site to highlight, title line)."""
    images = [render_frame(inst, plan, width=width, changed=changed, title=title) for plan, changed, title in frames]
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


def _diamond(x: float, y: float, r: float) -> list[tuple[float, float]]:
    """Square rotated 45 degrees: clients are diamonds so they never read as sites."""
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


def _draw_sites(
    draw, inst: Instance, chosen: set[int], plan: Plan, px, font, changed: int | None = None
) -> None:
    """Numbered discs for every candidate, chosen ones filled with the plan colour."""
    for s in inst.sites:
        x, y = px(s.x, s.y)
        if s.id in chosen:
            draw.ellipse([x - 18, y - 18, x + 18, y + 18], fill=PICKED_EDGE)
            draw.ellipse([x - 15, y - 15, x + 15, y + 15], fill=plan.color)
            _label(draw, s.id, x + 21, y - 18, _font(26), halo=(11, 15, 20), ink=(240, 246, 250))
        else:
            draw.ellipse([x - 11, y - 11, x + 11, y + 11], fill=UNPICKED_FILL, outline=UNPICKED_EDGE)
            _label(draw, s.id, x + 17, y - 16, _font(20), halo=(18, 20, 24), ink=(150, 160, 174))


def _draw_caption(
    draw, inst: Instance, plan: Plan, caption: str, font, small, map_px: int, title: str | None = None
) -> None:
    top = _PAD + map_px + 14
    lines = _wrap(title or (
        f"{plan.label}: {plan.covered} of {inst.universe_size} reachable clients covered"
        f"  ·  k = {inst.k} of {inst.n} sites  ·  radius {inst.radius:g}  ·  seed {inst.seed}"
    ))
    y = top
    for line in lines:
        draw.text((_PAD, y), line, font=font, fill=(232, 236, 242))
        y += _LINE_PX
    if caption:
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


def _draw_legend(draw, plan: Plan, font, map_px: int) -> None:
    """Key for the four marker styles, laid out left to right under the caption."""
    y = _PAD + map_px + _CAPTION_PX + 2
    # Two pairs rather than one long row, so a 15 px font stays legible.
    per_row = (len(LEGEND) + 1) // 2
    for row, group in enumerate((LEGEND[:per_row], LEGEND[per_row:])):
        x = _PAD
        for text, kind in group:
            x = _legend_item(draw, x, y + row * 66, kind, text, plan, font) + 66


def _legend_item(draw, x: float, y: float, kind: str, text: str, plan: Plan, font) -> float:
    """Draws one legend entry at (x, y) and returns the x of its right edge."""
    if kind == "site":
        draw.ellipse([x, y - 13, x + 26, y + 13], fill=plan.color, outline=PICKED_EDGE, width=3)
        x += 40
    elif kind == "unpicked":
        draw.ellipse([x + 4, y - 10, x + 24, y + 10], fill=UNPICKED_FILL, outline=UNPICKED_EDGE, width=2)
        x += 40
    elif kind == "dot-covered":
        draw.polygon(_diamond(x + 17, y, 10), fill=(*COVERED_CLIENT, 235))
        x += 40
    elif kind == "dot-uncovered":
        draw.polygon(_diamond(x + 17, y, 10), fill=UNCOVERED_CLIENT, outline=UNCOVERED_RING)
        x += 40
    else:
        draw.ellipse([x + 4, y - 10, x + 24, y + 10], fill=UNCOVERED_CLIENT, outline=UNCOVERED_RING)
        x += 40
    draw.text((x, y - 24), text, font=font, fill=(196, 202, 212))
    return x + draw.textlength(text, font=font)


def _draw_grid(draw, inst: Instance, scale: float, px) -> None:
    """Faint sub-grid plus axis labels in world units."""
    # Axis ticks stay small: at caption size they would collide with the site markers.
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
    """Draws a site number with a halo so it stays readable over any disc."""
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        draw.text((x + dx, y + dy), str(text), font=font, fill=halo)
    draw.text((x, y), str(text), font=font, fill=ink)


__all__ = ["Plan", "render_png", "covered_clients", "LEGEND"]
