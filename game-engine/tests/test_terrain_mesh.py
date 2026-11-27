"""La presentazione del rilievo conserva quote e dimensioni della griglia neutrale."""

import unittest
import numpy as np
from panda3d.core import GeomVertexReader
from world_builder.geo import GeoFrame,tile_at
from world_builder.terrain.surface import TerrainPatch
from game_engine.rendering.panda3d.terrain import terrain_node


class TerrainMeshTests(unittest.TestCase):
    def test_vertex_sharing_and_shading_never_change_real_elevations(self):
        heights=np.array(((100,200,300),(150,250,350),(200,300,400)),dtype=np.float32)
        patch=TerrainPatch(GeoFrame.for_tile(tile_at(41.7,15.7)),np.array((0,10,20)),
                           np.array((0,10,20)),heights,"test DEM")
        for shaded in (False,True):
            geom=terrain_node(patch,shaded=shaded).getGeom(0)
            self.assertEqual(geom.getVertexData().getNumRows(),9)
            self.assertEqual(geom.getPrimitive(0).getNumPrimitives(),8)
            reader=GeomVertexReader(geom.getVertexData(),"vertex")
            actual=np.array([reader.getData3().z for _ in range(9)]).reshape(3,3)
            np.testing.assert_allclose(actual,heights-250)
