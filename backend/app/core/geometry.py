from itertools import pairwise
from math import fsum


def drawable_polygon(points: object) -> bool:
    """Check normalized coordinate pairs and nonzero area for a simple polygon."""
    if not isinstance(points, list) or len(points) < 3:
        return False
    for point in points:
        if not isinstance(point, list) or len(point) != 2 or not all(
            type(v) in (int, float) and 0 <= v <= 1 for v in point
        ):
            return False
    x, y = points[0]
    # In the shoelace sum relative to the first vertex, the closing term is zero.
    return fsum(
        (ax - x) * (by - y) - (ay - y) * (bx - x)
        for (ax, ay), (bx, by) in pairwise(points)
    ) != 0
