"""Pacchetti permanenti: portabilita, ripresa e gioco senza sorgenti o generatori."""
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from dataclasses import replace
from io import StringIO
import unittest,json,numpy as np
from shapely.geometry import box,Polygon
from world_builder.geo import GeoFrame,tile_at,tile_bounds
from world_builder.area_build import prepare_area,area_tiles
from world_builder.progress import Progress
from world_builder.prepared import PreparedProvider
from data_store.area_package import PackageIndex,inside

class FixtureProvider:
    """Piccola sorgente sintetica con identita OSM stabili fra chunk adiacenti."""
    def __init__(self):
        self.dataset=self;self.name='Fixture';self.id='a'*32
        self.coverage=box(15.70,41.68,15.76,41.74);self.calls=0
    def available(self,tile):
        s,w,n,e=tile_bounds(tile);return self.coverage.intersects(box(w,s,e,n))
    def fetch(self,tile,protected=()):
        self.calls+=1;f=GeoFrame.for_tile(tile);x,y=f.project(41.70643,15.72770)
        s,w,n,e=tile_bounds(tile)
        return {'chunk':{'z':tile[0],'x':tile[1],'y':tile[2],'origin':{'lat':f.lat,'lon':f.lon},'projection':{'kx':f.kx,'ky':f.ky},
          'buildings':[{'id':'house','outer':[(x+30,y+30),(x+45,y+30),(x+45,y+45),(x+30,y+45)],'height':8}],
          'roads':[{'id':'street','points':[(x-180,y-60),(x+180,y-60)],'width':5},
                   {'id':'bridge','points':[(x-30,y+70),(x+70,y+70)],'width':5,'bridge':True,'layer':1}],
          'green':[{'id':'park','outer':[(x-120,y+20),(x-60,y+20),(x-60,y+90),(x-120,y+90)],'kind':'park'}],
          'barriers':[{'id':'wall','points':[(x+60,y-30),(x+60,y+30)],'kind':'wall','height':2}],
          'street_objects':[{'id':'bench','point':[x-90,y+40],'kind':'bench','height':.95}],
          'domain':[{'outer':[(w,s),(e,s),(e,n),(w,n)],'holes':[]}]}}
    def close(self):pass


def options(output):
    return SimpleNamespace(region='italy',dataset=None,no_download=True,name='fixture',lat=41.70643,lon=15.72770,
        all=False,bbox=None,radius_km=.32,flat=True,output=Path(output),force=False,plan=False)

