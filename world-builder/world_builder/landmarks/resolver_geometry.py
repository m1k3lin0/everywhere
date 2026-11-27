"""Misure di impronte usate dalle regole semantiche, senza dipendenze dal renderer."""

from math import hypot, pi


def footprint_metrics(ring):
    """Misura assi e compattezza; una forma da sola non attribuisce un'identita storica."""
    if len(ring) < 3:
        return None
    from shapely.geometry import Polygon
    polygon = Polygon(ring)
    if polygon.is_empty or polygon.area <= 0 or not polygon.is_valid:
        return None
    rectangle = list(polygon.minimum_rotated_rectangle.exterior.coords)
    sides = [hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(rectangle,rectangle[1:])]
    width,depth = max(sides),min(sides)
    perimeter = polygon.length
    compactness = 4*pi*polygon.area/max(1e-9,perimeter*perimeter)
    fill = polygon.area/max(1e-9,width*depth)
    return {"width":width,"depth":depth,"perimeter":perimeter,"area":polygon.area,
            "round": compactness > .9 and width/max(.1,depth) < 1.15,
            "elliptical": .70 < fill < .86 and compactness > .65}
