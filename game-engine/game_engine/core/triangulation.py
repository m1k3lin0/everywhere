"""Triangolazione robusta di impronte OSM, riutilizzabile da qualsiasi renderer."""

from shapely import constrained_delaunay_triangles,make_valid
from shapely.geometry import Polygon


def polygon_parts(geometry):
    """Ignora linee e punti eventualmente prodotti dalla riparazione di un poligono."""
    if geometry.geom_type=="Polygon":
        yield geometry
    elif hasattr(geometry,"geoms"):
        for child in geometry.geoms:
            yield from polygon_parts(child)


def footprint_triangles(outer,holes=()):
    """Mantiene bordi e cortili anche con anelli OSM sovrapposti o auto-intersecanti."""
    polygon=Polygon(outer,holes)
    if not polygon.is_valid:
        polygon=make_valid(polygon)
    for part in polygon_parts(polygon):
        if part.area<=0:
            continue
        for triangle in constrained_delaunay_triangles(part).geoms:
            yield tuple(triangle.exterior.coords)[:3]
