"""View transforms between world and pixel coordinates.

The editor and the renderer both need to map a world point onto an image, and both
need to know which clients an AP serves, so those live here rather than in either one.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class View:
    """An axis-aligned world rectangle drawn into a pixel rectangle.

    The transform is uniform (one `scale` for both axes), so an AP's coverage disc is a
    circle in pixels exactly when it is a circle in world units. `world` values outside
    the visible rectangle are simply drawn off the edge of the canvas.
    """

    scale: float
    ox: float
    oy: float
    x0: float = 0.0
    y0: float = 0.0

    @classmethod
    def fit(cls, box: tuple[float, float, float, float], world: tuple[float, float, float, float]) -> "View":
        """The largest uniform scale that fits world rect `world` centred in pixel `box`."""
        bx, by, bw, bh = box
        wx0, wy0, wx1, wy1 = world
        scale = min(bw / max(1e-9, wx1 - wx0), bh / max(1e-9, wy1 - wy0))
        return cls(
            scale,
            bx + (bw - (wx1 - wx0) * scale) / 2,
            by + (bh - (wy1 - wy0) * scale) / 2,
            wx0,
            wy0,
        )

    def to_px(self, x: float, y: float) -> tuple[float, float]:
        return self.ox + (x - self.x0) * self.scale, self.oy + (y - self.y0) * self.scale

    def to_world(self, px: float, py: float) -> tuple[float, float]:
        return self.x0 + (px - self.ox) / self.scale, self.y0 + (py - self.oy) / self.scale

    def span(self, r: float) -> float:
        """Pixel length of a world length `r` (e.g. a radius)."""
        return r * self.scale


def served_by(
    clients: list[tuple[float, float]],
    ap: tuple[float, float],
    radius: float,
    bounds: tuple[float, float, float, float],
) -> list[int]:
    """Client indices within `radius` of `ap`.

    `bounds` is (x0, y0, x1, y1), the map edge. An AP inside the map reaches everything
    its disc covers. An AP placed outside it cannot reach clients through the wall, so
    only clients inside the map are reachable from it. Distances are inclusive, matching
    the generator and the renderer.
    """
    x0, y0, x1, y1 = bounds
    ap_x = ap[0]
    ap_y = ap[1]
    ap_in_x = x0 <= ap_x and ap_x <= x1
    ap_in_y = y0 <= ap_y and ap_y <= y1
    ap_outside = (not ap_in_x) or (not ap_in_y)
    kept: list[int] = []
    for i in _within(clients, ap_x, ap_y, radius * radius):
        cx = clients[i][0]
        cy = clients[i][1]
        in_x = x0 <= cx and cx <= x1
        in_y = y0 <= cy and cy <= y1
        if ap_outside and ((not in_x) or (not in_y)):
            continue
        kept.append(i)
    return kept


def _within(
    clients: list[tuple[float, float]], x: float, y: float, r2: float
) -> list[int]:
    """Client indices within squared distance `r2` of (x, y), in index order."""
    return [i for i, (cx, cy) in enumerate(clients) if (cx - x) ** 2 + (cy - y) ** 2 <= r2]


__all__ = ["View", "served_by"]
