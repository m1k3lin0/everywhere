"""Confini effettivi dei chunk disponibili, inclusi eventuali buchi."""

from collections import Counter
from functools import lru_cache


@lru_cache(maxsize=8)
def _polygon_edges(polygons):
    """Elimina anche le cuciture collineari parziali fra maschere di tile."""
    lines, others = {}, Counter()
    for polygon in polygons:
        for ring in (polygon.outer, *polygon.holes):
            for start, end in zip(ring, (*ring[1:], ring[0])):
                a = tuple(round(v, 5) for v in start)
                b = tuple(round(v, 5) for v in end)
                if a == b:
                    continue
                axis = 0 if a[0] == b[0] else 1 if a[1] == b[1] else None
                if axis is None:
                    others[tuple(sorted((a, b)))] += 1
                else:
                    constant = a[axis]
                    low, high = sorted((a[1 - axis], b[1 - axis]))
                    events = lines.setdefault((axis, constant), Counter())
                    events[low] += 1
                    events[high] -= 1
    edges = [key for key, count in others.items() if count % 2]
    for (axis, constant), events in lines.items():
        count, previous = 0, None
        for value in sorted(events):
            if count % 2 and previous is not None:
                a, b = ((constant, previous), (constant, value)) if axis == 0 else ((previous, constant), (value, constant))
                edges.append((a, b))
            count += events[value]
            previous = value
    return tuple(edges)


def coverage_edges(rectangles, polygons=()):
    """Calcola solo i bordi esterni disponibili, cancellando i confini condivisi tra chunk."""
    if polygons:
        return _polygon_edges(tuple(polygons))
    counts = Counter()
    originals = {}
    for left, bottom, right, top in rectangles:
        corners = ((left, bottom), (right, bottom), (right, top), (left, top))
        for start, end in zip(corners, (*corners[1:], corners[0])):
            key = tuple(sorted((tuple(round(v, 5) for v in start),
                                tuple(round(v, 5) for v in end))))
            counts[key] += 1
            originals[key] = (start, end)
    return tuple(originals[key] for key, count in counts.items() if count == 1)


def inside_coverage(point, rectangles, polygons=()):
    """Verifica l'appartenenza alla copertura caricata, rispettando rientranze e cortili esclusi."""
    if polygons:
        from data_store.codec import in_polygon
        return any(in_polygon(point, (p.outer, *p.holes)) for p in polygons)
    x, y = point
    return any(left <= x <= right and bottom <= y <= top
               for left, bottom, right, top in rectangles)