class PreparedAreaTests(unittest.TestCase):
    def test_package_is_portable_and_runtime_only_reads_ready_data(self):
        with TemporaryDirectory() as folder:
            args=options(Path(folder)/'area');provider=FixtureProvider();progress=Progress(StringIO())
            with patch('requests.get',side_effect=AssertionError('Rete vietata')):
                root=prepare_area(args,provider=provider,progress=progress)
            package=PreparedProvider(root);f=GeoFrame.for_tile(tile_at(args.lat,args.lon))
            tiles=tuple(area_tiles(package.coverage))
            from game_engine.core.collision import CollisionWorld
            with patch('requests.get',side_effect=AssertionError('Rete vietata')),patch('world_builder.scene.compose_snapshot',side_effect=AssertionError('Parsing vietato')),patch('game_engine.core.standard_buildings.stylize_scene',side_effect=AssertionError('Classificazione vietata')):
                snapshot=package.snapshot(tuple(package.seed(t) for t in tiles),f)
            scene=snapshot[1];self.assertEqual(len(scene.tiles),len(tiles));self.assertEqual(len(scene.buildings),1)
            self.assertTrue(package.contains(args.lat,args.lon));self.assertFalse(package.contains(0,0))
            center=Polygon(scene.buildings[0].outer).representative_point()
            self.assertFalse(snapshot[2].path_is_free((center.x,center.y),(center.x,center.y),.5))
            self.assertTrue(scene.barrier_runs);self.assertTrue(scene.road_profiles)
            from game_engine.core.road_levels import RoadLevels
            with patch('game_engine.core.road_levels.unary_union',side_effect=AssertionError('Profili gia preparati')):
                levels=RoadLevels(scene)
            self.assertIn('bridge',levels.profiles)
            entry=package.index.entry(tiles[0])
            with np.load(inside(root,entry['mesh']),allow_pickle=False) as arrays:
                self.assertEqual(arrays['instances'].shape[1],9)
                self.assertLess(int(arrays['indices'].max()),len(arrays['positions']))
                self.assertEqual(arrays['colors'].dtype,np.uint8)
                self.assertTrue(all(a.dtype.kind!='O' for a in (arrays[k] for k in arrays.files)))
            from game_engine.rendering.panda3d.prepared import PreparedModels,PreparedChunkVisuals
            from data_store.graphics_cache import GraphicsCache
            from panda3d.core import NodePath
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=1) as worker,patch('game_engine.rendering.panda3d.scene.SceneVisuals.__init__',side_effect=AssertionError('Generazione vietata')):
                models=PreparedModels(package);cache=GraphicsCache()
                view=PreparedChunkVisuals(NodePath('world'),scene,None,cache,provider=package,models=models,refinement_worker=worker)
                list(view.build_iter());self.assertEqual(view.disk_reused,len(tiles))
                view.close();cache.close();models.close()
            package.close()
            # Ripresa completa: non deve richiamare il compilatore delle mesh.
            with patch('game_engine.rendering.panda3d.area_compile.AreaCompiler.compile',side_effect=AssertionError('Ricompilazione vietata')):
                prepare_area(args,provider=FixtureProvider(),progress=Progress(StringIO()))

    def test_interruption_resumes_completed_chunks_and_missing_files_are_rebuilt(self):
        from game_engine.rendering.panda3d.area_compile import AreaCompiler
        original=AreaCompiler.compile
        with TemporaryDirectory() as folder:
            args=options(Path(folder)/'area');count=[0]
            def interrupt(compiler,*a,**kw):
                count[0]+=1
                if count[0]==2:raise KeyboardInterrupt()
                return original(compiler,*a,**kw)
            with patch.object(AreaCompiler,'compile',interrupt),self.assertRaises(KeyboardInterrupt):
                prepare_area(args,provider=FixtureProvider(),progress=Progress(StringIO()))
            self.assertFalse((args.output/'manifest.json').exists())
            work=next((args.output/'.work').glob('*.sqlite'));index=PackageIndex(work)
            self.assertEqual(index.count(),1);index.close()
            prepare_area(args,provider=FixtureProvider(),progress=Progress(StringIO()))
            package=PreparedProvider(args.output);tile=next(area_tiles(package.coverage));entry=package.index.entry(tile)
            inside(args.output,entry['mesh']).unlink();package.close()
            called=[]
            def tracked(compiler,*a,**kw):called.append(a);return original(compiler,*a,**kw)
            with patch.object(AreaCompiler,'compile',tracked):prepare_area(args,provider=FixtureProvider(),progress=Progress(StringIO()))
            self.assertEqual(len(called),1)
            # Anche una libreria condivisa interrotta deve essere ripristinata.
            package=PreparedProvider(args.output)
            keys=inside(args.output,package.metadata['assets']+'/model-keys.json');keys.unlink();package.close()
            with patch.object(AreaCompiler,'compile',side_effect=AssertionError('Tile gia pronta')):
                prepare_area(args,provider=FixtureProvider(),progress=Progress(StringIO()))
            self.assertTrue(keys.is_file())
            # --force ripara anche corruzioni che non cambiano la lunghezza.
            path=inside(args.output,entry['mesh']);raw=path.read_bytes();path.write_bytes(b'BAD!'+raw[4:])
            args.force=True;called.clear()
            with patch.object(AreaCompiler,'compile',tracked):prepare_area(args,provider=FixtureProvider(),progress=Progress(StringIO()))
            package=PreparedProvider(args.output);self.assertEqual(len(called),package.metadata['tiles']);self.assertIsNotNone(package.seed(tile));package.close()

    def test_progress_reports_percent_and_eta_without_claiming_unknown_duration(self):
        stream=StringIO();p=Progress(stream);p.start('Indice');self.assertIn('ETA non disponibile',stream.getvalue())
        p.start('Chunk',4);p.update(2);p.report(force=True)
        self.assertIn('50.0%',stream.getvalue());self.assertIn('ETA',stream.getvalue())

    def test_prepared_neighbor_terrain_shares_exact_samples_at_tile_edges(self):
        from world_builder.area_build import global_terrain
        from world_builder.models import WorldScene
        from world_builder.prepared import transform_scene
        from game_engine.core.prepared_scene import stitch_terrain
        from game_engine.core.visual_chunks import terrain_window
        class Elevation:
            attribution='Synthetic plane'
            def sample(self,lat,lon):return 1200+1000*(lat-41.7)+500*(lon-15.7)
        tile=tile_at(41.70643,15.72770);frame=GeoFrame.for_tile(tile);scenes=[]
        for key in (tile,(tile[0],tile[1]+1,tile[2])):
            f=GeoFrame.for_tile(key)
            local=WorldScene(key,(f.lat,f.lon),f.bounds_for(key),(),'test')
            local=global_terrain(local,Elevation())
            local=replace(local,terrain=terrain_window(local.terrain,local.bounds,40))
            scenes.append(transform_scene(local,frame)[0])
        terrain=stitch_terrain(scenes,frame);x=frame.bounds_for(tile)[2]
        y=np.linspace(30,350,9);lat=frame.lat+y/frame.ky;lon=frame.lon+x/frame.kx
        np.testing.assert_allclose(terrain.height_at(x,y),Elevation().sample(lat,lon),atol=.001)
