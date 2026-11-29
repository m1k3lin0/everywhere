"""Piccolo adattatore grafico per superfici drappeggiate e fondazioni degli edifici."""

from game_engine.core.terrain import drape_faces,foundation_faces
from game_engine.core.triangulation import footprint_triangles,polygon_parts
from shapely.geometry import Polygon,box
from shapely import make_valid
from shapely.affinity import translate
from .roads import create_mesh


def surface_node(surface,terrain,*,offset=0,shift=(0,0),bounds=None):
    """Triangola prima in XY e appoggia poi ciascun triangolo sul suolo locale."""
    dx,dy=shift
    if bounds is None:
        triangles=footprint_triangles(surface.outer,surface.holes)
        faces=[tuple((x+dx,y+dy,offset) for x,y in triangle) for triangle in triangles]
    else:
        # Il mare puo coprire l'intero settore: ritaglia prima della triangolazione
        # e del drappeggio, cosi il lavoro resta limitato alla tile grafica.
        polygon=Polygon(surface.outer,surface.holes)
        if not polygon.is_valid:polygon=make_valid(polygon)
        polygon=translate(polygon,dx,dy).intersection(box(*bounds))
        faces=[tuple((x,y,offset) for x,y in triangle) for part in polygon_parts(polygon)
               for triangle in footprint_triangles(tuple(part.exterior.coords),tuple(tuple(r.coords) for r in part.interiors))]

    return create_mesh(surface.id,drape_faces(faces,terrain))


def foundation_node(building,terrain,base):
    """Costruisce il basamento fino al suolo, senza inclinare il modello dell'edificio."""
    return create_mesh(building.id+"-foundation",foundation_faces(building,terrain,base))
