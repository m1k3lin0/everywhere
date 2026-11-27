"""Il client offline non usa HTTP e rifiuta i punti esterni prima della finestra."""

from contextlib import redirect_stderr
from dataclasses import replace
import io
from pathlib import Path
import osmium
from world_builder.osm.importer import build_dataset
import sys
import tempfile
import unittest
from unittest.mock import patch

CLIENT = Path(__file__).resolve().parents[1]
ROOT = CLIENT.parent

from world_builder.provider import DatasetProvider
from world_builder.models import Surface, WorldScene
from game_engine.core.player import can_stand
from game_engine.core.collision import CollisionWorld
from game_engine.cli import main
from world_builder.settings import StreamSettings
from world_builder.geo import GeoFrame, tile_at
from world_builder.scene import compose_snapshot
from data_store.chunk_cache import GeneratedCache
from world_builder.sources.local_pbf import LazyDataset, register_pbf
from game_engine.rendering.panda3d.roads import create_ground_node


class OfflineDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.dataset = cls.folder / "sample.world.sqlite"
        cls.source = cls.folder / "sample.osm.pbf"
        with osmium.SimpleWriter(cls.source) as writer:
            for obj in osmium.FileProcessor(ROOT / "world-builder/tests/fixtures/town.osm"):
                writer.add(obj)
        build_dataset(cls.source, ROOT / "world-builder/tests/fixtures/coverage.geojson",
                      cls.dataset, name="Fixture")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def provider(self, quota=256 * 1024**2):
        def factory(root, identity, max_bytes, days):
            return GeneratedCache(self.folder / "cache", identity, max_bytes, days)
        with patch("world_builder.provider.GeneratedCache", side_effect=factory):
            return DatasetProvider(self.dataset, StreamSettings(max_disk_bytes=quota))

    def test_fetch_and_regeneration_use_only_local_files(self):
        provider = self.provider(quota=1)
        tile = tile_at(41.70643, 15.72770)
        with patch("socket.socket", side_effect=AssertionError("Rete vietata")):
            first = provider.fetch(tile)["chunk"]
            self.assertIsNone(provider.seed(tile))
            second = provider.fetch(tile)["chunk"]
        self.assertEqual(first["buildings"], second["buildings"])
        self.assertTrue(self.dataset.exists())

    def test_lazy_provider_builds_from_source_and_publishes_masked_scene(self):
        manifest = self.folder / "lazy.world.json"
        register_pbf(self.source,
                     ROOT / "world-builder/tests/fixtures/coverage.geojson", manifest, name="Lazy")
        lazy = LazyDataset(manifest, cache_root=self.folder / "sectors")
        def cache(root, identity, max_bytes, days):
            return GeneratedCache(self.folder / "lazy-chunks", identity, max_bytes, days)
        with patch("world_builder.provider.open_dataset", return_value=lazy), \
             patch("world_builder.provider.GeneratedCache", side_effect=cache):
            provider = DatasetProvider(manifest, StreamSettings())
        tile = tile_at(41.70643, 15.72770)
        with patch("socket.socket", side_effect=AssertionError("Rete vietata")):
            chunk = provider.fetch(tile)["chunk"]
        self.assertIsNotNone(provider.seed(tile))
        scene = compose_snapshot((chunk,), GeoFrame.for_tile(tile))
        self.assertEqual(len(scene.buildings), 2)
        self.assertTrue(scene.playable_polygons)
        self.assertTrue(any(b.holes for b in scene.buildings))
        provider.close()
        self.assertTrue(lazy.closed)

    def test_start_outside_dataset_never_opens_window(self):
        provider = self.provider()
        with patch("game_engine.cli.DatasetProvider", return_value=provider), \
             patch("game_engine.rendering.panda3d.app.GameApplication") as window, \
             patch.object(sys, "argv", ["play", "--dataset", str(self.dataset), "--lat", "41.8992", "--lon", "12.4731"]), \
             redirect_stderr(io.StringIO()) as output:
            with self.assertRaises(SystemExit) as result:
                main()
            self.assertEqual(result.exception.code, 1)
            self.assertIn("fuori dal dataset", output.getvalue())
            window.assert_not_called()

    def test_precise_coverage_blocks_unavailable_corner_inside_tile_bbox(self):
        provider = self.provider()
        tile = tile_at(41.70643, 15.72770)
        scene = compose_snapshot((provider.fetch(tile)["chunk"],), GeoFrame.for_tile(tile))
        frame = GeoFrame.for_tile(tile)
        # Punto nel bounding box dell'estratto, ma nella rientranza esclusa.
        self.assertFalse(provider.contains(41.708, 15.729))
        outside = frame.project(41.708, 15.729)
        self.assertFalse(can_stand(scene, *outside, .1))
        self.assertTrue(scene.playable_polygons)
        ground = create_ground_node(scene)
        self.assertGreater(ground.getNumGeoms(), 0)

    def test_partial_mask_edges_do_not_create_a_wall_between_loaded_neighbors(self):
        a = Surface("a", "coverage", ((0, 0), (10, 0), (10, 20), (0, 20)))
        b = Surface("b", "coverage", ((10, 0), (20, 0), (20, 10), (10, 10)))
        scene = WorldScene((16, 0, 0), (0, 0), (0, 0, 20, 20), (), "OSM",
                           loaded_bounds=((0, 0, 10, 20), (10, 0, 20, 10)),
                           playable_polygons=(a, b))
        world = CollisionWorld(scene)
        self.assertTrue(world.path_is_free((5, 5), (15, 5), .5))
        self.assertFalse(world.path_is_free((5, 15), (15, 15), .5))
        self.assertFalse(can_stand(scene, 15, 15, .5))


if __name__ == "__main__":
    unittest.main()
