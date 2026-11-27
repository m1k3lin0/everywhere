"""Coperture e volumi ottenuti dai soli dati OSM, anche con un catalogo vuoto."""

from dataclasses import replace
from math import isfinite
import unittest
from shapely.geometry import Point,Polygon
from world_builder.models import Building,WorldScene,scene_from_document
from world_builder.landmarks.catalog import LandmarkAppearance
from game_engine.core.landmarks.osm_buildings import build_osm_building
from game_engine.core.collision import CollisionWorld
from game_engine.core.player import Player,can_stand


def roof_building(shape="gabled",minimum=0,**extra):
    """Volume anonimo: il tetto deve essere ricostruito senza sapere quale edificio sia."""
    tags={"roof:shape":shape,"roof:height":"8","building:colour":"#aabbcc","roof:colour":"red",**extra}
    return Building("unknown",((-15,-10),(15,-10),(15,10),(-15,10)),
                    (((-1,-1),(1,-1),(1,1),(-1,1)),),30,
                    landmark=LandmarkAppearance("auto.osm_building","osm_building"),
                    tags=tuple(sorted(tags.items())),min_height=minimum)


class OSMBuildingMeshesTests(unittest.TestCase):
    def test_flat_roof_has_no_degenerate_frontons(self):
        b=roof_building("flat")
        roofs=[p for p in build_osm_building(b) if "-osm-roof-" in p.name]
        self.assertTrue(roofs)
        for part in roofs:
            self.assertLessEqual(len(part.faces),10)
            for face in part.faces:
                self.assertGreater(Polygon([(p[0],p[1]) for p in face]).area,0)

    def test_supported_roofs_keep_courtyards_and_osm_height(self):
        for shape in ("flat","gabled","hipped","pyramidal","skillion","round","dome","onion","conical"):
            building=roof_building(shape)
            parts=list(build_osm_building(building))
            vertices=[p for part in parts for face in part.faces for p in face]
            self.assertTrue(vertices,shape)
            self.assertTrue(all(isfinite(n) for p in vertices for n in p),shape)
            self.assertLessEqual(max(p[2] for p in vertices),30.00001,shape)
            self.assertGreaterEqual(min(p[2] for p in vertices),0,shape)
            roofs=[part for part in parts if "-osm-roof-" in part.name]
            for part in roofs:
                for face in part.faces:
                    polygon=Polygon([(p[0],p[1]) for p in face])
                    if polygon.area>1e-8:
                        self.assertFalse(polygon.contains(Point(0,0)),shape)

    def test_gabled_ridge_is_inserted_and_follows_explicit_direction(self):
        b=replace(roof_building("gabled",**{"roof:direction":"E"}),holes=())
        vertices=[v for p in build_osm_building(b) if "roof" in p.name for face in p.faces for v in face]
        highest=[v for v in vertices if abs(v[2]-30)<1e-6]
        self.assertTrue(highest)
        self.assertTrue(all(abs(v[0])<1e-6 for v in highest))

    def test_minimum_height_and_colors_are_honored(self):
        b=roof_building("dome",minimum=12)
        parts=list(build_osm_building(b))
        self.assertGreaterEqual(min(v[2] for p in parts for f in p.faces for v in f),12)
        self.assertEqual(parts[0].color,(170/255,187/255,204/255,1))

    def test_ground_parts_block_pillars_but_not_a_real_suspended_passage(self):
        def part(identity,x0,x1,minimum):
            return {"id":identity,"outer":[[x0,0],[x1,0],[x1,10],[x0,10]],"holes":[],
                    "height":15,"height_src":"height","min_height":minimum,"type":"yes",
                    "osm_tags":{"building:part":"yes"}}
        parent=part("outline",0,30,0)
        parent["osm_tags"]={}
        document={"reference_tile":[16,0,0],"origin":{"lat":0,"lon":0},"axes":{"x":"east","y":"north"},
                  "attribution":"OSM","chunks":[{"tile":[16,0,0],"bounds_m":[-10,-10,100,100],
                  "layers":{"buildings":[parent],"building_parts":[part("left",0,5,0),
                  part("right",25,30,0),part("beam",0,30,10)]}}]}
        scene=scene_from_document(document)
        self.assertTrue(can_stand(scene,15,5,.5))
        self.assertFalse(can_stand(scene,2,5,.5))
        world=CollisionWorld(scene)
        self.assertTrue(world.path_is_free((15,-5),(15,15),.5))
        self.assertFalse(world.path_is_free((2,-5),(2,15),.5))
        player=Player(15,-5)
        world.move(player,0,20)
        self.assertAlmostEqual(player.y,15)
