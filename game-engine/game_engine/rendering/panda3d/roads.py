"""Mesh del suolo e delle strade; le collisioni usano altre strutture."""
from math import cos, sin, hypot, tau
from functools import lru_cache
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

@lru_cache(maxsize=64)
def road_cap(radius,sides=12):
    """Raccordo standard precalcolato per larghezza; posa e percorso appartengono alla strada."""
    from game_engine.core.model_assets import model_tables
    unit=model_tables().get('roads',{}).get('cap12') if sides==12 else None
    if unit is not None:return tuple((x*radius,y*radius) for x,y in unit)
    return tuple((cos(tau*i/sides)*radius,sin(tau*i/sides)*radius) for i in range(sides))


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

        from game_engine.core.model_assets import model_tables
        strip=model_tables().get('roads',{}).get('strip',(((0,1,0),(0,-1,0),(1,-1,0)),((0,1,0),(1,-1,0),(1,1,0))))
        for template in strip:
            faces.append(tuple((x1+u*dx+v*nx,y1+u*dy+v*ny,ROAD_Z) for u,v,z in template))

    # Dischi per raccordare i segmenti e chiudere le estremita.
    sides = 12

    for x, y in road.points:
        center = (x, y, ROAD_Z)

        cap=road_cap(radius,sides)
        for start,end in zip(cap,cap[1:]+cap[:1]):
            a=(x+start[0],y+start[1],ROAD_Z)
            b=(x+end[0],y+end[1],ROAD_Z)
            faces.append((center,a,b))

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
