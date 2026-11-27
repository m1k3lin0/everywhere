"""Parsing e deduplicazione delle ferrovie nel contratto neutrale."""
import unittest
from world_builder.geo import tile_at,tile_bounds
from world_builder.osm.parser import parse_chunk
from world_builder.models import scene_from_document,railway_gauge

class RailwayModelTests(unittest.TestCase):
    def test_tunnel_gauge_and_layer_survive_parser_and_scene(self):
        tile=tile_at(46.49,11.35)
        raw={"elements":[{"type":"way","id":77,"tags":{"railway":"rail","tunnel":"yes","layer":"-1","gauge":"1000"},
                          "geometry":[{"lat":46.49,"lon":11.35},{"lat":46.491,"lon":11.351}]}]}
        layers=parse_chunk(raw,tile_bounds(tile))
        doc={"reference_tile":tile,"origin":{"lat":46.49,"lon":11.35},"axes":{"x":"east","y":"north"},
             "attribution":"test","chunks":[{"bounds_m":[0,0,500,500],"layers":layers}]*2}
        scene=scene_from_document(doc)
        self.assertEqual(len(scene.railways),1)
        track=scene.railways[0]
        self.assertTrue(track.tunnel)
        self.assertEqual(track.layer,-1)
        self.assertEqual(track.gauge,1)
        self.assertEqual(track.as_road().highway,"railway")

    def test_missing_or_invalid_gauge_has_a_bounded_fallback(self):
        self.assertEqual(railway_gauge({}),1.435)
        self.assertEqual(railway_gauge({"railway":"narrow_gauge"}),1)
        self.assertEqual(railway_gauge({"gauge":"nan"}),1.435)
        self.assertEqual(railway_gauge({"gauge":"1435;1000"}),1.435)
