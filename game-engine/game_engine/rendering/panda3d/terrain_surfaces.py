"""Piccolo adattatore grafico per superfici drappeggiate e fondazioni degli edifici."""

from game_engine.core.terrain import drape_faces,foundation_faces
from game_engine.core.triangulation import footprint_triangles
from .roads import create_mesh


def surface_node(surface,terrain,*,offset=0,shift=(0,0)):
    """Triangola prima in XY e appoggia poi ciascun triangolo sul suolo locale."""
    dx,dy=shift
    faces=[tuple((x+dx,y+dy,offset) for x,y in triangle)
           for triangle in footprint_triangles(surface.outer,surface.holes)]
    return create_mesh(surface.id,drape_faces(faces,terrain))


def foundation_node(building,terrain,base):
    """Costruisce il basamento fino al suolo, senza inclinare il modello dell'edificio."""
    return create_mesh(building.id+"-foundation",foundation_faces(building,terrain,base))
