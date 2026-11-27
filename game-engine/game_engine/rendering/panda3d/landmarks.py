"""Adattatore delle mesh monumentali; sostituibile con modelli o backend diversi."""

from math import sqrt
from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData,
                         GeomVertexFormat, GeomVertexWriter)
from game_engine.core.landmarks.registry import LandmarkMeshLibrary
from .settings import FACE_AMBIENT,ROOF_MIN_BRIGHTNESS


def mesh_node(part):
    """Converte triangoli neutrali in nodi Panda3D con ombreggiatura stabile per faccia."""
    data = GeomVertexData(part.name, GeomVertexFormat.getV3c4(), Geom.UHStatic)
    data.setNumRows(len(part.faces)*3)
    positions, colors = GeomVertexWriter(data,"vertex"), GeomVertexWriter(data,"color")
    triangles = GeomTriangles(Geom.UHStatic)
    for i,(a,b,c) in enumerate(part.faces):
        u,v = [b[k]-a[k] for k in range(3)], [c[k]-a[k] for k in range(3)]
        normal = (u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        length = sqrt(sum(value*value for value in normal))
        shade = FACE_AMBIENT if length < 1e-8 else FACE_AMBIENT+(1-FACE_AMBIENT)*abs((normal[0]*.3-normal[1]*.4+normal[2]*.86)/length)
        rgb = tuple(value*shade for value in part.color[:3])
        if length>1e-8 and abs(normal[2])/length>.5:
            # Schiarisce solo le superfici superiori, conservando la tinta del materiale.
            brightness=max(rgb)
            if brightness<ROOF_MIN_BRIGHTNESS:
                rgb=tuple(value*ROOF_MIN_BRIGHTNESS/brightness for value in rgb) if brightness>0 else (ROOF_MIN_BRIGHTNESS,)*3
        color = rgb+(part.color[3],)
        for point in (a,b,c):
            positions.addData3(*point)
            colors.addData4(*color)
        triangles.addVertices(i*3,i*3+1,i*3+2)
    geometry = Geom(data)
    geometry.addPrimitive(triangles)
    node = GeomNode(part.name)
    node.addGeom(geometry)
    return node


class PandaLandmarkRenderer:
    """Piccolo ponte grafico: le ricette e le mesh non conoscono Panda3D."""

    def __init__(self, library=None):
        """Accetta un registro alternativo di generatori oppure quelli inclusi nel gioco."""
        self.library = library or LandmarkMeshLibrary()

    def supports(self, building):
        """Indica se il modello puo sostituire l'estrusione generica dell'edificio."""
        return self.library.supports(building)

    def build_iter(self, parent, building):
        """Costruisce una parte per volta; elimina i nodi parziali in caso di errore."""
        root = parent.attachNewNode("landmark:"+building.landmark.key)
        root.setLightOff()
        root.setTwoSided(True)
        try:
            count = 0
            for part in self.library.build(building):
                if part.faces:
                    root.attachNewNode(mesh_node(part))
                    count += 1
                yield
            if count == 0:
                raise ValueError("Il generatore del monumento non ha emesso geometrie")
        except Exception:
            root.removeNode()
            raise
