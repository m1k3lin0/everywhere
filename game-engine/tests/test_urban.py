"""Regressioni per asset sostituibili, adattatore e geometrie texturizzate."""

import json
import sys
import tempfile
import unittest
from pathlib import Path


from panda3d.core import GeomVertexReader, InternalName, NodePath, PNMImage, StringStream

from world_builder.models import Building, Road, load_scene
from game_engine.rendering.panda3d.geometry import create_walls
from game_engine.rendering.panda3d.textures import TextureLibrary, texture_mesh
from game_engine.rendering.panda3d.details import road_markings, rooftop_positions


class UrbanTests(unittest.TestCase):
    def test_replacement_png_is_loaded_without_overwriting_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "asphalt.png"
            replacement = PNMImage(8, 8, 3)
            replacement.fill(0, 1, 0)
            stream = StringStream()
            self.assertTrue(replacement.write(stream, path.name))
            original = stream.getData()
            path.write_bytes(original)
            texture = TextureLibrary(folder).get("asphalt")
            result = PNMImage()
            self.assertTrue(texture.store(result))
            self.assertGreater(result.getXel(0, 0).y, 0.99)
            self.assertLess(result.getXel(0, 0).x, 0.01)
            self.assertEqual(path.read_bytes(), original)

    def test_uv_conversion_preserves_wall_positions_colors_and_triangles(self):
        building = Building("test", ((0, 0), (10, 0), (10, 10), (0, 10)), (), 8)
        visual = NodePath(create_walls(building))

        def read(column):
            data = visual.node().getGeom(0).getVertexData()
            reader = GeomVertexReader(data, column)
            method = reader.getData3 if column == "vertex" else reader.getData4
            return [tuple(method()) for _ in range(data.getNumRows())]

        positions, colors = read("vertex"), read("color")
        triangles = visual.node().getGeom(0).getPrimitive(0).getNumPrimitives()
        with tempfile.TemporaryDirectory() as folder:
            texture_mesh(visual, TextureLibrary(folder).get("facade"), facade=True)
        self.assertEqual(read("vertex"), positions)
        self.assertEqual(read("color"), colors)
        data = visual.node().getGeom(0).getVertexData()
        self.assertTrue(data.getFormat().hasColumn(InternalName.getTexcoord()))
        self.assertEqual(visual.node().getGeom(0).getPrimitive(0).getNumPrimitives(), triangles)

    def test_surface_adapter_deduplicates_and_preserves_courtyards(self):
        polygon = [[0, 0], [10, 0], [10, 10], [0, 10]]
        hole = [[2, 2], [4, 2], [4, 4], [2, 4]]
        road = {"id": "r", "points": [[0, 0], [5, 0]], "width": 6,
                "class": "pedestrian", "highway": "pedestrian"}
        chunk = {"bounds_m": [0, 0, 10, 10], "layers": {
            "buildings": [], "roads": [road],
            "squares": [{"id": "s", "outer": polygon, "holes": [hole]}],
        }}
        document = {
            "chunks": [chunk, chunk], "reference_tile": [16, 0, 0],
            "origin": {"lat": 0, "lon": 0}, "attribution": "OSM",
            "axes": {"x": "east", "y": "north"},
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scene.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            scene = load_scene(path)
        self.assertEqual(len(scene.surfaces), 1)
        self.assertEqual(len(scene.surfaces[0].holes), 1)
        self.assertEqual(len(scene.roads), 1)
        self.assertEqual(scene.roads[0].road_class, "pedestrian")
        self.assertEqual(road_markings(scene.roads[0]), [])

    def test_rooftop_equipment_avoids_courtyards_and_narrow_roofs(self):
        building = Building(
            "courtyard", ((0, 0), (20, 0), (20, 20), (0, 20)),
            (((2, 2), (18, 2), (18, 18), (2, 18)),), 8,
        )
        self.assertEqual(rooftop_positions(building), [])
        narrow = Building("narrow", ((0, 0), (1, 0), (1, 10), (0, 10)), (), 8)
        self.assertEqual(rooftop_positions(narrow), [])
        self.assertGreater(len(road_markings(Road("r", ((0, 0), (20, 0)), 6,highway="secondary"))), 0)


if __name__ == "__main__":
    unittest.main()
