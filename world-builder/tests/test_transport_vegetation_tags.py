"""Tag gia nel PBF conservati fino alla scena neutrale, anche senza un renderer."""
import unittest
from world_builder.geo import tile_at,tile_bounds
from world_builder.osm.parser import parse_chunk
from world_builder.models import scene_from_document

class TransportVegetationTagsTests(unittest.TestCase):
    def test_surface_layer_tunnel_kind_and_vegetation_reach_scene(self):
        tile=tile_at(46.575,11.672)
        geometry=[{"lat":46.575,"lon":11.672},{"lat":46.575,"lon":11.673}]
        square=geometry+[{"lat":46.576,"lon":11.673},{"lat":46.576,"lon":11.672},geometry[0]]
        raw={"elements":[{"type":"way","id":1,"tags":{"highway":"footway","tunnel":"building_passage","surface":"paving_stones","layer":"0"},"geometry":geometry},
                         {"type":"way","id":2,"tags":{"natural":"wood","leaf_type":"needleleaved"},"geometry":square}]}
        layers=parse_chunk(raw,tile_bounds(tile))
        self.assertEqual(layers["roads"][0]["surface"],"paving_stones")
        self.assertEqual(layers["green"][0]["vegetation_tags"]["leaf_type"],"needleleaved")
        document={"reference_tile":tile,"origin":{"lat":46.57,"lon":11.67},"axes":{"x":"east","y":"north"},
                  "attribution":"test","chunks":[{"bounds_m":[0,0,500,500],"tile":tile,"layers":layers}]}
        scene=scene_from_document(document)
        self.assertTrue(scene.roads[0].tunnel)
        self.assertEqual(scene.roads[0].tunnel_kind,"building_passage")
        self.assertEqual(scene.roads[0].layer,0)
        self.assertEqual(scene.surfaces[0].kind,"wood")
        self.assertEqual(dict(scene.surfaces[0].tags)["leaf_type"],"needleleaved")
