"""Rilievo leggibile dall'alto, senza alterare la geometria del DEM."""
import unittest
import numpy as np
from world_builder.geo import GeoFrame,tile_at
from world_builder.terrain.surface import TerrainPatch,contour_segments,relief_shade

class TerrainContoursTests(unittest.TestCase):
    def make_patch(self,heights):
        """Griglia metrica piccola per controllare quote e segmenti analiticamente."""
        return TerrainPatch(GeoFrame.for_tile(tile_at(46.5,11.3)),np.array((0.,50.,100.)),np.array((0.,50.,100.)),np.array(heights,dtype=float),"test")

    def test_contours_lie_on_the_same_ground_triangles_and_are_bounded(self):
        patch=self.make_patch(((0,50,100),)*3)
        original=patch.heights.copy()
        segments=list(contour_segments(patch))
        self.assertTrue(segments)
        for a,b,important in segments:
            for x,y,z in (a,b):self.assertAlmostEqual(float(patch.height_at(x,y)),z)
        self.assertLessEqual(len(list(contour_segments(patch,max_segments=2))),2)
        np.testing.assert_array_equal(patch.heights,original)

    def test_flat_ground_has_no_artificial_contours_or_cast_shadow(self):
        patch=self.make_patch(((500,)*3,)*3)
        self.assertEqual(list(contour_segments(patch)),[])
        shades=relief_shade(patch)
        self.assertAlmostEqual(float(shades.max()-shades.min()),0)
        self.assertTrue(np.isfinite(shades).all())
