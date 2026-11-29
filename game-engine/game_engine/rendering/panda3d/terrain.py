"""Adattatore delle griglie altimetriche neutrali a una mesh Panda3D indicizzata."""

import numpy as np
from functools import lru_cache
from panda3d.core import Geom,GeomNode,GeomTriangles,GeomVertexData,GeomVertexFormat
from world_builder.terrain.surface import relief_colors


@lru_cache(maxsize=16)
def grid_indices(rows,columns):
    """Topologia standard precalcolata: tutte le patch della stessa taglia la riusano."""
    a=(np.arange(rows-1)[:,None]*columns+np.arange(columns-1)[None,:]).astype(np.uint32)
    return np.stack((a,a+1,a+columns+1,a,a+columns+1,a+columns),axis=-1).astype(np.uint32).tobytes()


def terrain_node(patch,*,shaded=True,vertical_scale=1,datum=None,lighting=None,colors=None):
    """Condivide i vertici fra triangoli; l'esagerazione visiva non modifica le quote sorgente."""
    if colors is None:colors=relief_colors(patch,shaded,shade=lighting)
    rows,columns=patch.heights.shape
    data=GeomVertexData("terrain",GeomVertexFormat.getV3c4(),Geom.UHStatic)
    data.setNumRows(rows*columns)
    datum=float(np.median(patch.heights)) if datum is None else datum
    # V3c4 ha vertici float32 e RGBA uint8: un trasferimento contiguo evita
    # due chiamate Python/C++ per ogni campione del terreno.
    packed=np.empty(rows*columns,dtype=[('vertex',np.float32,3),('color',np.uint8,4)])
    xx,yy=np.meshgrid(patch.xs,patch.ys)
    packed['vertex']=np.column_stack((xx.ravel(),yy.ravel(),((patch.heights-datum)*vertical_scale).ravel()))
    packed['color'][:,:3]=(np.clip(colors,0,1).reshape(-1,3)*255).astype(np.uint8)
    packed['color'][:,3]=255
    data.modifyArray(0).modifyHandle().setData(packed.tobytes())
    triangles=GeomTriangles(Geom.UHStatic);triangles.setIndexType(Geom.NTUint32)
    triangles.modifyVertices().modifyHandle().setData(grid_indices(rows,columns))
    geometry=Geom(data)
    geometry.addPrimitive(triangles)
    node=GeomNode("terrain")
    node.addGeom(geometry)
    return node
