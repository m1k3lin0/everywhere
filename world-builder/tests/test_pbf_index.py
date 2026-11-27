"""Accesso casuale reale: blocchi lontani saltati e riferimenti completi."""

import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

import osmium

from world_builder.osm.blocks import MESSAGES, read_frame
from world_builder.osm.index import PbfIndex, build_index, extract_indexed, index_path, cells


class PbfIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "blocks.osm.pbf"
        self.far = (1 << 40) + 3
        self.unrelated = 1 << 45
        N, W, R = osmium.osm.mutable.Node, osmium.osm.mutable.Way, osmium.osm.mutable.Relation
        pieces = [
            [N(id=1, location=(15.727, 41.706)), N(id=2, location=(15.728, 41.706))],
            [N(id=101, location=(12.0, 42.0))],  # Stesso bucket degli ID 1 e 2.
            [N(id=self.far, location=(15.9, 41.8)), N(id=self.far + 1, location=(15.91, 41.8))],
            [N(id=self.unrelated, location=(-70, 40))],
            [W(id=10, nodes=[1, 2, self.far, 1], tags={"building": "yes"})],
            [W(id=20, nodes=[self.far, self.far + 1], tags={})],
            [W(id=40, nodes=[101], tags={"highway": "path"})],
            [W(id=self.unrelated, nodes=[self.unrelated], tags={"highway": "path"})],
            [R(id=30, tags={"building": "yes", "type": "multipolygon"},
               members=[("w", 10, "outer"), ("r", 31, "inner")]),
             R(id=31, tags={"type": "collection"}, members=[("w", 20, ""), ("r", 32, "")]),
             R(id=32, tags={"type": "collection"}, members=[("r", 31, "")])],
            [R(id=self.unrelated, tags={"building": "yes"}, members=[("w", self.unrelated, "outer")])],
        ]
        # Forza fileblock distinti e lontani, senza dipendere dalla dimensione del
        # buffer interno di libosmium. Ogni blocco resta un vero blocco osmium.
        header, blocks = None, []
        for i, objects in enumerate(pieces):
            part = self.root / f"part-{i}.osm.pbf"
            with osmium.SimpleWriter(part) as writer:
                for obj in objects:
                    writer.add(obj)
            with part.open("rb") as stream:
                first = read_frame(stream)
                header = header or first[1]
                while (frame := read_frame(stream)) is not None:
                    if frame[0] == "OSMData":
                        blocks.append(frame[1])
        self.source.write_bytes(header + b"".join(blocks))
        self.bbox = (41.705, 15.726, 41.707, 15.729)

    def tearDown(self):
        self.temp.cleanup()

    def test_query_reads_only_candidate_blocks_and_completes_nested_references(self):
        build_index(self.source)
        result = self.root / "extract.osm.pbf"
        # Dopo l'indicizzazione e vietata qualunque scansione read_frame.
        with patch("world_builder.osm.index.read_frame", side_effect=AssertionError("Scansione nazionale")):
            stats = extract_indexed(self.source, result, self.bbox)
        self.assertLess(stats["blocks"], stats["total_blocks"])
        found = [set(), set(), set()]
        for obj in osmium.FileProcessor(result):
            found[0 if obj.is_node() else 1 if obj.is_way() else 2].add(obj.id)
        self.assertEqual(found[0], {1, 2, self.far, self.far + 1})
        self.assertEqual(found[1], {10, 20})  # way 40 e un falso positivo del bucket.
        self.assertEqual(found[2], {30, 31, 32})
        self.assertNotIn(self.unrelated, set.union(*found))

    def test_moving_project_preserves_index_without_rebuilding(self):
        metadata = build_index(self.source)
        original_index = index_path(self.source)
        stamp = original_index.stat().st_mtime_ns
        moved = self.root / "renamed-project"
        moved.mkdir()
        source = self.source.rename(moved / self.source.name)
        original_index.rename(index_path(source))
        with patch("world_builder.osm.index.read_frame", side_effect=AssertionError("Reindicizzazione")):
            self.assertEqual(build_index(source), metadata)
        self.assertEqual(index_path(source).stat().st_mtime_ns, stamp)

    def test_ready_index_reused_without_reading_pbf(self):
        metadata = build_index(self.source)
        with patch("world_builder.osm.index.read_frame", side_effect=AssertionError("Rilettura")):
            self.assertEqual(build_index(self.source), metadata)

    def test_changed_source_rejected_and_failed_rebuild_preserves_previous_index(self):
        build_index(self.source)
        old = index_path(self.source).read_bytes()
        with self.source.open("ab") as stream:
            stream.write(b"bad")
        with self.assertRaisesRegex(ValueError, "obsoleto"):
            PbfIndex(self.source)
        with self.assertRaisesRegex(ValueError, "troncato"):
            build_index(self.source, force=True)
        self.assertEqual(index_path(self.source).read_bytes(), old)
        self.assertFalse(index_path(self.source).with_suffix(".building").exists())

    def test_empty_region_does_not_read_any_data_block(self):
        build_index(self.source)
        stats = extract_indexed(self.source, self.root / "empty.osm.pbf", (0, 0, .001, .001))
        self.assertEqual(stats["blocks"], 0)
        self.assertEqual(stats["bytes_read"], 0)

    def test_parser_handles_non_dense_nodes_and_coordinate_offsets(self):
        # I PBF possono contenere anche Node singoli e offset/granularita diversi.
        header, blocks = None, []
        with self.source.open("rb") as stream:
            header = read_frame(stream)[1]
        block = MESSAGES["PrimitiveBlock"]()
        block.granularity, block.lat_offset, block.lon_offset = 10, 40_000_000_000, 10_000_000_000
        block.stringtable.s.append(b"")
        node = block.primitivegroup.add().nodes.add()
        node.id, node.lat, node.lon = 1 << 40, 170_600_000, 572_700_000
        payload = block.SerializeToString()
        blob = MESSAGES["Blob"](raw_size=len(payload), zlib_data=zlib.compress(payload)).SerializeToString()
        blob_header = MESSAGES["BlobHeader"](type="OSMData", datasize=len(blob)).SerializeToString()
        other = self.root / "offsets.osm.pbf"
        other.write_bytes(header + struct.pack(">I", len(blob_header)) + blob_header + blob)
        build_index(other)
        with PbfIndex(other) as index:
            self.assertTrue(index.spatial_blocks(self.bbox))
            self.assertTrue(index.object_blocks(0, {1 << 40}))

    def test_missing_reference_fails_instead_of_publishing_incomplete_geometry(self):
        build_index(self.source)
        # Simula un blocco perso dall'indice: l'estrazione controlla gli ID esatti.
        original = PbfIndex.object_blocks
        def missing(index, kind, ids):
            return set() if kind == 0 else original(index, kind, ids)
        with patch.object(PbfIndex, "object_blocks", missing):
            with self.assertRaisesRegex(ValueError, "incompleto"):
                extract_indexed(self.source, self.root / "missing.osm.pbf", self.bbox)


if __name__ == "__main__":
    unittest.main()
