"""Livelli stradali, materiali e vegetazione da dati gia locali."""
from dataclasses import replace
import unittest
import numpy as np
from shapely.geometry import Point,Polygon,LineString
from panda3d.core import NodePath,Camera
from world_builder.models import Road,Building,Surface,WorldScene
from world_builder.geo import GeoFrame,tile_at
from world_builder.terrain.surface import TerrainPatch
from game_engine.core.road_styles import road_style
from game_engine.core.road_levels import RoadLevels
from game_engine.core.vegetation import vegetation,choose_kind
from game_engine.core.session import GameSession
from game_engine.rendering.panda3d.camera import TopDownCamera
from game_engine.rendering.panda3d.settings import VIEW


def scene(roads=(),buildings=(),surfaces=()):
    frame=GeoFrame.for_tile(tile_at(46.57,11.67))
    patch=TerrainPatch(frame,np.array((0.,50.,100.)),np.array((0.,50.,100.)),
                       np.array(((0.,0.,0.),(0.,80.,0.),(0.,0.,0.))),"test")
    return WorldScene(frame.tile,(frame.lat,frame.lon),(0,0,100,100),buildings,"test",roads=roads,surfaces=surfaces,terrain=patch)

class WorldDetailsTests(unittest.TestCase):
    def test_material_explicit_surface_precedes_road_class(self):
        road=Road("r",((0,0),(10,0)),6)
        self.assertEqual(road_style(replace(road,surface="gravel")).texture,"gravel")
        self.assertEqual(road_style(replace(road,surface="cobblestone")).texture,"stone")
        self.assertEqual(road_style(replace(road,highway="track")).texture,"dirt")
        self.assertEqual(road_style(replace(road,highway="track",surface="asphalt")).texture,"asphalt")
        self.assertEqual(road_style(replace(road,surface="unpaved")).texture,"gravel")
        self.assertEqual(road_style(replace(road,surface="wood")).texture,"wood")
        self.assertFalse(road_style(road).markings)
        self.assertTrue(road_style(replace(road,highway="primary")).markings)

    def test_bridge_and_tunnel_profiles_connect_to_endpoints_and_separate_crossing(self):
        bridge=Road("b",((50,0),(50,100)),6,bridge=True,layer=1)
        tunnel=replace(bridge,id="t",bridge=False,tunnel=True,layer=-1)
        for road in (bridge,tunnel):
            levels=RoadLevels(scene((road,)))
            profile=levels.profiles[road.id]
            self.assertAlmostEqual(profile.height_at(50,0),0)
            self.assertAlmostEqual(profile.height_at(50,100),0)
            self.assertIsNone(levels.select(50,50))
            self.assertIsNotNone(levels.select(50,1))
        self.assertGreater(RoadLevels(scene((bridge,))).profiles["b"].height_at(50,50),80)
        self.assertLess(RoadLevels(scene((tunnel,))).profiles["t"].height_at(50,50),80)

    def test_joined_bridge_ways_do_not_drop_to_ground_at_internal_join(self):
        roads=(Road("a",((50,0),(50,50)),6,bridge=True,layer=1),
               Road("b",((50,50),(50,100)),6,bridge=True,layer=1))
        levels=RoadLevels(scene(roads))
        self.assertAlmostEqual(levels.profiles["a"].height_at(50,50),levels.profiles["b"].height_at(50,50))
        self.assertGreater(levels.profiles["a"].height_at(50,50),80)

    def test_underpass_does_not_teleport_player_onto_bridge(self):
        bridge=Road("bridge",((50,0),(50,100)),6,bridge=True,layer=1)
        session=GameSession(scene((bridge,)))
        session.player.x,session.player.y=10,50
        session.player.speed=20
        for _ in range(60):session.move(1,0,.05)
        self.assertIsNone(session.player.road_id)
        self.assertGreater(session.player.x,60)

    def test_tunnel_passes_below_building_and_bridge_blocks_sideways_exit(self):
        road=Road("t",((50,0),(50,100)),6,tunnel=True,layer=-1)
        building=Building("above",((45,40),(55,40),(55,60),(45,60)),(),10)
        session=GameSession(scene((road,),(building,)))
        session.player.x,session.player.y=50,1
        session.player.speed=20
        for _ in range(70):session.move(0,1,.05)
        self.assertGreater(session.player.y,65)
        self.assertEqual(session.player.road_id,"t")
        bridge=replace(road,id="b",tunnel=False,bridge=True,layer=1)
        session=GameSession(scene((bridge,)))
        session.player.x,session.player.y=50,1;session.player.speed=20
        for _ in range(40):session.move(0,1,.05)
        for _ in range(30):session.move(1,0,.05)
        self.assertLess(session.player.x,53)

    def test_short_overpass_does_not_capture_transverse_ground_movement(self):
        road=Road("short",((50,45),(50,55)),6,bridge=True,layer=1)
        session=GameSession(scene((road,)))
        session.player.x,session.player.y=30,50;session.player.speed=108
        for _ in range(8):session.move(1,0,.05)
        self.assertIsNone(session.player.road_id)
        self.assertGreater(session.player.x,65)

    def test_building_passage_stays_at_ground_level(self):
        road=Road("passage",((50,0),(50,100)),6,tunnel=True,tunnel_kind="building_passage")
        world=scene((road,))
        profile=RoadLevels(world).profiles[road.id]
        self.assertEqual(profile.height_at(50,50),float(world.terrain.height_at(50,50)))

    def test_level_survives_replacement_of_way_id_during_streaming(self):
        from game_engine.core.collision import CollisionWorld
        road=Road("old",((50,0),(50,100)),6,bridge=True,layer=1)
        session=GameSession(scene((road,)))
        session.player.x,session.player.y=50,35;session.player.road_id="old"
        changed=scene((replace(road,id="next-way"),))
        session.set_scene(changed,CollisionWorld(changed),position=(50,35))
        self.assertEqual(session.player.road_id,"next-way")
        self.assertEqual(session.world.active_profile.road.id,"next-way")

    def test_tree_distribution_is_bounded_and_excludes_roads_and_buildings(self):
        surface=Surface("wood","green",((0,0),(100,0),(100,100),(0,100)),kind="wood",tags=(("leaf_type","needleleaved"),))
        road=Road("r",((0,50),(100,50)),8)
        building=Building("b",((10,10),(40,10),(40,40),(10,40)),(),10)
        world=scene((road,),(building,),(surface,))
        trees=vegetation(world,limit=10)
        self.assertTrue(trees)
        self.assertEqual(trees,vegetation(world,limit=10))
        self.assertLessEqual(len(trees),10)
        for tree in trees:
            self.assertEqual(tree.kind,"conifer")
            self.assertGreater(LineString(road.points).distance(Point(tree.x,tree.y)),7)
            self.assertFalse(Polygon(building.outer).buffer(2).covers(Point(tree.x,tree.y)))
        self.assertEqual(choose_kind(replace(surface,kind="orchard",tags=(("crop","olive"),)),41,200,1),"olive")
        self.assertEqual(choose_kind(replace(surface,tags=(("genus","Fagus"),)),46,1500,1),"broadleaf")
        self.assertFalse(vegetation(replace(world,surfaces=(replace(surface,kind="pitch"),))))

    def test_relief_view_keeps_north_up_and_centers_camera_target(self):
        root=NodePath("world");camera=root.attachNewNode(Camera("camera"))
        view=TopDownCamera(camera,camera.node(),16/9,VIEW,20)
        view.relief_view=True;view.follow(50,60,ground_height=100)
        self.assertAlmostEqual(camera.getH(),0)
        self.assertAlmostEqual(camera.getP(),-65)
        self.assertLess(camera.getY(),60)
        view.relief_view=False;view.follow(50,60,ground_height=100)
        self.assertAlmostEqual(camera.getP(),-90)
        self.assertAlmostEqual(camera.getY(),60)
