"""Adattatore delle griglie altimetriche neutrali a una mesh Panda3D indicizzata."""

import numpy as np
from panda3d.core import Geom,GeomNode,GeomTriangles,GeomVertexData,GeomVertexFormat,GeomVertexWriter
from world_builder.terrain.surface import relief_colors


def terrain_node(patch,*,shaded=True,vertical_scale=1,datum=None,lighting=None):
    """Condivide i vertici fra triangoli; l'esagerazione visiva non modifica le quote sorgente."""
    colors=relief_colors(patch,shaded,shade=lighting)
    rows,columns=patch.heights.shape
    data=GeomVertexData("terrain",GeomVertexFormat.getV3c4(),Geom.UHStatic)
    data.setNumRows(rows*columns)
    positions,rgba=GeomVertexWriter(data,"vertex"),GeomVertexWriter(data,"color")
    datum=float(np.median(patch.heights)) if datum is None else datum
    for j,y in enumerate(patch.ys):
        for i,x in enumerate(patch.xs):
            positions.addData3(float(x),float(y),(float(patch.heights[j,i])-datum)*vertical_scale)
            rgba.addData4(*(float(c) for c in colors[j,i]),1)
    triangles=GeomTriangles(Geom.UHStatic)
    triangles.setIndexType(Geom.NTUint32)
    for j in range(rows-1):
        for i in range(columns-1):
            a=j*columns+i
            triangles.addVertices(a,a+1,a+columns+1)
            triangles.addVertices(a,a+columns+1,a+columns)
    geometry=Geom(data)
    geometry.addPrimitive(triangles)
    node=GeomNode("terrain")
    node.addGeom(geometry)
    return node
