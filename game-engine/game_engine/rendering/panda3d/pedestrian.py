"""Adattatore dei dettagli pedonali: soltanto UV, nessuna mesh per singolo gradino."""
from panda3d.core import GeomVertexData,GeomVertexFormat,GeomVertexReader,GeomVertexWriter
from game_engine.core.pedestrian import stair_uv


def texture_stairs(visual,road,texture):
    """Orienta una texture condivisa sul percorso originale, conservando vertici e quote."""
    node=visual.node()
    for i in range(node.getNumGeoms()):
        geometry=node.modifyGeom(i)
        data=GeomVertexData(geometry.getVertexData().convertTo(GeomVertexFormat.getV3t2()))
        reader=GeomVertexReader(data,'vertex')
        positions=[tuple(reader.getData3()) for _ in range(data.getNumRows())]
        writer=GeomVertexWriter(data,'texcoord')
        for u,v in stair_uv(road,positions):writer.addData2(u,v)
        geometry.setVertexData(data)
    visual.setTexture(texture,1)
