"""Interoperabilita del formato scena e indipendenza dal motore grafico."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from world_builder.geo import GeoFrame, tile_at
from world_builder.models import load_scene
from world_builder.scene import compose_document


class SceneTests(unittest.TestCase):
    def test_exported_json_deduplicates_owners_and_preserves_courtyard(self):
        tile = tile_at(41.70643, 15.72770)
        frame = GeoFrame.for_tile(tile)
        def chunk(x, owner):
            native = GeoFrame.for_tile((16, x, tile[2]))
            return {"z": 16, "x": x, "y": tile[2],
                    "origin": {"lat": native.lat, "lon": native.lon},
                    "projection": {"kx": native.kx, "ky": native.ky},
                    "buildings": [{"id": "same", "outer": [[0, 0], [10, 0], [10, 10]],
                                   "holes": [[[1, 1], [2, 1], [2, 2]]], "height": 9, "owned": owner}]}
        document = compose_document((chunk(tile[1], True), chunk(tile[1] + 1, False)), frame)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scene.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            scene = load_scene(path)
        self.assertEqual(len(scene.buildings), 1)
        self.assertEqual(len(scene.buildings[0].holes), 1)
        self.assertEqual(len(scene.tiles), 2)

    def test_snapshot_decorates_once_and_does_not_alias_source_metadata(self):
        from copy import deepcopy
        from unittest.mock import patch
        from world_builder.scene import compose_snapshot
        from world_builder.landmarks.resolver import decorate_document
        tile=tile_at(41.7,15.7);frame=GeoFrame.for_tile(tile)
        source={'z':tile[0],'x':tile[1],'y':tile[2],'origin':{'lat':frame.lat,'lon':frame.lon},
                'projection':{'kx':frame.kx,'ky':frame.ky},
                'buildings':[{'id':'church','outer':[[10,10],[20,10],[20,20],[10,20]],'holes':[],
                              'height':10,'osm_tags':{'building':'church'},'render':{'archetype':'religious'}}]}
        original=deepcopy(source)
        with patch('world_builder.scene.decorate_document',wraps=decorate_document) as decorate:
            scene=compose_snapshot((source,),frame)
            self.assertEqual(decorate.call_count,1)
        self.assertEqual(source,original)
        self.assertEqual(scene.buildings[0].landmark.model,'church')
        document=compose_document((source,),frame)
        document['chunks'][0]['layers']['buildings'][0]['render']['archetype']='changed'
        document['chunks'][0]['layers']['buildings'][0]['outer'][0]=(999,999)
        self.assertEqual(source,original)

    def test_world_and_simulation_can_be_imported_without_loading_panda3d(self):
        root = Path(__file__).resolve().parents[2]
        script = "from bootstrap import configure_imports; configure_imports(); import world_builder.streaming; import game_engine.core.session; import game_engine.core.landmarks.registry; import game_engine.cli; import sys; assert not any(m.startswith(('panda3d', 'direct.')) for m in sys.modules)"
        result = subprocess.run([sys.executable, "-c", script], cwd=root, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
