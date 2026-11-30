"""Draws a solved instance to PNG: grid, coverage discs, numbered sites, coverage text.

Clients inside a chosen site's disc are drawn bright and every other client dim, so the
covered set is visible at a glance.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from .types import Instance

_PAD = 28
_CAPTION_PX = 100
_LEGEND_PX = 84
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
    ("chosen site, with its coverage disc", "site"),
    ("candidate site not chosen", "unpicked"),
    ("client inside a chosen disc (covered)", "dot-covered"),
    ("client outside every disc (uncovered)", "dot-uncovered"),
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
    map_px = width - 2 * _PAD
    height = _PAD + map_px + _CAPTION_PX + _LEGEND_PX + _PAD
    img = Image.new("RGB", (width, height), (18, 20, 24))
    draw = ImageDraw.Draw(img, "RGBA")
    font = _font(30)
    small = _font(20)
    scale = map_px / inst.world

    def px(x: float, y: float) -> tuple[float, float]:
        return (_PAD + x * scale, _PAD + y * scale)

    _draw_grid(draw, inst, scale, px)
    chosen = set(plan.chosen)
    covered = covered_clients(inst, plan.chosen)

    for s in inst.sites:
        x, y = px(s.x, s.y)
        pick = s.id in chosen
        r = inst.radius * scale
        draw.ellipse(
            [x - r, y - r, x + r, y + r],
            fill=(*plan.color, 40) if pick else None,
            outline=(*plan.color, 230) if pick else (255, 255, 255, 34),
            width=3 if pick else 1,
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


def _draw_clients(draw, inst: Instance, covered: bytearray, scale: float) -> None:
    """Pale dots for clients inside a chosen disc, dim ringed dots for the rest."""
    r_in = 5.5
    r_out = 5.0
    for i, (cx, cy) in enumerate(zip(inst.clients_x, inst.clients_y)):
        x = _PAD + cx * scale
        y = _PAD + cy * scale
        if covered[i]:
            draw.ellipse([x - r_in, y - r_in, x + r_in, y + r_in], fill=(*COVERED_CLIENT, 235))
        else:
            draw.ellipse([x - r_out, y - r_out, x + r_out, y + r_out], fill=UNCOVERED_CLIENT)
            draw.ellipse([x - r_out - 2.0, y - r_out - 2.0, x + r_out + 2.0, y + r_out + 2.0], outline=UNCOVERED_RING, width=2)


def _draw_sites(
    draw, inst: Instance, chosen: set[int], plan: Plan, px, font, changed: int | None = None
) -> None:
    """Numbered discs for every candidate, chosen ones filled with the plan colour."""
    for s in inst.sites:
        x, y = px(s.x, s.y)
        if s.id in chosen:
            draw.ellipse([x - 9, y - 9, x + 9, y + 9], fill=PICKED_EDGE)
            draw.ellipse([x - 7.5, y - 7.5, x + 7.5, y + 7.5], fill=plan.color)
            _label(draw, s.id, x + 11, y - 10, font, halo=(11, 15, 20), ink=(240, 246, 250))
        else:
            draw.ellipse([x - 5.5, y - 5.5, x + 5.5, y + 5.5], fill=UNPICKED_FILL, outline=UNPICKED_EDGE)
            _label(draw, s.id, x + 9, y - 9, font, halo=(18, 20, 24), ink=(150, 160, 174))


def _draw_caption(
    draw, inst: Instance, plan: Plan, caption: str, font, small, map_px: int, title: str | None = None
) -> None:
    top = _PAD + map_px + 14
    head = title or (
        f"{plan.label}: {plan.covered} of {inst.universe_size} reachable clients covered"
        f"  ·  k = {inst.k} of {inst.n} sites  ·  radius {inst.radius:g}  ·  seed {inst.seed}"
    )
    draw.text((_PAD, top), head, font=font, fill=(232, 236, 242))
    if caption:
        draw.text((_PAD, top + 42), caption, font=small, fill=(150, 156, 166))


def _draw_legend(draw, plan: Plan, font, map_px: int) -> None:
    """Key for the four marker styles, laid out left to right under the caption."""
    y = _PAD + map_px + _CAPTION_PX + 2
    # Two pairs rather than one long row, so a 15 px font stays legible.
    per_row = (len(LEGEND) + 1) // 2
    for row, group in enumerate((LEGEND[:per_row], LEGEND[per_row:])):
        x = _PAD
        for text, kind in group:
            x = _legend_item(draw, x, y + row * 34, kind, text, plan, font) + 34


def _legend_item(draw, x: float, y: float, kind: str, text: str, plan: Plan, font) -> float:
    """Draws one legend entry at (x, y) and returns the x of its right edge."""
    if kind == "site":
        draw.ellipse([x, y - 7, x + 14, y + 7], fill=plan.color, outline=PICKED_EDGE, width=2)
        x += 22
    elif kind == "unpicked":
        draw.ellipse([x + 2, y - 5, x + 12, y + 5], fill=UNPICKED_FILL, outline=UNPICKED_EDGE)
        x += 22
    elif kind == "dot-covered":
        draw.ellipse([x + 4, y - 4, x + 12, y + 4], fill=(*COVERED_CLIENT, 235))
        x += 22
    elif kind == "dot-uncovered":
        draw.ellipse([x + 4, y - 4, x + 12, y + 4], fill=UNCOVERED_CLIENT, outline=UNCOVERED_RING, width=2)
        x += 22
    else:
        draw.ellipse([x + 2, y - 4, x + 12, y + 4], fill=UNCOVERED_CLIENT, outline=UNCOVERED_RING)
        x += 22
    draw.text((x, y - 12), text, font=font, fill=(196, 202, 212))
    return x + draw.textlength(text, font=font)


def _draw_grid(draw, inst: Instance, scale: float, px) -> None:
    """Faint sub-grid plus axis labels in world units."""
    small = _font(20)
    for v in range(0, int(inst.world) + 1, _GRID_STEP):
        x, y = px(v, v)
        draw.line([(x, _PAD), (x, _PAD + inst.world * scale)], fill=(255, 255, 255, 14), width=1)
        draw.line([(_PAD, y), (_PAD + inst.world * scale, y)], fill=(255, 255, 255, 14), width=1)
        if v % 200 == 0:
            draw.text((x + 3, y + 3), str(v), font=small, fill=(110, 116, 126))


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
