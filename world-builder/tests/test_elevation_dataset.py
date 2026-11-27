"""Coperture e descrittori DEM riprendibili, indipendenti dal download e dal motore."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from world_builder.terrain.dataset import coverage_tiles,write_manifest,dataset_info
from world_builder.terrain.hgt import HgtSource
from world_builder.terrain.local import open_elevation


class ElevationDatasetTests(unittest.TestCase):
    def test_geojson_selects_only_intersecting_degrees_and_required_margin(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"area.geojson"
            path.write_text(json.dumps({"type":"Polygon","coordinates":[[[15.2,41.2],[15.8,41.2],[15.8,41.8],[15.2,41.8],[15.2,41.2]]]}))
            self.assertEqual(coverage_tiles(path),["N41E015"])
            self.assertGreater(len(coverage_tiles(path,.3)),1)

    def test_manifest_supports_partial_downloads_and_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"dem"
            folder.mkdir()
            manifest=root/"datasets"/"area.elevation.json"
            write_manifest(manifest,folder,["N41E015","N41E016"])
            (folder/"N41E015.hgt.gz").write_bytes(b"download pending validation at read time")
            with patch("requests.get",side_effect=AssertionError("rete vietata")):
                source=open_elevation(dataset=manifest)
                self.assertEqual(source.folder,folder)
                self.assertEqual(source.path_for("N41E015"),folder/"N41E015.hgt.gz")
                self.assertEqual(dataset_info(manifest)["available"],1)
                with self.assertRaisesRegex(ValueError,"assente"):source.path_for("N41E016")
                with self.assertRaisesRegex(ValueError,"fuori dal dataset"):source.path_for("N42E015")
            (folder/"N41E016.hgt.gz").write_bytes(b"available later")
            self.assertEqual(dataset_info(manifest)["available"],2)

    def test_explicit_folder_overrides_default_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(open_elevation(folder=tmp).allowed_tiles)
            with self.assertRaises(ValueError):open_elevation(folder=tmp,dataset="unused")
