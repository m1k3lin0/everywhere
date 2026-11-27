"""Preparazione immediata e conversione locale soltanto alla prima visita."""

import json
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from unittest.mock import Mock

import osmium

from world_builder.cli.prepare import main
from world_builder.sources.local_pbf import LazyDataset, register_pbf
from world_builder.geo import tile_at
from world_builder.osm.index import index_path

FIXTURES = Path(__file__).parent / "fixtures"


class LazyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "town.osm.pbf"
        with osmium.SimpleWriter(self.source) as writer:
            for obj in osmium.FileProcessor(FIXTURES / "town.osm"):
                writer.add(obj)
        self.manifest = self.root / "town.world.json"
        register_pbf(self.source, FIXTURES / "coverage.geojson", self.manifest, name="Test")

    def tearDown(self):
        self.temp.cleanup()

    def dataset(self, **kwargs):
        return LazyDataset(self.manifest, cache_root=self.root / "sectors", **kwargs)

    def test_relative_manifest_survives_project_rename_with_same_dataset_id(self):
        document = json.loads(self.manifest.read_text(encoding="utf-8"))
        self.assertFalse(Path(document["source"]).is_absolute())
        moved = self.root / "renamed-project"
        moved.mkdir()
        source = self.source.rename(moved / self.source.name)
        manifest = self.manifest.rename(moved / self.manifest.name)
        dataset = LazyDataset(manifest, cache_root=self.root / "sectors")
        self.assertEqual(dataset.source, source)
        self.assertEqual(dataset.id, document["id"])
        dataset.close()

    def test_prepare_registers_without_network_or_import(self):
        with patch("requests.get", side_effect=AssertionError("Rete")), \
             patch("world_builder.osm.importer.build_dataset", side_effect=AssertionError("Importazione nazionale")):
            self.assertEqual(main(["prepare", "--input", str(self.source), "--coverage",
                                   str(FIXTURES / "coverage.geojson"), "--output",
                                   str(self.manifest), "--force"]), 0)
        self.assertLess(self.manifest.stat().st_size, 10000)
        self.assertFalse(list(self.root.rglob("*.sqlite")))

    def test_first_chunk_builds_local_sector_then_reuses_it(self):
        dataset = self.dataset()
        tile = tile_at(41.70643, 15.72770)
        first = dataset.get_chunk(tile)
        buildings = {b["id"]: b for b in first["buildings"]}
        self.assertEqual(len(buildings), 2)
        self.assertEqual(buildings["w10"]["height"], 9.6)
        self.assertEqual(len(buildings["r20"]["holes"]), 1)
        self.assertEqual(len(first["landmarks"]), 1)
        self.assertEqual(len(first["roads"]), 1)
        with patch("world_builder.sources.local_pbf.subprocess.Popen", side_effect=AssertionError("Settore rigenerato")):
            second = dataset.get_chunk(tile)
            neighbor = dataset.get_chunk((16, tile[1] - 1, tile[2]))
        self.assertEqual(first, second)
        self.assertEqual(neighbor["x"], tile[1] - 1)
        self.assertFalse(list(dataset.root.glob("sector-job-*")))
        self.assertTrue(self.source.exists())

    def test_outside_coordinates_do_not_start_worker(self):
        dataset = self.dataset()
        self.assertFalse(dataset.contains(41.708, 15.729))
        with patch("world_builder.sources.local_pbf.subprocess.Popen", side_effect=AssertionError("Worker")):
            with self.assertRaisesRegex(ValueError, "fuori"):
                dataset.get_chunk(tile_at(41.8992, 12.4731))

    def test_changed_pbf_rejected_instead_of_using_stale_cache(self):
        with self.source.open("ab") as output:
            output.write(b"changed")
        with self.assertRaisesRegex(ValueError, "cambiato"):
            self.dataset()

    def test_quota_removes_derived_sector_preserves_source(self):
        dataset = self.dataset(max_bytes=1)
        chunk = dataset.get_chunk(tile_at(41.70643, 15.72770))
        self.assertEqual(len(chunk["buildings"]), 2)
        self.assertFalse(list(dataset.root.glob("*.sqlite")))
        self.assertTrue(self.source.exists())
        self.assertTrue(index_path(self.source).is_file())

    def test_failed_worker_leaves_no_partial_sector(self):
        dataset = self.dataset()
        child = Mock()
        child.stdout = io.StringIO("errore simulato\n")
        child.wait.return_value = child.poll.return_value = 1
        with patch("world_builder.sources.local_pbf.subprocess.Popen", return_value=child):
            with self.assertRaisesRegex(RuntimeError, "fallita"):
                dataset.get_chunk(tile_at(41.70643, 15.72770))
        self.assertFalse(list(dataset.root.iterdir()))
        self.assertTrue(self.source.exists())

    def test_close_terminates_only_its_worker_and_prevents_new_jobs(self):
        dataset = self.dataset()
        child = Mock()
        child.poll.return_value = None
        dataset.child = child
        dataset.close()
        child.terminate.assert_called_once()
        with patch("world_builder.sources.local_pbf.subprocess.Popen", side_effect=AssertionError("Worker")):
            with self.assertRaisesRegex(RuntimeError, "annullata"):
                dataset.get_chunk(tile_at(41.70643, 15.72770))


if __name__ == "__main__":
    unittest.main()
