"""Point-in-polygon on normalised coordinates. A point on an edge or vertex counts as inside."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from contracts.vision import DEFAULT_BODY_OVERLAP, Box, Point, ZoneDef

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


def _clip(
    poly: list[tuple[float, float]],
    inside: Callable[[float, float], bool],
    cut: Callable[[tuple[float, float], tuple[float, float]], tuple[float, float]],
) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for i, cur in enumerate(poly):
        prev = poly[i - 1]
        if inside(*cur):
            if not inside(*prev):
                out.append(cut(prev, cur))
            out.append(cur)
        elif inside(*prev):
            out.append(cut(prev, cur))
    return out


def clip_area(poly: Sequence[Point], box: Box) -> float:
    """Area of polygon ∩ box (Sutherland-Hodgman against the box, then the shoelace formula)."""
    pts = [(p.x, p.y) for p in poly]

    def at_x(x: float) -> Callable[[tuple[float, float], tuple[float, float]], tuple[float, float]]:
        return lambda a, b: (x, a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]))

    def at_y(y: float) -> Callable[[tuple[float, float], tuple[float, float]], tuple[float, float]]:
        return lambda a, b: (a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]), y)

    steps = (
        (lambda x, y: x >= box.x1, at_x(box.x1)),
        (lambda x, y: x <= box.x2, at_x(box.x2)),
        (lambda x, y: y >= box.y1, at_y(box.y1)),
        (lambda x, y: y <= box.y2, at_y(box.y2)),
    )
    for inside, cut in steps:
        pts = _clip(pts, inside, cut)
        if len(pts) < 3:
            return 0.0
    total = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1], strict=True))
    return abs(total) / 2


def body_share(box: Box, poly: Sequence[Point]) -> float:
    """Share (0 to 1) of the person box that lies inside the polygon."""
    return clip_area(poly, box) / ((box.x2 - box.x1) * (box.y2 - box.y1))


def person_in_polygon(
    box: Box, poly: Sequence[Point], count_by: str = "feet", overlap: float = DEFAULT_BODY_OVERLAP
) -> bool:
    """The one rule for "this person is inside this zone": feet point, or enough of the body box."""
    if count_by == "body":
        return body_share(box, poly) >= overlap - EPSILON
    return point_in_polygon(box.foot, poly)


def person_in_zone(box: Box, zone: ZoneDef) -> bool:
    return person_in_polygon(box, zone.polygon, zone.count_by, zone.body_overlap)
