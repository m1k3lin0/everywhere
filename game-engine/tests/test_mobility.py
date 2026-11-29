"""Politiche riutilizzabili di terra/acqua/aria e cambi mezzo senza attraversamenti illegali."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from panda3d.core import NodePath
from world_builder.models import WorldScene,Surface,Building,Road
from world_builder.geo import GeoFrame,tile_at
from game_engine.core.session import GameSession
from game_engine.core.collision import CollisionWorld
from game_engine.core.navigation import navigation_for
from game_engine.core.mobility import MODE_BY_KEY
from game_engine.core.sprite_art import SPECS,sprite_frame,animation_frame
from game_engine.rendering.panda3d.actor import SpriteLibrary,ActorSprite


def scene():
    """Acqua a est, terra a ovest e un edificio sul terreno."""
    return WorldScene((16,0,0),(0,0),(0,0,300,300),
        (Building('house',((80,80),(120,80),(120,120),(80,120)),(),35),),'test',
        surfaces=(Surface('sea','water',((180,0),(300,0),(300,300),(180,300)),kind='sea'),))


class MobilityTests(unittest.TestCase):
    def test_modes_change_speed_and_flight_crosses_buildings_but_landing_is_rejected(self):
        session=GameSession(scene());session.player.x,session.player.y=50,100
        self.assertTrue(session.select_mode('helicopter'))
        self.assertTrue(session.navigation.path_is_free((50,100),(150,100),1.2))
        h_speed=session.player.speed
        self.assertTrue(session.select_mode('plane'));self.assertGreater(session.player.speed,h_speed)
        session.player.x,session.player.y=100,100
        self.assertFalse(session.select_mode('person'));self.assertEqual(session.mode.key,'plane')
        self.assertGreater(session.navigation.flight_height(100,100,90),35)
        session.player.x,session.player.y=50,100
        self.assertTrue(session.select_mode('person'))
        self.assertFalse(session.navigation.path_is_free((50,100),(150,100),.5))

    def test_boat_requires_water_and_cannot_cut_across_land_or_leave_coverage(self):
        session=GameSession(scene());session.player.x,session.player.y=50,50
        self.assertFalse(session.select_mode('boat'))
        self.assertTrue(session.select_mode())  # Non resta bloccato a tentare sempre la barca.
        session.select_mode('plane');session.player.x,session.player.y=220,150
        self.assertTrue(session.select_mode('boat'))
        self.assertTrue(session.position_is_free())
        self.assertFalse(session.navigation.path_is_free((220,150),(150,150),1.1))
        self.assertFalse(session.select_mode('person'))
        session.player.speed=400
        for _ in range(20):session.move(-1,0,.05)
        self.assertGreater(session.player.x,180+session.mode.radius-.1)
        self.assertLess(session.player.x,180+session.mode.radius+.1)
        self.assertFalse(session.navigation.path_is_free((220,150),(310,150),1.1))

    def test_person_stops_at_water_but_can_walk_over_it_on_a_bridge(self):
        world=replace(scene(),roads=(Road('bridge',((140,150),(240,150)),6,bridge=True,layer=1),))
        session=GameSession(world);session.player.x,session.player.y=150,200
        self.assertFalse(session.navigation.path_is_free((150,200),(220,200),.5))
        session.world.active_profile=session.road_levels.profiles['bridge']
        self.assertTrue(session.navigation.path_is_free((150,150),(220,150),.5))

    def test_local_aircraft_cannot_cross_a_missing_chunk_and_mode_survives_scene_replacement(self):
        world=replace(scene(),loaded_bounds=((0,0,100,300),(200,0,300,300)))
        session=GameSession(world);session.player.x,session.player.y=50,50
        session.select_mode('helicopter')
        self.assertFalse(session.navigation.path_is_free((50,50),(250,50),2))
        next_world=CollisionWorld(world)
        navigation=navigation_for(world,next_world)
        session.set_scene(world,next_world,position=(50,50))
        self.assertEqual(session.mode.key,'helicopter');self.assertIs(session.navigation,navigation)
        self.assertEqual(navigation.mode.key,'helicopter')

    def test_water_sweep_detects_an_island_even_when_both_endpoints_are_wet(self):
        island=((220,140),(230,140),(230,160),(220,160))
        water=replace(scene().surfaces[0],holes=(island,))
        session=GameSession(replace(scene(),surfaces=(water,)))
        session.select_mode('plane');session.player.x,session.player.y=200,150
        session.select_mode('boat')
        self.assertFalse(session.navigation.path_is_free((200,150),(250,150),1.1))

    def test_sprite_atlases_are_shared_and_animation_does_not_allocate_new_textures(self):
        with TemporaryDirectory() as folder:
            library=SpriteLibrary(folder);root=NodePath('actor');actor=ActorSprite(root,library)
            for kind,spec in SPECS.items():
                atlas=library.get(kind);self.assertIs(atlas,library.get(kind))
                self.assertEqual((atlas.getXSize(),atlas.getYSize()),(spec.width*spec.frames,spec.height))
                actor.update(kind,0,True,90,.25)
                actor.update(kind,.2,True,90,.25)
                self.assertEqual(actor.card.getTexture(),atlas)
                frame=sprite_frame(kind,0)
                self.assertEqual((len(frame[0]),len(frame)),(spec.width,spec.height))
                self.assertTrue(any(pixel[3]==0 for row in frame for pixel in row))
            self.assertEqual(len(library.cache),len(SPECS))
            self.assertEqual(root.getNumChildren(),1)
            self.assertEqual(animation_frame('person',1,False),0)
            self.assertNotEqual(sprite_frame('person',1),sprite_frame('person',2))
            actor.update('person',0,False,90,.25)
            self.assertAlmostEqual(root.getH(),0)
            self.assertEqual(actor.frame,3)
            east=sprite_frame('person',3);west=sprite_frame('person',9)
            self.assertEqual(tuple(tuple(reversed(row)) for row in east),west)

    def test_high_altitude_detail_switch_keeps_water_and_restores_ground_groups(self):
        from game_engine.rendering.panda3d.scene import SceneVisuals
        from game_engine.rendering.panda3d.textures import TextureLibrary
        world=scene();root=NodePath('world')
        with TemporaryDirectory() as folder:
            view=SceneVisuals(root,world,TextureLibrary(folder));list(view.build_iter());view.root.show()
            try:
                view.set_detail_level(2)
                self.assertFalse(view.urban.surfaces_root.isHidden())
                self.assertTrue(view.urban.street_root.isHidden())
                self.assertTrue(view.urban.roof_root.isHidden())
                view.set_detail_level(0)
                self.assertFalse(view.urban.street_root.isHidden())
                self.assertFalse(view.urban.roof_root.isHidden())
            finally:view.close()

    def test_unknown_mode_is_rejected_without_changing_active_mode(self):
        session=GameSession(scene())
        with self.assertRaises(ValueError):session.select_mode('unknown')
        self.assertEqual(session.mode.key,'person')

    def test_flight_clearance_includes_taller_building_parts(self):
        from world_builder.models import BuildingPart
        world=scene();building=world.buildings[0]
        part=BuildingPart('tower',building.outer,(),110)
        session=GameSession(replace(world,buildings=(replace(building,parts=(part,)),)))
        self.assertGreaterEqual(session.navigation.flight_height(100,100,90),200)

    def test_large_sea_surface_is_clipped_before_triangulation_and_keeps_island(self):
        from game_engine.rendering.panda3d.terrain_surfaces import surface_node
        from panda3d.core import GeomVertexReader
        from shapely.geometry import Polygon
        sea=Surface('large','water',((-1000,-1000),(1000,-1000),(1000,1000),(-1000,1000)),
                    holes=(((20,20),(30,20),(30,30),(20,30)),),kind='sea')
        node=surface_node(sea,None,bounds=(0,0,60,60))
        data=node.getGeom(0).getVertexData();reader=GeomVertexReader(data,'vertex')
        positions=[tuple(reader.getData3()) for _ in range(data.getNumRows())]
        self.assertTrue(all(0<=x<=60 and 0<=y<=60 for x,y,z in positions))
        area=sum(Polygon([(x,y) for x,y,z in positions[i:i+3]]).area for i in range(0,len(positions),3))
        self.assertAlmostEqual(area,3500)
        self.assertLess(len(positions),40)

    def test_low_plane_is_local_and_airliner_preserves_geographic_flight(self):
        from game_engine.core.mobility import MODE_BY_KEY
        session=GameSession(scene());session.player.x=session.player.y=50
        self.assertTrue(session.select_mode('plane'))
        self.assertEqual(session.mode.clearance,1000)
        self.assertFalse(session.navigation.path_is_free((50,50),(350,50),2))
        self.assertTrue(session.select_mode('airliner'))
        self.assertTrue(session.navigation.path_is_free((50,50),(350,50),2))
        self.assertEqual(MODE_BY_KEY['helicopter'].clearance,300)
        self.assertEqual(session.mode.clearance,5000)
        self.assertEqual(MODE_BY_KEY['rocket'].clearance,200000)
