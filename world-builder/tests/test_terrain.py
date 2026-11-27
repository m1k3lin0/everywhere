"""Orientamento, nodata, cache e separazione dalla rete per il primo passo del terreno."""

import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from data_store.terrain_cache import TerrainCache
from world_builder.terrain.hgt import HgtSource,tile_name,read_hgt
from world_builder.terrain.surface import sample_patch,relief_colors
from world_builder.terrain.local import load_patch
from world_builder.terrain.download import required_tiles,download_tile


class TerrainTests(unittest.TestCase):
    def setUp(self):
        """Piccolo HGT reale come formato, con un piano inclinato misurabile analiticamente."""
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        yy,xx=np.indices((1201,1201))
        self.data=(3000+xx-2*yy).astype(">i2")
        self.write()

    def write(self,name="N41E015"):
        """Scrive i campioni da nord a sud, nel byte order del formato HGT."""
        path=self.folder/(name+".hgt.gz")
        path.write_bytes(gzip.compress(self.data.tobytes()))
        return path

    def test_bilinear_interpolation_and_north_south_orientation(self):
        source=HgtSource(self.folder)
        self.assertAlmostEqual(source.height_at(41.75,15.25),2700,places=6)
        self.assertAlmostEqual(source.height_at(41,15),600,places=6)
        self.assertAlmostEqual(source.height_at(42-300.5/1200,15+300.5/1200),2699.5,places=6)

    def test_negative_coordinates_use_south_west_tile(self):
        self.assertEqual(tile_name(-.01,-.01),"S01W001")
        self.assertEqual(required_tiles(41.70643,15.7277,8000),["N41E015"])

    def test_nodata_never_creates_fake_zero_elevation(self):
        self.data[300:302,300:302]=-32768
        self.write()
        with self.assertRaisesRegex(ValueError,"Quote mancanti"):
            HgtSource(self.folder).height_at(42-300.5/1200,15+300.5/1200)

    def test_missing_and_corrupt_tiles_fail_before_rendering(self):
        with self.assertRaisesRegex(ValueError,"DEM locale assente"):
            HgtSource(self.folder).height_at(40.5,15.5)
        path=self.folder/"bad.hgt"
        path.write_bytes(b"invalid")
        with self.assertRaises(ValueError):read_hgt(path)

    def test_decoded_tile_cache_has_a_fixed_limit(self):
        self.write("N41E016")
        source=HgtSource(self.folder,max_tiles=1)
        source.height_at(41.75,15.25)
        source.height_at(41.75,16.25)
        self.assertEqual(tuple(source.tiles),("N41E016",))

    def test_patch_cache_and_preview_are_entirely_offline(self):
        cache=TerrainCache(self.folder/"cache")
        source=HgtSource(self.folder)
        with patch("requests.get",side_effect=AssertionError("rete vietata")):
            first=load_patch(41.7,15.7,1000,50,source=source,cache=cache)
            with patch.object(source,"sample",side_effect=AssertionError("cache non riutilizzata")):
                second=load_patch(41.7,15.7,1000,50,source=source,cache=cache)
        np.testing.assert_array_equal(first.heights,second.heights)
        self.assertEqual(first.heights.shape,(21,21))
        colors=relief_colors(first)
        self.assertTrue(np.isfinite(colors).all())
        self.assertGreater(colors.min(),.2)
        np.testing.assert_array_equal(first.heights,second.heights)

    def test_limits_and_source_changes_invalidate_cached_patch(self):
        source=HgtSource(self.folder)
        with self.assertRaises(ValueError):sample_patch(source,41.7,15.7,8000,1)
        cache=TerrainCache(self.folder/"cache")
        first=load_patch(41.7,15.7,1000,50,source=source,cache=cache)
        self.data+=100
        self.write()
        second=load_patch(41.7,15.7,1000,50,source=HgtSource(self.folder),cache=cache)
        np.testing.assert_allclose(second.heights-first.heights,100,atol=.001)

    def test_failed_download_never_publishes_incomplete_dem(self):
        class Response:
            """Simula una risposta troncata, senza aprire alcuna connessione."""
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def raise_for_status(self):pass
            def iter_content(self,*args):
                yield b"not a gzip"
        with patch("requests.get",return_value=Response()):
            with self.assertRaises((OSError,ValueError)):
                download_tile("N40E015",self.folder)
        self.assertFalse((self.folder/"N40E015.hgt.gz").exists())
        self.assertFalse(list(self.folder.glob(".*.hgt.gz")))

    def test_terrain_keeps_geographic_elevation_when_scene_reference_changes(self):
        from dataclasses import replace
        from world_builder.geo import GeoFrame,tile_at
        from world_builder.models import WorldScene,Building
        from world_builder.terrain.local import attach_terrain
        frame=GeoFrame.for_tile(tile_at(41.7,15.7))
        b=Building("test",((100,100),(120,100),(120,120),(100,120)),(),12)
        scene=WorldScene(frame.tile,(frame.lat,frame.lon),(0,0,500,500),(b,),"test")
        cache=TerrainCache(self.folder/"cache")
        source=HgtSource(self.folder)
        first=attach_terrain(scene,source=source,cache=cache)
        shifted_frame=GeoFrame.for_tile((frame.tile[0],frame.tile[1]+1,frame.tile[2]))
        dx,dy=shifted_frame.project(*frame.geographic(0,0))
        shifted=replace(scene,reference_tile=shifted_frame.tile,
                        origin_latlon=(shifted_frame.lat,shifted_frame.lon),bounds=(dx,dy,dx+500,dy+500),
                        buildings=(replace(b,outer=tuple((x+dx,y+dy) for x,y in b.outer)),))
        second=attach_terrain(shifted,source=source,cache=cache)
        expected=source.height_at(*frame.geographic(110,110))
        self.assertAlmostEqual(float(first.terrain.height_at(110,110)),expected,places=3)
        self.assertAlmostEqual(float(second.terrain.height_at(110+dx,110+dy)),expected,places=3)
        self.assertIs(first.buildings,scene.buildings)
        self.assertIsNone(scene.terrain)
