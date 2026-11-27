"""Pipeline reale PBF -> archivio compresso -> chunk, interamente senza rete."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from unittest.mock import Mock
from hashlib import md5


import osmium
from world_builder.cli.prepare import main
from world_builder.osm.download import download
from world_builder.osm.importer import build_dataset
from world_builder.sources.local_pbf import register_pbf
from world_builder.osm.importer import build_domain
from data_store.codec import decode_paths, encode_paths
from world_builder.geo import tile_at
from world_builder.sources.processed import Dataset
from data_store.chunk_cache import GeneratedCache

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.pbf = cls.folder / "sample.osm.pbf"
        with osmium.SimpleWriter(str(cls.pbf)) as writer:
            for obj in osmium.FileProcessor(str(FIXTURES / "town.osm")):
                if obj.is_node():
                    writer.add_node(obj)
                elif obj.is_way():
                    writer.add_way(obj)
                elif obj.is_relation():
                    writer.add_relation(obj)
        cls.output = cls.folder / "sample.world.sqlite"
        build_dataset(cls.pbf, FIXTURES / "coverage.geojson", cls.output, name="Fixture")
        cls.dataset = Dataset(cls.output)

    @classmethod
    def tearDownClass(cls):
        cls.dataset.domain.cache_clear()
        cls.temp.cleanup()

    def test_real_pbf_preserves_building_heights_and_courtyard(self):
        chunk = self.dataset.get_chunk(tile_at(41.70643, 15.72770))
        buildings = {b["id"]: b for b in chunk["buildings"]}
        self.assertEqual(len(buildings), 2)
        self.assertEqual(buildings["w10"]["height"], 9.6)
        self.assertEqual(len(buildings["r20"]["holes"]), 1)
        self.assertEqual(len(chunk["roads"]), 1)
        self.assertEqual(len(chunk["water"]), 1)
        self.assertEqual(self.dataset.metadata["counts"]["green"], 1)
        self.assertFalse(list(self.folder.glob("osm-index-*")))

    def test_coverage_is_polygon_not_just_bounding_box(self):
        self.assertTrue(self.dataset.contains(41.70643, 15.72770))
        self.assertFalse(self.dataset.contains(41.708, 15.729))
        self.assertFalse(self.dataset.contains(41.8992, 12.4731))

    def test_uncovered_chunk_is_not_generated(self):
        with self.assertRaisesRegex(ValueError, "fuori"):
            self.dataset.get_chunk(tile_at(41.8992, 12.4731))

    def test_country_full_quadtree_cells_cover_empty_terrain(self):
        from shapely.geometry import box
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE domain(z,x,y,shape,PRIMARY KEY(z,x,y))")
            stats = build_domain(connection, box(15.70, 41.68, 15.76, 41.74), 16)
            self.assertGreater(stats["full"], 0)
            self.assertGreater(stats["partial"], 0)
        expanded = self.folder / "expanded.world.sqlite"
        shutil.copyfile(self.output, expanded)
        with closing(sqlite3.connect(expanded)) as connection:
            connection.execute("DELETE FROM domain")
            build_domain(connection, box(15.70, 41.68, 15.76, 41.74), 16)
        dataset = Dataset(expanded)
        self.assertTrue(dataset.contains(41.70643, 15.72770))
        self.assertEqual(len(dataset.domain(tile_at(41.70643, 15.72770))[0][0]), 4)

    def test_prepare_ready_dataset_does_not_touch_network_or_reimport(self):
        path = self.folder / "ready.world.json"
        register_pbf(self.pbf, FIXTURES / "coverage.geojson", path, name="Fixture")
        original = path.read_bytes()
        with patch("requests.get", side_effect=AssertionError("Rete vietata")), \
             patch("world_builder.cli.prepare.register_pbf", side_effect=AssertionError("Registrazione ripetuta")):
            self.assertEqual(main(["prepare", "italy", "--output", str(path)]), 0)
        self.assertEqual(path.read_bytes(), original)

    def test_generated_cache_eviction_preserves_dataset(self):
        original = self.output.read_bytes()
        cache = GeneratedCache(self.folder / "cache", self.dataset.id, max_bytes=1)
        tile = tile_at(41.70643, 15.72770)
        stats = cache.put(tile, self.dataset.get_chunk(tile))
        self.assertLessEqual(stats["bytes"], 1)
        self.assertIsNone(cache.get(tile))
        self.assertEqual(self.output.read_bytes(), original)
        self.assertEqual(len(self.dataset.get_chunk(tile)["buildings"]), 2)

    def test_canonical_geometry_is_not_duplicated_per_chunk(self):
        with closing(self.dataset.connect()) as connection:
            counts = connection.execute("SELECT layer,osm_id,count(*) FROM features GROUP BY layer,osm_id HAVING count(*)>1").fetchall()
            self.assertEqual(counts, [])
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("DELETE FROM features")

    def test_binary_geometry_round_trip_and_size(self):
        paths = [[(15.727 + i / 100000, 41.706 + i / 100000) for i in range(50)],
                 [(15.728, 41.707), (15.7281, 41.7071), (15.7279, 41.7072)]]
        encoded = encode_paths(paths)
        decoded = decode_paths(encoded)
        for original_ring, result_ring in zip(paths, decoded):
            for original, result in zip(original_ring, result_ring):
                self.assertAlmostEqual(original[0], result[0], places=7)
                self.assertAlmostEqual(original[1], result[1], places=7)
        self.assertLess(len(encoded), len(json.dumps(paths).encode()) / 4)


class DownloadTests(unittest.TestCase):
    def response(self, status, headers, blocks):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.status_code, response.headers = status, headers
        response.iter_content.return_value = blocks
        return response

    def test_completed_download_is_reused_without_http(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.pbf"
            path.write_bytes(b"complete")
            with patch("requests.get", side_effect=AssertionError("Rete vietata")):
                self.assertEqual(download("https://example.test", path), path)
            self.assertEqual(path.read_bytes(), b"complete")

    def test_download_resumes_only_with_matching_range_and_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.pbf"
            partial = Path(str(path) + ".part")
            partial.write_bytes(b"abc")
            Path(str(partial) + ".json").write_text(json.dumps({"url": "https://example.test", "validator": '"version1"'}))
            response = self.response(206, {"Content-Range": "bytes 3-5/6", "Content-Length": "3", "ETag": '"version1"'}, [b"def"])
            with patch("requests.get", return_value=response) as get:
                download("https://example.test", path, checksum=md5(b"abcdef").hexdigest())
                self.assertEqual(get.call_args.kwargs["headers"]["Range"], "bytes=3-")
            self.assertEqual(path.read_bytes(), b"abcdef")
            self.assertFalse(partial.exists())

    def test_bad_checksum_does_not_replace_previous_download(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.pbf"
            path.write_bytes(b"old-complete")
            response = self.response(200, {"Content-Length": "3", "ETag": '"version2"'}, [b"bad"])
            with patch("requests.get", return_value=response):
                with self.assertRaisesRegex(RuntimeError, "Checksum"):
                    download("https://example.test", path, refresh=True, checksum=md5(b"expected").hexdigest())
            self.assertEqual(path.read_bytes(), b"old-complete")


if __name__ == "__main__":
    unittest.main()
