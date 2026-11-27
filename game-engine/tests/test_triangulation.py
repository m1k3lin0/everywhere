"""Regressioni per geometrie che possono bloccare il triangolatore grafico nativo."""

import unittest
from shapely import make_valid
from shapely.geometry import Polygon
from shapely.ops import unary_union
from game_engine.core.triangulation import footprint_triangles
from game_engine.rendering.panda3d.geometry import create_footprint
from world_builder.models import Building


class TriangulationTests(unittest.TestCase):
    def check_shape(self,outer,holes=()):
        """Controlla copertura, assenza di sovrapposizioni e produzione del nodo grafico."""
        expected=make_valid(Polygon(outer,holes))
        triangles=[Polygon(t) for t in footprint_triangles(outer,holes)]
        self.assertTrue(triangles)
        self.assertAlmostEqual(sum(t.area for t in triangles),expected.area,places=6)
        self.assertLess(unary_union(triangles).symmetric_difference(expected).area,1e-6)
        node=create_footprint(Building("regression",outer,holes,12))
        self.assertEqual(node.getGeom(0).getPrimitive(0).getNumPrimitives(),len(triangles))

    def test_concave_outline_with_courtyard_preserves_all_area(self):
        self.check_shape(((0,0),(20,0),(20,20),(12,20),(12,8),(8,8),(8,20),(0,20)),
                         (((2,2),(6,2),(6,6),(2,6)),))

    def test_touching_and_overlapping_holes_are_repaired_before_triangulation(self):
        self.check_shape(((0,0),(20,0),(20,20),(0,20)),
                         (((0,4),(8,4),(8,12),(0,12)),((6,6),(12,6),(12,14),(6,14))))

    def test_self_intersection_is_split_into_valid_polygons(self):
        self.check_shape(((0,0),(10,10),(0,10),(10,0)))
