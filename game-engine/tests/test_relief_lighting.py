"""Contrasto dei versanti e conservazione della geometria durante la colorazione."""

import unittest
import numpy as np
from panda3d.core import NodePath,GeomVertexReader
from world_builder.geo import GeoFrame,tile_at
from world_builder.terrain.surface import TerrainPatch,relief_colors,relief_shade
from game_engine.rendering.panda3d.relief import ReliefLighting
from game_engine.rendering.panda3d.roads import create_mesh


class ReliefLightingTests(unittest.TestCase):
    def terrain(self,heights):
        """Costruisce un campo piccolo con pendenze controllate."""
        return TerrainPatch(GeoFrame.for_tile(tile_at(46.57,11.67)),np.arange(3)*30.,np.arange(3)*30.,
                            np.asarray(heights,dtype=np.float32),"test")

    def test_opposite_slopes_are_distinct_and_high_altitudes_are_not_saturated(self):
        ridge=self.terrain(((1000,1040,1000),)*3)
        values=relief_shade(ridge)
        self.assertGreater(float(values[:,0].mean()-values[:,2].mean()),.3)
        self.assertGreaterEqual(float(values.min()),.66)
        lower=self.terrain(((1800,)*3,)*3)
        higher=self.terrain(((2800,)*3,)*3)
        self.assertGreater(float(np.abs(relief_colors(lower)-relief_colors(higher)).max()),.03)

    def test_surface_shading_keeps_vertices_and_topology_unchanged(self):
        terrain=self.terrain(((1000,1040,1000),)*3)
        original=terrain.heights.copy()
        faces=[((0,0,1000),(30,0,1040),(30,30,1040)),((30,30,1040),(60,30,1000),(60,60,1000))]
        visual=NodePath(create_mesh("road",faces))
        visual.setColor(.34,.35,.37,1)
        lighting=ReliefLighting(terrain)
        lighting.apply(visual,(.34,.35,.37,1))
        data=visual.node().getGeom(0).getVertexData()
        reader=GeomVertexReader(data,"vertex")
        positions=[tuple(reader.getData3()) for _ in range(data.getNumRows())]
        self.assertEqual(positions,[p for f in faces for p in f])
        colors=GeomVertexReader(data,"color")
        values=[tuple(colors.getData4()) for _ in range(data.getNumRows())]
        self.assertNotEqual(values[0],values[-1])
        self.assertFalse(visual.hasColor())
        np.testing.assert_array_equal(terrain.heights,original)
