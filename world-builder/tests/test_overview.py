"""Cartografia sintetica: ritaglio, isole, antimeridiano e costi indipendenti dai chunk OSM."""
import gzip,json,tempfile,unittest
from pathlib import Path
from world_builder.overview import OverviewSource,visible_tiles,world_point,latitude
from shapely.geometry import Polygon

class OverviewTests(unittest.TestCase):
    def test_tile_triangulation_preserves_holes_and_reuses_cpu_result(self):
        outer=((1,1),(12,1),(12,12),(1,12),(1,1));hole=((3,3),(7,3),(7,7),(3,7),(3,3))
        geometry={'type':'Polygon','coordinates':[outer,hole]}
        document={'version':1,'layers':{'countries':[['Test',geometry]],'continents':[['Test',geometry]],'cities':[['City',[9,9],500000]]}}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'map.gz';path.write_bytes(gzip.compress(json.dumps(document).encode()))
            source=OverviewSource(path);data=source.tile((2,2,1))
            self.assertIs(data,source.tile((2,2,1)))
            groups,cities=data;self.assertEqual(len(cities),1)
            faces=[face for _,faces in groups for face in faces]
            self.assertTrue(faces)
            # In questa tile x=2 e y normalizzata parte da .5: il cortile resta vuoto.
            x,y=world_point(5,5);point=(x*4-2,y*4-2)
            from shapely.geometry import Point
            self.assertFalse(any(Polygon([(x,y) for x,y,z in face]).covers(Point(*point)) for face in faces))
            self.assertEqual(source.tile((2,0,1)),((),()))
            self.assertFalse(source.tile((2,2,1),True)[1])
            self.assertTrue(all(-1e-6<=v<=1+1e-6 for face in faces for vertex in face for v in vertex[:2]))

    def test_prefetch_stays_bounded_at_all_scales_and_wraps_the_dateline(self):
        for lat in (0,40,80,85):
            for width in (630000,1800000,3600000,4200000,12000000,24000000):
                tiles=visible_tiles(lat,179.9,width)
                self.assertLessEqual(len(tiles),96)
                self.assertEqual(len(tiles),len(set(tiles)))
                self.assertTrue(all(0<=x<2**z and 0<=y<2**z for z,x,y in tiles))
        tiles=visible_tiles(0,179.99,1800000)
        self.assertTrue(any(x==0 for z,x,y in tiles))
        self.assertTrue(any(x==2**z-1 for z,x,y in tiles))
        self.assertEqual(world_point(0,-180),world_point(0,180))
        self.assertAlmostEqual(latitude(world_point(65,20)[1]),65)

    def test_regional_settlements_are_real_points_and_globe_keeps_its_texture_cached(self):
        import numpy as np
        geometry={'type':'Polygon','coordinates':[[[-20,-20],[20,-20],[20,20],[-20,20],[-20,-20]]]}
        document={'version':1,'layers':{'countries':[['Test',geometry]],'continents':[['Test',geometry]],'cities':[['Town',[9,9],500000]]}}
        regional={'version':1,'cities':[['Town',[9.01,9.01],12000],['Village',[10,10],1500]]}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'map.gz';path.write_bytes(gzip.compress(json.dumps(document).encode()))
            (path.parent/'settlements.json.gz').write_bytes(gzip.compress(json.dumps(regional).encode()))
            source=OverviewSource(path)
            self.assertEqual(len(source.cities),2)
            self.assertIn(['Village',[10,10],1500],source.cities)
            rgba=source.relief_tile((6,33,30),17)
            self.assertEqual(rgba.shape,(17,17,4));self.assertEqual(rgba.dtype,np.uint8)
            self.assertIs(rgba,source.relief_tile((6,33,30),17))
            globe=source.globe_texture(64)
            self.assertEqual(globe.shape,(32,64,4));self.assertIs(globe,source.globe_texture(64))
            # Entrambi i colori devono esistere: terra nota e oceano derivano dalla geometria.
            self.assertGreater(len(np.unique(globe.reshape(-1,4),axis=0)),1)
