"""Volo geografico, LOD economico e ritorno alla navigazione locale senza dati inventati."""
from dataclasses import replace
import unittest
import numpy as np
from panda3d.core import NodePath,Camera
from world_builder.geo import GeoFrame,tile_at
from world_builder.models import WorldScene,Building,Road
from world_builder.terrain.surface import TerrainPatch
from game_engine.core.session import GameSession
from game_engine.core.mobility import MODE_BY_KEY
from game_engine.rendering.panda3d.aerial import AerialSceneVisuals
from game_engine.rendering.panda3d.camera import TopDownCamera
from game_engine.rendering.panda3d.settings import VIEW
from world_builder.streaming import WorldStream
from world_builder.settings import StreamSettings

class OverviewModeTests(unittest.TestCase):
    def scene(self,lat=41.6,lon=15.9):
        """Un mondo locale minuscolo in un riferimento geografico realistico."""
        tile=tile_at(lat,lon);frame=GeoFrame.for_tile(tile)
        return WorldScene(tile,(frame.lat,frame.lon),(0,0,300,300),(),'test')

    def test_global_flight_crosses_local_bounds_but_descent_requires_local_data(self):
        session=GameSession(self.scene());session.player.x=session.player.y=100
        self.assertTrue(session.select_mode('airliner'))
        for _ in range(20):session.move(1,0,.05)
        self.assertGreater(session.player.x,300)
        self.assertTrue(session.position_is_free())
        self.assertFalse(session.select_mode('helicopter'))
        self.assertFalse(session.select_mode('person'))
        self.assertEqual(session.mode.key,'airliner')
        self.assertTrue(session.select_mode('rocket'))
        self.assertGreater(session.mode.speed,MODE_BY_KEY['plane'].speed)
        self.assertGreater(session.mode.view_width,MODE_BY_KEY['plane'].view_width)

    def test_geographic_travel_wraps_longitude_and_clamps_the_poles(self):
        session=GameSession(self.scene(84.9,179.99));session.select_mode('rocket')
        for _ in range(100):session.move(1,1,.05)
        lat,lon=GeoFrame.for_tile(session.scene.reference_tile).geographic(session.player.x,session.player.y)
        self.assertLessEqual(lat,85.05112878);self.assertTrue(-180<=lon<180)
        self.assertTrue(session.position_is_free())

    def test_camera_far_plane_supports_continental_view_and_stays_vertical(self):
        camera=NodePath(Camera('camera'));view=TopDownCamera(camera,camera.node(),16/9,VIEW,0)
        view.maximum_width=24000000;view.width=12000000;view.follow(0,0,640)
        self.assertGreater(view.lens.getFar(),camera.getZ())
        self.assertAlmostEqual(camera.getP(),-90)

    def test_helicopter_builder_omits_furniture_and_handles_elevation(self):
        scene=self.scene();frame=GeoFrame.for_tile(scene.reference_tile)
        xs=ys=np.linspace(0,300,17);heights=np.full((17,17),120.)
        terrain=TerrainPatch(frame,xs,ys,heights,'test')
        scene=replace(scene,terrain=terrain,buildings=(Building('house',((50,50),(75,50),(75,75),(50,75)),(),12),),roads=(Road('street',((0,100),(300,100)),6),))
        view=AerialSceneVisuals(NodePath('render'),scene,None)
        try:
            list(view.build_iter())
            names=[p.getName() for p in view.root.findAllMatches('**/+GeomNode')]
            self.assertIn('roofs',names);self.assertIn('roads',names)
            self.assertNotIn('furniture',names);self.assertLess(len(names),10)
        finally:view.close()

    def test_local_prefetch_radius_does_not_expand_to_national_tile_counts(self):
        from unittest.mock import Mock
        provider=Mock();provider.seed.return_value=None
        stream=WorldStream(41.6,15.9,StreamSettings(),provider)
        try:
            stream.set_radius(2);self.assertEqual(len(stream.wanted),25)
            self.assertEqual(stream.sources.capacity,25)
            stream.set_radius(3);self.assertEqual(len(stream.wanted),49)
            stream.set_radius(4);self.assertEqual(len(stream.wanted),81)
            stream.set_radius(1);self.assertEqual(len(stream.wanted),9)
            self.assertEqual(stream.sources.capacity,16)
        finally:stream.close()

    def test_geographic_renderer_preselects_tiles_and_avoids_large_scale_culling(self):
        import time
        from game_engine.rendering.panda3d.overview import OverviewVisuals
        class Source:
            def tile(self,key,continents):return ((0,(((0,0,0),(1,0,0),(1,1,0)),)),),()
            def globe_texture(self):return np.full((8,16,4),255,np.uint8)
        view=OverviewVisuals(NodePath('render'),source_factory=Source)
        try:
            deadline=time.monotonic()+2
            while time.monotonic()<deadline:
                view.update(41.6,15.9,12000000,(0,0),True)
                if view.ready and view.ready==len(view.wanted):break
                time.sleep(.002)
            self.assertEqual(view.ready,len(view.wanted));self.assertGreater(view.ready,0)
            self.assertLessEqual(len(view.cache),72)
            self.assertTrue(view.root.node().getBounds().isInfinite())
            self.assertTrue(view.root.node().isFinal())
            from panda3d.core import DepthTestAttrib
            self.assertEqual(view.ocean.getNetState().getAttrib(DepthTestAttrib).getMode(),DepthTestAttrib.MNone)
            self.assertEqual(view.ocean.getBinDrawOrder(),0)
        finally:view.close()

    def test_aircraft_uses_a_regional_scale_and_globe_basis_is_orthonormal(self):
        from game_engine.core.globe import globe_basis
        plane=MODE_BY_KEY['airliner'];rocket=MODE_BY_KEY['rocket']
        self.assertTrue(100000<=plane.view_width<=220000)
        self.assertLess(plane.clearance,20000)
        self.assertGreater(rocket.view_width,plane.view_width*20)
        for lat,lon in ((0,0),(41.6,15.9),(80,179.99),(-70,-170)):
            basis=np.asarray(globe_basis(lat,lon))
            np.testing.assert_allclose(basis@basis.T,np.eye(3),atol=1e-12)
            np.testing.assert_allclose(globe_basis(lat,lon),globe_basis(lat,lon+360),atol=1e-12)
            np.testing.assert_allclose(np.cross(basis[0],basis[1]),basis[2],atol=1e-12)

    def test_new_key_order_and_high_altitude_speeds(self):
        from game_engine.core.mobility import MODES
        self.assertEqual([m.key for m in MODES],['person','helicopter','plane','boat','airliner','rocket'])
        self.assertGreater(MODE_BY_KEY['airliner'].speed,1000)
        self.assertGreater(MODE_BY_KEY['rocket'].speed,150000)
