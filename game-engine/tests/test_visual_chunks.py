"""Riuso, invalidazione locale e annullamento grafico senza finestre o rete."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
from panda3d.core import NodePath,PlaneNode,Point3
from data_store.graphics_cache import GraphicsCache
from data_store.terrain_cache import TerrainCache
from world_builder.geo import GeoFrame,tile_at
from world_builder.models import WorldScene,Building,Road,Surface
from world_builder.terrain.local import attach_terrain
from game_engine.core.visual_chunks import VisualChunkPlanner
from game_engine.core.performance import FrameMetrics
from game_engine.rendering.panda3d.chunks import ChunkSceneVisuals
from game_engine.rendering.panda3d.textures import TextureLibrary


def scene_for(tiles=None,buildings=()):
    """Due tile reali nello stesso riferimento, senza dipendere dai dataset personali."""
    tile=tile_at(41.8992,12.4731)
    tiles=tiles or (tile,)
    frame=GeoFrame.for_tile(tile)
    boxes=tuple(frame.bounds_for(t) for t in tiles)
    bounds=(min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes))
    return WorldScene(tile,(frame.lat,frame.lon),bounds,buildings,'test',loaded_bounds=boxes,tiles=tiles)


class PlaneSource:
    """DEM analitico: consente di controllare vertici identici tra finestre diverse."""
    attribution='test'
    allowed_tiles=None
    def __init__(self,folder):self.folder=Path(folder)
    def sample(self,lat,lon):return np.asarray(lat*120+lon*20,dtype=np.float32)


class VisualChunkTests(unittest.TestCase):
    def test_new_neighbor_reuses_existing_key_but_nearby_building_invalidates_it(self):
        initial=scene_for()
        tile=initial.tiles[0];east=(tile[0],tile[1]+1,tile[2])
        planner=VisualChunkPlanner()
        first=planner.attach(initial).visual_chunks[0]
        wider=scene_for((tile,east))
        self.assertEqual(first.key,planner.attach(wider).visual_chunks[0].key)
        edge=first.scene.bounds[2]
        near=Building('near',((edge+5,10),(edge+15,10),(edge+15,20),(edge+5,20)),(),12)
        self.assertNotEqual(first.key,planner.attach(replace(wider,buildings=(near,))).visual_chunks[0].key)
        far=replace(near,id='far',outer=tuple((x+500,y) for x,y in near.outer))
        self.assertEqual(first.key,planner.attach(replace(wider,buildings=(far,))).visual_chunks[0].key)

    def test_stable_dem_lattice_keeps_existing_graphics_key_and_samples(self):
        initial=scene_for();tile=initial.tiles[0]
        with TemporaryDirectory() as folder:
            source=PlaneSource(folder);cache=TerrainCache(Path(folder)/'cache')
            first=attach_terrain(initial,source=source,cache=cache)
            wider=attach_terrain(scene_for((tile,(tile[0],tile[1]+1,tile[2]))),source=source,cache=cache)
            planner=VisualChunkPlanner()
            a,b=planner.attach(first).visual_chunks[0],planner.attach(wider).visual_chunks[0]
            self.assertEqual(a.key,b.key)
            np.testing.assert_array_equal(a.scene.terrain.heights,b.scene.terrain.heights)
            # La quota usata dalle collisioni non viene sostituita dal ritaglio grafico.
            self.assertIs(first.terrain,a.profile_scene.terrain)

    def test_rebase_and_profile_changes_invalidate_graphics(self):
        scene=scene_for();planner=VisualChunkPlanner()
        a=planner.attach(scene).visual_chunks[0]
        bridge=Road('bridge',((1,1),(20,1)),8,bridge=True)
        self.assertNotEqual(a.key,planner.attach(replace(scene,roads=(bridge,))).visual_chunks[0].key)
        tile=scene.reference_tile
        shifted=replace(scene,reference_tile=(tile[0],tile[1]+1,tile[2]))
        self.assertNotEqual(a.key,planner.attach(shifted).visual_chunks[0].key)

    def test_graph_nodes_are_shared_and_survive_snapshot_swap_and_eviction(self):
        scene=scene_for();edge=scene.bounds[2]
        b=Building('edge',((edge-10,20),(edge+10,20),(edge+10,40),(edge-10,40)),(),12)
        scene=VisualChunkPlanner().attach(replace(scene,buildings=(b,)))
        cache=GraphicsCache();render=NodePath('world')
        with TemporaryDirectory() as folder:
            textures=TextureLibrary(folder)
            first=ChunkSceneVisuals(render,scene,textures,cache)
            list(first.build_iter())
            resource=next(iter(cache.entries.values())).value
            node=resource.root.node()
            second=ChunkSceneVisuals(render,scene,textures,cache)
            list(second.build_iter())
            self.assertEqual((first.created,second.created,second.reused),(1,0,1))
            self.assertGreater(cache.bytes,0)
            self.assertEqual(second.root.find('**/streamed-world').node(),node)
            first.close();first.close()
            self.assertFalse(second.root.find('**/streamed-world').isEmpty())
            self.assertIsNotNone(resource.urban)
            # Il semispazio conservato contiene il centro della tile su tutti e quattro i lati.
            l,b,r,t=scene.bounds
            for path in second.root.findAllMatches('**/+PlaneNode'):
                self.assertGreaterEqual(path.node().getPlane().distToPlane(Point3((l+r)/2,(b+t)/2,0)),0)
            second.urban.toggle()
            self.assertFalse(resource.urban.enabled)
            second.close();cache.close()
            self.assertIsNone(resource.urban)

    def test_cancelled_partial_build_is_not_cached_and_releases_its_root(self):
        scene=VisualChunkPlanner().attach(scene_for())
        cache=GraphicsCache();render=NodePath('world')
        with TemporaryDirectory() as folder:
            view=ChunkSceneVisuals(render,scene,TextureLibrary(folder),cache)
            iterator=view.build_iter();next(iterator)
            self.assertIsNotNone(view.building)
            view.close();iterator.close()
            self.assertEqual(len(cache.entries),0)
            self.assertEqual(render.getNumChildren(),0)

    def test_metrics_retain_loading_spikes(self):
        metrics=FrameMetrics(3)
        for duration in (.01,.02,.5,float('nan'),-1):metrics.record(duration)
        fps,mean,p95=metrics.values()
        self.assertAlmostEqual(fps,3/.53)
        self.assertAlmostEqual(mean,.53/3*1000)
        self.assertEqual(p95,500)

    def test_helicopter_reuses_already_built_ground_geometry(self):
        scene=VisualChunkPlanner().attach(scene_for())
        cache=GraphicsCache();render=NodePath('world')
        with TemporaryDirectory() as folder:
            textures=TextureLibrary(folder)
            ground=ChunkSceneVisuals(render,scene,textures,cache);list(ground.build_iter())
            aerial=ChunkSceneVisuals(render,scene,textures,cache,aerial=True);list(aerial.build_iter())
            self.assertEqual(aerial.created,0);self.assertEqual(aerial.reused,len(scene.visual_chunks))
            aerial.set_detail_level(1);ground.close()
            self.assertFalse(aerial.root.isEmpty())
            aerial.close();cache.close()

    def test_distant_bridges_preserve_keys_but_connected_extensions_invalidate(self):
        scene=scene_for();planner=VisualChunkPlanner();edge=scene.bounds[2]
        local=Road('bridge',((10,50),(edge+200,50)),8,bridge=True)
        base=replace(scene,roads=(local,));first=planner.attach(base).visual_chunks[0]
        distant=Road('far',((edge+1500,500),(edge+1700,500)),8,bridge=True)
        self.assertEqual(first.key,planner.attach(replace(base,roads=(local,distant))).visual_chunks[0].key)
        continuation=Road('continued',((edge+200,50),(edge+1500,50)),8,bridge=True)
        extended=planner.attach(replace(base,roads=(local,continuation))).visual_chunks[0]
        self.assertNotEqual(first.key,extended.key)
        self.assertEqual({r.id for r in extended.profile_scene.roads},{'bridge','continued'})

    def test_progressive_graphics_publishes_proxy_then_refines_without_changing_world(self):
        from concurrent.futures import ThreadPoolExecutor
        import time
        scene=VisualChunkPlanner().attach(scene_for());cache=GraphicsCache()
        with TemporaryDirectory() as folder,ThreadPoolExecutor(max_workers=1) as worker:
            view=ChunkSceneVisuals(NodePath('render'),scene,TextureLibrary(folder),cache,refinement_worker=worker)
            for _ in view.build_iter():time.sleep(.001)
            self.assertEqual(view.pending_details,1)
            self.assertTrue(next(iter(view.resources.values()))[1].aerial)
            deadline=time.monotonic()+5
            while view.pending_details and time.monotonic()<deadline:view.refine();time.sleep(.002)
            self.assertEqual(view.pending_details,0);self.assertEqual(view.refined,1)
            self.assertIs(view.scene,scene)
            self.assertFalse(getattr(next(iter(view.resources.values()))[1],'aerial',False))
            view.close();cache.close()

    def test_closing_a_scene_during_refinement_discards_detached_result(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        import time
        scene=VisualChunkPlanner().attach(scene_for());cache=GraphicsCache()
        with TemporaryDirectory() as folder,ThreadPoolExecutor(max_workers=1) as worker:
            view=ChunkSceneVisuals(NodePath('render'),scene,TextureLibrary(folder),cache,refinement_worker=worker)
            for _ in view.build_iter():time.sleep(.001)
            start=Event();release=Event();original=view.build_full
            def blocked(plan):
                start.set();release.wait(3);return original(plan)
            view.build_full=blocked;view.refine();self.assertTrue(start.wait(2))
            future=view.refinement;view.close();release.set();result=future.result(timeout=4)
            deadline=time.monotonic()+1
            while not result.root.isEmpty() and time.monotonic()<deadline:time.sleep(.002)
            self.assertTrue(result.root.isEmpty());cache.close()

    def test_full_worker_chunks_are_identical_for_ground_and_local_aircraft(self):
        from concurrent.futures import ThreadPoolExecutor
        from game_engine.rendering.panda3d.scene import SceneVisuals
        scene=VisualChunkPlanner().attach(scene_for());cache=GraphicsCache();root=NodePath('render')
        with TemporaryDirectory() as folder,ThreadPoolExecutor(max_workers=1) as worker:
            textures=TextureLibrary(folder)
            ground=ChunkSceneVisuals(root,scene,textures,cache,refinement_worker=worker,progressive=False)
            list(ground.build_iter())
            self.assertEqual(ground.pending_details,0)
            resource=next(iter(ground.resources.values()))[1]
            self.assertIsInstance(resource,SceneVisuals)
            air=ChunkSceneVisuals(root,scene,textures,cache,refinement_worker=worker,progressive=False)
            list(air.build_iter())
            self.assertEqual(air.created,0);self.assertIs(next(iter(air.resources.values()))[1],resource)
            ground.close();air.close();cache.close()

    def test_disk_chunk_survives_fresh_caches_without_calling_mesh_generator(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from game_engine.rendering.panda3d.archive import GraphicsArchive
        scene=VisualChunkPlanner().attach(scene_for(buildings=(Building('h',((20,20),(30,20),(30,30),(20,30)),(),8),)))
        with TemporaryDirectory() as folder,ThreadPoolExecutor(max_workers=1) as worker:
            textures=TextureLibrary(Path(folder)/'png');archive=GraphicsArchive(textures,Path(folder)/'bam')
            cache=GraphicsCache();first=ChunkSceneVisuals(NodePath('first'),scene,textures,cache,refinement_worker=worker,progressive=False,archive=archive)
            list(first.build_iter());self.assertEqual(archive.writes,1)
            expected=first.root.getTightBounds();first.close();cache.close()
            # Ricrea anche libreria/archivio: simula il riavvio del programma.
            textures=TextureLibrary(Path(folder)/'png');archive=GraphicsArchive(textures,Path(folder)/'bam')
            cache=GraphicsCache();second=ChunkSceneVisuals(NodePath('second'),scene,textures,cache,refinement_worker=worker,progressive=False,archive=archive)
            with patch('game_engine.rendering.panda3d.chunks.SceneVisuals',side_effect=AssertionError('Rigenerazione vietata')):
                list(second.build_iter())
            self.assertEqual(second.disk_reused,1);self.assertEqual(archive.writes,0)
            self.assertEqual(second.root.getTightBounds(),expected)
            second.urban.toggle();second.urban.toggle();second.set_detail_level(0)
            second.close();cache.close()

    def test_finished_chunk_releases_temporary_street_geometry(self):
        scene=VisualChunkPlanner().attach(replace(scene_for(),roads=(Road('road',((0,80),(350,80)),8),)))
        cache=GraphicsCache();render=NodePath('world')
        with TemporaryDirectory() as folder:
            view=ChunkSceneVisuals(render,scene,TextureLibrary(folder),cache)
            list(view.build_iter())
            resource=next(iter(view.resources.values()))[1]
            self.assertEqual(resource.street_layout.cache,{})
            self.assertGreater(resource.root.findAllMatches('**/+GeomNode').getNumPaths(),0)
            view.close();cache.close()
