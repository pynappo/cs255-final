"""Wi-Fi maximum-k-coverage: generator, solvers and renderer.

Given a layout of clients and candidate access points, pick the K APs that serve
the most clients and draw the result.
"""

from .generate import DEFAULT_RADIUS, DEFAULT_WORLD, generate_instance
from .greedy import coverage_of, greedy_solve, local_search_solve
from .exact import combinations_up_to, exact_solve
from .layout import Layout, LayoutError
from .render import render_png

__all__ = [
    "DEFAULT_RADIUS",
    "DEFAULT_WORLD",
    "generate_instance",
    "greedy_solve",
    "local_search_solve",
    "coverage_of",
    "exact_solve",
    "combinations_up_to",
    "render_png",
    "Layout",
    "LayoutError",
]
