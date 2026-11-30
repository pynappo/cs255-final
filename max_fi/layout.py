"""JSON layouts: hand-placed clients and candidate APs, and the instances built from them.

A layout file is what the GUI editor saves and what ``max_fi --layout`` reads back::

    {
      "version": 1,
      "world": 1000.0,
      "radius": 125.0,
      "k": 3,
      "background": {"path": "floorplan.png", "x0": 0, "x1": 1000, "y0": 0, "y1": 1000},
      "clients": [[120.0, 340.0], ...],
      "aps": [[500.0, 500.0], ...]
    }

Positions are ``[x, y]`` pairs in world units. A layout holds only inputs: solver results
are reported on stdout and drawn into the PNG, never written back into the file. Files from
older versions may still carry a ``solution`` object; it is ignored on load.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any

from .generate import DEFAULT_RADIUS, DEFAULT_WORLD, encode_instance
from .geometry import served_by
from .types import AP, Instance

VERSION = 1
#: Caption origin on instances built from a layout file (generated ones name their seed).
HAND_PLACED = "hand-placed layout"


class LayoutError(ValueError):
    """The JSON is not a layout this module can read."""


@dataclass(frozen=True)
class Background:
    """Where an image sits in world coordinates, so it scales with the map."""

    path: str
    x0: float = 0.0
    y0: float = 0.0
    x1: float = DEFAULT_WORLD
    y1: float = DEFAULT_WORLD

    def to_json(self) -> dict[str, Any]:
        return {"path": self.path, "x0": self.x0, "y0": self.y0, "x1": self.x1, "y1": self.y1}


@dataclass
class Layout:
    """A hand-placed instance: clients, candidate APs, and the parameters to solve it."""

    clients: list[tuple[float, float]] = field(default_factory=list)
    aps: list[tuple[float, float]] = field(default_factory=list)
    k: int = 1
    radius: float = DEFAULT_RADIUS
    world: float = DEFAULT_WORLD
    background: Background | None = None

    def bounds(self) -> tuple[float, float, float, float]:
        """(x0, y0, x1, y1) of the square map the positions are drawn on."""
        return 0.0, 0.0, self.world, self.world

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "version": VERSION,
            "world": self.world,
            "radius": self.radius,
            "k": self.k,
            "clients": _pairs_json(self.clients),
            "aps": _pairs_json(self.aps),
        }
        if self.background is not None:
            data["background"] = self.background.to_json()
        return data

    @classmethod
    def from_json(cls, data: Any, source: str | None = None) -> "Layout":
        """Validates and converts a decoded layout document.

        `source` is the path the document came from; a relative background path is
        resolved against its directory so layouts and images can be moved together.
        """
        where = f"{source}: " if source else ""
        if not isinstance(data, dict):
            raise LayoutError(f"{where}layout must be a JSON object")
        version = data.get("version", VERSION)
        if version != VERSION:
            raise LayoutError(f"{where}unsupported layout version {version!r}")

        world = _positive(where + "world", data.get("world", DEFAULT_WORLD))
        radius = _positive(where + "radius", data.get("radius", DEFAULT_RADIUS))
        ap_count = len(_pairs(where + "aps", data.get("aps", [])))
        k = _positive_int(where + "k", data.get("k", 1))
        background = None
        raw_bg = data.get("background")
        if raw_bg is not None:
            if not isinstance(raw_bg, dict) or not isinstance(raw_bg.get("path"), str):
                raise LayoutError(f"{where}background needs a 'path' string")
            try:
                defaults = (("x0", 0.0), ("y0", 0.0), ("x1", world), ("y1", world))
                rect = [float(raw_bg.get(k, d)) for k, d in defaults]
            except (TypeError, ValueError) as exc:
                raise LayoutError(f"{where}background bounds must be numbers") from exc
            path = raw_bg["path"]
            if source and not os.path.isabs(path):
                path = os.path.join(os.path.dirname(os.path.abspath(source)), path)
            background = Background(path, *rect)
        return cls(
            clients=_pairs(where + "clients", data.get("clients", [])),
            aps=_pairs(where + "aps", data.get("aps", [])),
            k=k,
            radius=radius,
            world=world,
            background=background,
        )

    @classmethod
    def load(cls, path: str) -> "Layout":
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except OSError as exc:
            raise LayoutError(f"cannot read layout {path}: {exc.strerror or exc}") from exc
        except json.JSONDecodeError as exc:
            raise LayoutError(f"layout {path} is not valid JSON: {exc}") from exc
        return cls.from_json(data, source=path)

    def save(self, path: str) -> str:
        """Writes the layout, storing a background path relative to the file when possible."""
        data = self.to_json()
        if self.background is not None:
            bg = self.background
            rel = os.path.relpath(bg.path, os.path.dirname(os.path.abspath(path)))
            data["background"] = Background(rel, bg.x0, bg.y0, bg.x1, bg.y1).to_json()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(_dumps(data))
        return path

    def to_instance(self, description: str = HAND_PLACED) -> Instance:
        """Encodes the placed points as a maximum-k-coverage instance.

        Every placed AP is a candidate; clients that no AP can reach are dropped by
        ``encode_instance`` exactly as they are for generated layouts.
        """
        xs = [x for x, _ in self.clients]
        ys = [y for _, y in self.clients]
        bounds = self.bounds()
        points = list(self.clients)
        candidates = [
            AP(i, x, y, served_by(points, (x, y), self.radius, bounds))
            for i, (x, y) in enumerate(self.aps)
        ]
        served = [False] * len(xs)
        for ap in candidates:
            for c in ap.clients:
                served[c] = True
        return encode_instance(
            seed=0,
            k=self.k,
            clients_x=xs,
            clients_y=ys,
            candidates=candidates,
            served=served,
            radius=self.radius,
            world=self.world,
            description=description,
        )


def _dumps(data: dict[str, Any]) -> str:
    """Indented JSON with one [x, y] point per line, so diffs show moved points."""
    text = json.dumps(data, indent=2, separators=(",", ": "))
    return re.sub(r"\[\s+(-?[\d.e+-]+),\s+(-?[\d.e+-]+)\s+\]", r"[\1, \2]", text) + "\n"


def _pairs(where: str, raw: Any) -> list[tuple[float, float]]:
    if not isinstance(raw, list):
        raise LayoutError(f"{where} must be a list of [x, y] pairs")
    out: list[tuple[float, float]] = []
    for i, item in enumerate(raw):
        if (
            not isinstance(item, (list, tuple))
            or len(item) != 2
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in item)
        ):
            raise LayoutError(f"{where}[{i}] must be an [x, y] pair of numbers")
        x, y = float(item[0]), float(item[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise LayoutError(f"{where}[{i}] is not finite")
        out.append((x, y))
    return out


def _pairs_json(points: list[tuple[float, float]]) -> list[list[float]]:
    return [[round(x, 3), round(y, 3)] for x, y in points]


def _positive(where: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise LayoutError(f"{where} must be a number")
    if value <= 0:
        raise LayoutError(f"{where} must be positive, got {value}")
    return float(value)


def _positive_int(where: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise LayoutError(f"{where} must be a positive integer")
    return value


__all__ = ["VERSION", "Background", "HAND_PLACED", "Layout", "LayoutError"]
