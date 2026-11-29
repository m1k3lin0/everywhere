"""Collisioni statiche stratificate, accessi e guardrail senza elaborazioni per frame."""
from dataclasses import replace
import unittest
from world_builder.models import WorldScene,Barrier,Opening,Road,StreetObject
from world_builder.geo import GeoFrame,tile_at
from game_engine.core.barriers import attach_infrastructure,network_for_scene
from game_engine.core.collision import CollisionWorld
from game_engine.core.player import Player,can_stand
from game_engine.core.road_levels import RoadLevels
from game_engine.core.street_objects import furniture_instances,furniture_model,heading
from game_engine.core.visual_chunks import VisualChunkPlanner


def scene(barriers=(),roads=(),openings=()):
    """Un riquadro sintetico, senza dipendere dai dati scaricati sul PC."""
    return WorldScene((16,0,0),(0,0),(0,0,100,100),(),'test',barriers=barriers,roads=roads,openings=openings)


def wall(kind='wall',layer=0):
    return Barrier('wall',((50,1),(50,99)),kind,2,layer)


class BarrierTests(unittest.TestCase):
    def test_continuous_collision_stops_turbo_and_spawn_avoids_the_wall(self):
        world=attach_infrastructure(scene((wall(),)))
        collision=CollisionWorld(world)
        self.assertFalse(collision.path_is_free((20,50),(80,50),.5))
        self.assertFalse(can_stand(world,50,50,.5))
        player=Player(20,50)
        collision.move(player,60,0)
        self.assertLess(player.x,49.5)
        self.assertTrue(collision.path_is_free((player.x,player.y),(player.x,player.y),.5))
        self.assertTrue(collision.path_is_free((20,20),(20,80),.5))

    def test_opening_is_passable_but_closed_gate_and_the_rest_of_wall_are_solid(self):
        opening=Opening('gate',(50,50),3)
        world=CollisionWorld(scene((wall(),),openings=(opening,)))
        self.assertTrue(world.path_is_free((20,50),(80,50),.5))
        self.assertFalse(world.path_is_free((20,30),(80,30),.5))
        road=Road('road',((20,50),(80,50)),6)
        closed=CollisionWorld(scene((wall(),),(road,),(replace(opening,passable=False),)))
        self.assertFalse(closed.path_is_free((20,50),(80,50),.5))

    def test_stairs_open_a_retaining_wall_but_parallel_paths_do_not(self):
        steps=Road('stairs',((40,50),(60,50)),2,highway='steps')
        collision=CollisionWorld(scene((wall('retaining_wall'),),(steps,)))
        self.assertTrue(collision.path_is_free((40,50),(60,50),.5))
        self.assertFalse(collision.path_is_free((40,30),(60,30),.5))
        parallel=replace(steps,points=((50.1,20),(50.1,80)))
        collision=CollisionWorld(scene((wall(),),(parallel,)))
        self.assertFalse(collision.path_is_free((40,50),(60,50),.5))
        ending=replace(steps,points=((40,50),(50,50)))
        collision=CollisionWorld(scene((wall(),),(ending,)))
        self.assertTrue(collision.path_is_free((40,50),(60,50),.5))

    def test_bridge_and_tunnel_do_not_punch_ground_wall_but_ignore_it_at_their_level(self):
        for bridge,tunnel,layer in ((True,False,1),(False,True,-1)):
            road=Road('special',((20,50),(80,50)),6,bridge=bridge,tunnel=tunnel,layer=layer)
            world=scene((wall(),),(road,))
            collision=CollisionWorld(world)
            self.assertFalse(collision.path_is_free((20,50),(80,50),.5))
            collision.active_profile=RoadLevels(world).profiles[road.id]
            self.assertTrue(collision.path_is_free((20,50),(80,50),.5))
            self.assertTrue(collision.path_is_free((50,50),(50,50),.5))
            same_level=scene((wall(layer=layer),),(road,))
            blocked=CollisionWorld(same_level);blocked.active_profile=RoadLevels(same_level).profiles[road.id]
            self.assertFalse(blocked.path_is_free((20,50),(80,50),.5))

    def test_motorway_guardrails_are_continuous_and_leave_an_exit_open(self):
        road=Road('motorway',((10,50),(90,50)),12,highway='motorway')
        collision=CollisionWorld(scene(roads=(road,)))
        self.assertFalse(collision.path_is_free((50,50),(50,80),.5))
        self.assertTrue(collision.path_is_free((20,50),(80,50),.5))
        exit=Road('exit',((50,50),(50,90)),5,highway='motorway_link')
        collision=CollisionWorld(scene(roads=(road,exit)))
        self.assertTrue(collision.path_is_free((50,50),(50,80),.5))
        first=replace(road,points=((10,50),(50,50)))
        second=replace(road,id='next',points=((50,50),(90,50)))
        collision=CollisionWorld(scene(roads=(first,second)))
        self.assertFalse(collision.path_is_free((50,50),(50,80),.5))

    def test_mapped_guardrail_prevents_duplicate_fallback_on_its_side(self):
        road=Road('motorway',((10,50),(90,50)),12,highway='motorway')
        rail=Barrier('mapped',((10,56.4),(90,56.4)),'guard_rail',.85)
        network=network_for_scene(scene((rail,),(road,)))
        self.assertEqual(sum(not b.inferred for b in network.runs),1)
        self.assertEqual(sum(b.inferred for b in network.runs),1)

    def test_query_is_conservative_near_round_caps_and_unmapped_slopes_are_not_walls(self):
        rail=Barrier('near',((50.4,50.4),(51,50.4)),'guard_rail',.85)
        collision=CollisionWorld(scene((rail,)))
        self.assertFalse(collision.path_is_free((50,50),(50,50),.5))
        self.assertIsNone(network_for_scene(scene()))
        self.assertTrue(CollisionWorld(scene()).path_is_free((20,50),(80,50),.5))

    def test_objects_have_stable_tile_ownership_bounded_counts_and_shared_models(self):
        objects=tuple(StreetObject(str(i),(i+.5,20),'bench',.9) for i in range(100))
        world=replace(scene(),street_objects=objects)
        self.assertEqual(len(furniture_instances(world,10)),10)
        left=replace(world,bounds=(0,0,50,100));right=replace(world,bounds=(50,0,100,100))
        self.assertFalse({o.id for o in furniture_instances(left)} & {o.id for o in furniture_instances(right)})
        self.assertIs(furniture_model('bench'),furniture_model('bench'))
        self.assertLess(sum(len(p.faces) for p in furniture_model('street_lamp')),80)
        self.assertEqual(heading('E'),90)
        self.assertEqual(heading('nan'),0)

    def test_rendered_bridge_edge_uses_road_profile_and_negative_heights_remain_negative(self):
        from types import SimpleNamespace
        from game_engine.core.landmarks.mesh import Mesh
        from game_engine.rendering.panda3d.infrastructure import surface_height,barrier_beam
        road=Road('bridge',((20,50),(80,50)),6,bridge=True,layer=1)
        world=scene(roads=(road,))
        view=SimpleNamespace(road_levels=RoadLevels(world),terrain=None)
        profile=view.road_levels.profiles[road.id]
        self.assertFalse(profile.contains(50,54))
        self.assertEqual(surface_height(view,50,54,1),profile.height_at(50,54))
        mesh=Mesh('negative')
        barrier_beam(mesh,(0,0,-5),(10,0,-4),.18)
        self.assertTrue(mesh.faces)
        self.assertLess(max(z for face in mesh.faces for x,y,z in face),-3.8)

    def test_rendered_objects_and_barriers_share_cache_and_keep_collision_lines(self):
        from tempfile import TemporaryDirectory
        from panda3d.core import NodePath
        from data_store.graphics_cache import GraphicsCache
        from game_engine.rendering.panda3d.chunks import ChunkSceneVisuals
        from game_engine.rendering.panda3d.textures import TextureLibrary
        frame=GeoFrame.for_tile(tile_at(41.7,15.7))
        world=replace(scene((wall(),),openings=(Opening('gate',(50,50),3),)),reference_tile=frame.tile,
                      tiles=(frame.tile,),street_objects=(StreetObject('bench',(20,20),'bench',.9),
                                                        StreetObject('lamp',(30,20),'street_lamp',5.5)))
        world=VisualChunkPlanner().attach(attach_infrastructure(world))
        root=NodePath('test-world');cache=GraphicsCache()
        with TemporaryDirectory() as folder:
            textures=TextureLibrary(folder)
            first=ChunkSceneVisuals(root,world,textures,cache);second=None
            try:
                list(first.build_iter())
                resource=next(iter(cache.entries.values())).value
                self.assertFalse(resource.root.find('**/physical-barriers').isEmpty())
                self.assertFalse(resource.root.find('**/street-furniture').isEmpty())
                second=ChunkSceneVisuals(root,world,textures,cache);list(second.build_iter())
                self.assertEqual(second.reused,1)
                first.close()
                self.assertTrue(world.barrier_network.free((40,50),(60,50),.5))
            finally:
                first.close()
                if second is not None:second.close()
                cache.close()

    def test_opening_changes_graphics_signature_and_collision_together(self):
        frame=GeoFrame.for_tile(tile_at(41.7,15.7))
        world=replace(scene((wall(),)),reference_tile=frame.tile,tiles=(frame.tile,))
        first=attach_infrastructure(world)
        second=attach_infrastructure(replace(world,openings=(Opening('gate',(50,50),3),)))
        planner=VisualChunkPlanner()
        self.assertNotEqual(planner.attach(first).visual_chunks[0].key,planner.attach(second).visual_chunks[0].key)
        self.assertFalse(first.barrier_network.free((40,50),(60,50),.5))
        self.assertTrue(second.barrier_network.free((40,50),(60,50),.5))
