def drawable_polygon(points: object) -> bool:
    """A normalized polygon needs at least three non-collinear points."""
    if not isinstance(points, list) or len(points) < 3:
        return False
    for point in points:
        if not isinstance(point, list) or len(point) != 2 or not all(
            type(v) in (int, float) and 0 <= v <= 1 for v in point
        ):
            return False
    x, y = points[0]
    second = next((p for p in points if p != points[0]), None)
    if second is None:
        return False
    dx, dy = second[0] - x, second[1] - y
    return any((px - x) * dy != (py - y) * dx for px, py in points)
