"""Luce del rilievo sui materiali del suolo, oltre che sulla mesh del terreno."""

from dataclasses import replace
import numpy as np
from panda3d.core import GeomVertexData,GeomVertexFormat,GeomVertexReader,GeomVertexWriter,InternalName
from world_builder.terrain.surface import relief_shade


class ReliefLighting:
    """Campiona un campo di luce coerente fra strade, verde, piazze e modelli."""
    def __init__(self,terrain):
        """Calcola la luce una sola volta per scena, senza nuove geometrie o texture."""
        self.field=replace(terrain,heights=relief_shade(terrain))

    def building_shade(self,building):
        """Trasferisce delicatamente la luce del versante anche ai quartieri edificati."""
        x=sum(p[0] for p in building.outer)/len(building.outer)
        y=sum(p[1] for p in building.outer)/len(building.outer)
        return float(np.clip(self.field.height_at(x,y),.82,1.10))

    def apply(self,visual,color):
        """Moltiplica il materiale per la luce del versante conservando posizioni e UV."""
        node=visual.node()
        for index in range(node.getNumGeoms()):
            geometry=node.modifyGeom(index)
            source=geometry.getVertexData()
            textured=source.getFormat().hasColumn(InternalName.getTexcoord())
            fmt=GeomVertexFormat.getV3c4t2() if textured else GeomVertexFormat.getV3c4()
            data=GeomVertexData(source.convertTo(fmt))
            reader=GeomVertexReader(data,"vertex")
            positions=np.array([tuple(reader.getData3()) for _ in range(data.getNumRows())])
            if not len(positions):continue
            values=self.field.height_at(positions[:,0],positions[:,1])
            writer=GeomVertexWriter(data,"color")
            for shade in values:
                writer.addData4(*(min(1,float(c*shade)) for c in color[:3]),color[3])
            geometry.setVertexData(data)
        # setColor sovrascrive i colori dei vertici: il materiale ora e gia
        # incorporato nei vertici, insieme alla luce del pendio.
        visual.clearColor()
