"""Point-in-polygon on normalised coordinates. A point on an edge or vertex counts as inside."""

from __future__ import annotations

from collections.abc import Sequence

from contracts.vision import Point

EPSILON = 1e-9


def _on_segment(p: Point, a: Point, b: Point, eps: float) -> bool:
    cross = (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)
    if abs(cross) > eps:
        return False
    return (
        min(a.x, b.x) - eps <= p.x <= max(a.x, b.x) + eps
        and min(a.y, b.y) - eps <= p.y <= max(a.y, b.y) + eps
    )


def point_in_polygon(p: Point, poly: Sequence[Point], eps: float = EPSILON) -> bool:
    n = len(poly)
    for i in range(n):
        if _on_segment(p, poly[i], poly[(i + 1) % n], eps):
            return True
    inside = False
    j = n - 1
    for i in range(n):
        a, b = poly[i], poly[j]
        if (a.y > p.y) != (b.y > p.y) and p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x:
            inside = not inside
        j = i
    return inside


def in_any(p: Point, polygons: Sequence[Sequence[Point]]) -> bool:
    return any(point_in_polygon(p, poly) for poly in polygons)
