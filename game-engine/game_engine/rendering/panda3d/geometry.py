"""Triangolazione di impronte, pareti e indicatore del giocatore per Panda3D."""
from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomPoints, GeomVertexData,
                         GeomVertexFormat, GeomVertexWriter)
from world_builder.models import Building
ROOF_COLOR = (0.76, 0.70, 0.61, 1)
WALL_LIGHT = (0.62, 0.57, 0.50, 1)
WALL_DARK = (0.46, 0.42, 0.37, 1)


def clean_ring(ring):
    """Elimina duplicati consecutivi e la chiusura ripetuta."""
    points = []

    for point in ring:
        if not points or point != points[-1]:
            points.append(point)

    if len(points) > 1 and points[0] == points[-1]:
        points.pop()

    if len(set(points)) < 3:
        raise ValueError("Anello con meno di tre punti distinti.")

    return points

def create_footprint(building: Building):
    """Usa GEOS per evitare blocchi del triangolatore Panda3D su impronte complesse."""
    from game_engine.core.triangulation import footprint_triangles
    from .roads import create_mesh
    faces=[tuple((x,y,0) for x,y in triangle)
           for triangle in footprint_triangles(building.outer,building.holes)]
    if not faces:
        raise ValueError(f"Impossibile triangolare l'edificio {building.id}")
    return create_mesh(building.id,faces)


def create_walls(building):
    """Estrude i bordi esterni e interni dell'edificio fino all'altezza prevista."""
    rings = [
        clean_ring(ring)
        for ring in (building.outer, *building.holes)
    ]

    edge_count = sum(len(ring) for ring in rings)

    vertices = GeomVertexData(
        f"{building.id}-walls",
        GeomVertexFormat.getV3c4(),
        Geom.UHStatic,
    )
    vertices.setNumRows(edge_count * 4)

    positions = GeomVertexWriter(vertices, "vertex")
    colors = GeomVertexWriter(vertices, "color")
    triangles = GeomTriangles(Geom.UHStatic)

    vertex_index = 0

    for ring in rings:
        for index, start in enumerate(ring):
            end = ring[(index + 1) % len(ring)]

            x1, y1 = start
            x2, y2 = end
            height = building.height

            mostly_horizontal = abs(x2 - x1) >= abs(y2 - y1)
            color = WALL_LIGHT if mostly_horizontal else WALL_DARK

            # Quattro vertici per ogni parete.
            corners = (
                (x1, y1, 0),
                (x2, y2, 0),
                (x2, y2, height),
                (x1, y1, height),
            )

            for corner in corners:
                positions.addData3(*corner)
                colors.addData4(*color)

            # Ogni quadrilatero viene diviso in due triangoli.
            a = vertex_index
            triangles.addVertices(a, a + 1, a + 2)
            triangles.closePrimitive()

            triangles.addVertices(a, a + 2, a + 3)
            triangles.closePrimitive()

            vertex_index += 4

    geometry = Geom(vertices)
    geometry.addPrimitive(triangles)

    node = GeomNode(f"{building.id}-walls")
    node.addGeom(geometry)

    return node


def create_player_marker():
    """Crea il punto grafico usato come indicatore della posizione del giocatore."""
    vertices = GeomVertexData(
        "player-marker",
        GeomVertexFormat.getV3(),
        Geom.UHStatic,
    )
    vertices.setNumRows(1)

    writer = GeomVertexWriter(vertices, "vertex")
    writer.addData3(0, 0, 0)

    points = GeomPoints(Geom.UHStatic)
    points.addVertex(0)
    points.closePrimitive()

    geometry = Geom(vertices)
    geometry.addPrimitive(points)

    node = GeomNode("player-marker")
    node.addGeom(geometry)

    return node
