"""Mesh del suolo e delle strade; le collisioni usano altre strutture."""
from math import cos, sin, hypot, tau
from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter)
ROAD_Z = 0.02


def create_mesh(name, faces):
    """Trasforma una lista di triangoli in una mesh Panda3D statica."""
    vertices = GeomVertexData(
        name,
        GeomVertexFormat.getV3(),
        Geom.UHStatic,
    )
    vertices.setNumRows(len(faces) * 3)

    writer = GeomVertexWriter(vertices, "vertex")
    triangles = GeomTriangles(Geom.UHStatic)

    for index, face in enumerate(faces):
        for point in face:
            writer.addData3(*point)

        first = index * 3
        triangles.addVertices(first, first + 1, first + 2)
        triangles.closePrimitive()

    geometry = Geom(vertices)
    geometry.addPrimitive(triangles)

    node = GeomNode(name)
    node.addGeom(geometry)
    return node

def road_faces(road,layout=None):
    """Genera nastri e raccordi delle strade usando la larghezza in metri."""
    if layout is not None:return layout.road_faces(road,ROAD_Z)
    faces = []
    radius = road.width / 2

    for start, end in zip(road.points, road.points[1:]):
        x1, y1 = start
        x2, y2 = end

        dx = x2 - x1
        dy = y2 - y1
        length = hypot(dx, dy)

        if length == 0:
            continue

        # Vettore perpendicolare alla strada, in metri.
        nx = -dy / length * radius
        ny = dx / length * radius

        a = (x1 + nx, y1 + ny, ROAD_Z)
        b = (x1 - nx, y1 - ny, ROAD_Z)
        c = (x2 - nx, y2 - ny, ROAD_Z)
        d = (x2 + nx, y2 + ny, ROAD_Z)

        faces.extend(((a, b, c), (a, c, d)))

    # Dischi per raccordare i segmenti e chiudere le estremita.
    sides = 12

    for x, y in road.points:
        center = (x, y, ROAD_Z)

        for index in range(sides):
            angle1 = tau * index / sides
            angle2 = tau * (index + 1) / sides

            a = (
                x + cos(angle1) * radius,
                y + sin(angle1) * radius,
                ROAD_Z,
            )
            b = (
                x + cos(angle2) * radius,
                y + sin(angle2) * radius,
                ROAD_Z,
            )

            faces.append((center, a, b))

    return faces

def create_ground_node(scene):
    """Triangola la copertura disponibile oppure crea il rettangolo del suolo iniziale."""
    if scene.playable_polygons:
        from game_engine.rendering.panda3d.geometry import create_footprint
        node = GeomNode("ground")
        for polygon in scene.playable_polygons:
            part = create_footprint(polygon)
            for index in range(part.getNumGeoms()):
                node.addGeom(part.modifyGeom(index))
        return node
    left, bottom, right, top = scene.bounds
    a, b = (left, bottom, 0), (right, bottom, 0)
    c, d = (right, top, 0), (left, top, 0)
    return create_mesh("ground", [(a, b, c), (a, c, d)])
