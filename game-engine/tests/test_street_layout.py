"""Larghezze stimate, cortili e passaggi sospesi nel ritaglio delle strade."""

import unittest
from shapely.geometry import Polygon
from shapely.ops import unary_union
from world_builder.models import Building,BuildingPart,Road
from game_engine.core.streets import StreetLayout


def geometry(faces):
    """Ricompone l'area delle facce per misurare intersezioni e fori, senza backend."""
    return unary_union([Polygon([(x,y) for x,y,z in f]) for f in faces])


class StreetLayoutTests(unittest.TestCase):
    def test_road_and_widened_sidewalk_never_cover_buildings(self):
        b=Building("b",((10,1),(20,1),(20,8),(10,8)),(),10)
        layout=StreetLayout((b,))
        for width in (6,8):
            r=Road("road",((0,0),(30,0)),width)
            faces=layout.road_faces(r,.02)
            self.assertTrue(faces)
            self.assertAlmostEqual(geometry(faces).intersection(Polygon(b.outer)).area,0)
        self.assertEqual(b.outer,((10,1),(20,1),(20,8),(10,8)))

    def test_real_raised_passage_and_courtyard_remain_available(self):
        left=BuildingPart("left",((0,0),(5,0),(5,20),(0,20)),(),10)
        right=BuildingPart("right",((15,0),(20,0),(20,20),(15,20)),(),10)
        beam=BuildingPart("beam",((0,0),(20,0),(20,20),(0,20)),(),15,min_height=8)
        b=Building("bridge",beam.outer,(),15,parts=(left,right,beam))
        r=Road("underpass",((10,-5),(10,25)),6)
        result=geometry(StreetLayout((b,)).road_faces(r,.02))
        self.assertGreater(result.intersection(Polygon(((8,0),(12,0),(12,20),(8,20)))).area,79.9)

    def test_road_markings_are_clipped_as_well(self):
        b=Building("b",((0,0),(10,0),(10,10),(0,10)),(),10)
        faces=[((-5,5,.03),(15,5,.03),(15,6,.03)),((-5,5,.03),(15,6,.03),(-5,6,.03))]
        result=geometry(StreetLayout((b,)).markings(faces))
        self.assertAlmostEqual(result.intersection(Polygon(b.outer)).area,0)
        self.assertAlmostEqual(result.area,10)
