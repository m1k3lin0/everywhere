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

    def test_sidewalk_union_has_no_duplicates_asphalt_or_building_overlap(self):
        from shapely.geometry import LineString
        from dataclasses import replace
        building=Building('corner',((15,4),(22,4),(22,10),(15,10)),(),8)
        roads=(Road('east-west',((-40,0),(40,0)),8),Road('north-south',((0,-40),(0,40)),6))
        roads=roads+(replace(roads[0],id='same-path'),)
        layout=StreetLayout((building,))
        faces=layout.sidewalk_faces(roads,.008);actual=geometry(faces)
        asphalt=unary_union([LineString(r.points).buffer(r.width/2,quad_segs=3) for r in roads])
        outer=unary_union([LineString(r.points).buffer(r.width/2+1,quad_segs=3) for r in roads])
        expected=outer.difference(asphalt).difference(Polygon(building.outer))
        total=sum(Polygon([(x,y) for x,y,z in face]).area for face in faces)
        self.assertAlmostEqual(actual.area,total,places=6)
        self.assertLess(actual.symmetric_difference(expected).area,1e-6)
        self.assertAlmostEqual(actual.intersection(asphalt).area,0,places=6)
        self.assertAlmostEqual(actual.intersection(Polygon(building.outer)).area,0,places=6)
        self.assertIs(layout.sidewalk_faces(roads,.008),faces)

    def test_long_roads_are_clipped_before_triangulation_and_buffers_are_shared(self):
        from dataclasses import replace
        from shapely.geometry import box
        road=Road('long',((-10000,50),(10000,50)),6)
        layout=StreetLayout((),bounds=(0,0,100,100))
        self.assertIs(layout.footprint(road),layout.footprint(replace(road,id='same-geometry')))
        self.assertIs(layout.axis(road),layout.axis(replace(road,width=8)))
        faces=layout.road_faces(road,.02);actual=geometry(faces)
        self.assertTrue(box(-1,-1,101,101).covers(actual))
        self.assertAlmostEqual(actual.area,102*6,places=6)
        self.assertLess(len(faces),10)
        self.assertEqual(road.points,((-10000,50),(10000,50)))

    def test_sidewalks_do_not_add_surfaces_to_bridges_or_tunnels(self):
        roads=(Road('bridge',((0,0),(100,0)),8,bridge=True),Road('tunnel',((0,20),(100,20)),8,tunnel=True))
        self.assertEqual(StreetLayout(()).sidewalk_faces(roads,.008),[])

    def test_markings_are_clipped_only_at_tile_edges(self):
        from shapely.geometry import box
        faces=[((-30,10,.031),(50,10,.031),(50,11,.031)),
               ((200,10,.031),(210,10,.031),(210,11,.031)),
               ((5,20,.031),(6,20,.031),(6,21,.031))]
        result=StreetLayout((),bounds=(0,0,100,100)).markings(faces)
        expected=geometry(faces).intersection(box(-1,-1,101,101))
        self.assertLess(geometry(result).symmetric_difference(expected).area,1e-6)
        self.assertIn(faces[-1],result)
