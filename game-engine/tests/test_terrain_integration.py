"""Terreno grafico, raccordi e movimento pedonale indipendente dalla pendenza."""

from dataclasses import replace
from types import SimpleNamespace
import unittest
import numpy as np
from panda3d.core import NodePath,Camera
from world_builder.models import WorldScene,Building
from world_builder.geo import GeoFrame,tile_at
from world_builder.terrain.surface import TerrainPatch
from game_engine.core.terrain import drape_faces,building_base,foundation_faces
from game_engine.core.session import GameSession,prepare_game_snapshot
from game_engine.rendering.panda3d.renderer import PandaRenderer
from game_engine.rendering.panda3d.camera import TopDownCamera
from game_engine.rendering.panda3d.settings import VIEW


def patch():
    """Rilievo volutamente non planare, con una cuspide al centro di quattro celle."""
    return TerrainPatch(GeoFrame.for_tile(tile_at(41.7,15.7)),np.array((0.,30.,60.)),
                        np.array((0.,30.,60.)),np.array(((500.,500.,500.),(500.,525.,500.),(500.,500.,500.))),"test")


class TerrainIntegrationTests(unittest.TestCase):
    def test_draping_preserves_area_and_follows_every_triangle_exactly(self):
        terrain=patch()
        faces=[((1.,1.,.02),(59.,1.,.02),(59.,59.,.02)),
               ((1.,1.,.02),(59.,59.,.02),(1.,59.,.02))]
        result=drape_faces(faces,terrain)
        area=0
        for face in result:
            p,q,r=face
            area+=abs((q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]))/2
            for x,y,z in face:
                self.assertAlmostEqual(z-float(terrain.height_at(x,y)),.02,places=6)
            center=np.mean(face,axis=0)
            self.assertAlmostEqual(center[2]-float(terrain.height_at(*center[:2])),.02,places=6)
        self.assertAlmostEqual(area,58*58,places=6)
        self.assertGreater(len(result),2)

    def test_roof_base_is_horizontal_and_foundation_reaches_the_ground(self):
        terrain=patch()
        b=Building("house",((10,10),(30,10),(30,30),(10,30)),(),12)
        base=building_base(b,terrain)
        self.assertAlmostEqual(base,525)
        faces=foundation_faces(b,terrain,base)
        self.assertTrue(faces)
        self.assertTrue(all(z<=base+1e-6 for face in faces for x,y,z in face))
        self.assertTrue(any(abs(z-float(terrain.height_at(x,y)))<1e-6 for face in faces for x,y,z in face))

    def test_speed_and_collision_results_are_identical_on_flat_and_sloping_scenes(self):
        b=Building("wall",((40,0),(41,0),(41,60),(40,60)),(),12)
        flat=WorldScene((16,0,0),(0,0),(0,0,60,60),(b,),"test")
        slope=replace(flat,terrain=patch())
        first,second=GameSession(flat),GameSession(slope)
        for session in (first,second):
            session.player.x,session.player.y=10,20
            session.player.speed=108
            for _ in range(30):session.move(1,0,.05)
        self.assertAlmostEqual(first.player.x,second.player.x)
        self.assertAlmostEqual(first.player.y,second.player.y)
        self.assertLess(second.player.x,40)

    def test_marker_and_camera_follow_elevation_without_modifying_xy(self):
        terrain=patch()
        marker=NodePath("marker")
        stub=SimpleNamespace(player=SimpleNamespace(x=30,y=30),player_visual=marker,
                             terrain_height=lambda:float(terrain.height_at(30,30)),
                             player_height=lambda:float(terrain.height_at(30,30)))
        PandaRenderer.sync_player_visual(stub)
        self.assertAlmostEqual(marker.getZ(),525.2,places=3)
        root=NodePath("world")
        camera=root.attachNewNode(Camera("camera"))
        view=TopDownCamera(camera,camera.node(),16/9,VIEW,20)
        view.follow(30,30,ground_height=525)
        self.assertGreater(camera.getZ(),550)
        self.assertEqual((camera.getX(),camera.getY()),(30,30))

    def test_snapshot_builder_injects_terrain_before_collision_construction(self):
        frame=GeoFrame.for_tile(tile_at(41.7,15.7))
        source={"z":frame.tile[0],"x":frame.tile[1],"y":frame.tile[2],
                "origin":{"lat":frame.lat,"lon":frame.lon},"buildings":[]}
        terrain=patch()
        _,scene,world=prepare_game_snapshot((source,),frame,terrain_builder=lambda s:replace(s,terrain=terrain))
        self.assertIs(scene.terrain,terrain)
        self.assertTrue(world.path_is_free((10,10),(20,20),.5))

    def test_draping_clips_random_triangles_and_preserves_affine_offsets(self):
        from shapely.geometry import Polygon,box
        from shapely.ops import unary_union
        rng=np.random.default_rng(914)
        terrain=TerrainPatch(GeoFrame.for_tile(tile_at(41.7,15.7)),np.arange(-30,91,30,dtype=float),
                             np.arange(-20,101,40,dtype=float),rng.uniform(100,500,(4,5)),'non-planar')
        bounds=box(-30,-20,90,100)
        for _ in range(24):
            xy=rng.uniform((-80,-70),(140,150),(3,2))
            face=tuple((x,y,.02+x*.001+y*.002) for x,y in xy)
            result=drape_faces([face],terrain)
            expected=Polygon(xy).intersection(bounds)
            polygons=[Polygon([(x,y) for x,y,z in tri]) for tri in result]
            actual=unary_union(polygons)
            self.assertLess(actual.symmetric_difference(expected).area,1e-6)
            self.assertAlmostEqual(sum(p.area for p in polygons),expected.area,places=6)
            for tri in result:
                for x,y,z in (*tri,tuple(np.mean(tri,axis=0))):
                    self.assertAlmostEqual(z-terrain.height_at(x,y),.02+x*.001+y*.002,places=6)

    def test_long_diagonal_strip_visits_crossed_cells_without_quadratic_clipping(self):
        from unittest.mock import patch as mock_patch
        from game_engine.core.terrain import clip_polygon
        axis=np.arange(0,2001,10,dtype=float)
        terrain=TerrainPatch(GeoFrame.for_tile(tile_at(41.7,15.7)),axis,axis,np.zeros((201,201)),'flat')
        faces=[((0,0,.02),(2000,1999,.02),(2000,2000,.02)),
               ((0,0,.02),(2000,2000,.02),(0,1,.02))]
        with mock_patch('game_engine.core.terrain.clip_polygon',wraps=clip_polygon) as clipping:
            result=drape_faces(faces,terrain)
        self.assertLess(clipping.call_count,6000)
        area=sum(abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/2 for a,b,c in result)
        self.assertAlmostEqual(area,2000,places=5)
