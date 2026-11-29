"""Punti e linee dal PBF locale, indice preesistente e formato compresso del settore."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch
import osmium
from world_builder.osm.index import build_index,extract_indexed,index_path
from world_builder.osm.importer import build_dataset
from world_builder.sources.processed import Dataset
from world_builder.scene import compose_snapshot
from world_builder.geo import GeoFrame,tile_at

XML='<osm version="0.6">\n<node id="1" lat="41.7060" lon="15.7270"/>\n<node id="2" lat="41.7060" lon="15.7275"/>\n<node id="3" lat="41.7059" lon="15.7272"/>\n<node id="4" lat="41.7060" lon="15.7272"><tag k="barrier" v="entrance"/><tag k="width" v="3"/></node>\n<node id="5" lat="41.7061" lon="15.7272"/>\n<node id="6" lat="41.70605" lon="15.7271"><tag k="amenity" v="bench"/><tag k="direction" v="E"/></node>\n<node id="7" lat="41.70605" lon="15.72725"><tag k="highway" v="street_lamp"/><tag k="height" v="6"/></node>\n<way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/></way>\n<way id="11"><nd ref="3"/><nd ref="4"/><nd ref="5"/><tag k="barrier" v="retaining_wall"/><tag k="height" v="3"/></way>\n</osm>'


class StreetInfrastructureTests(unittest.TestCase):
    def test_old_index_extracts_furniture_and_walls_without_rebuilding_the_country(self):
        with TemporaryDirectory() as folder:
            root=Path(folder);xml=root/'town.osm';xml.write_text(XML)
            source=root/'town.osm.pbf'
            with osmium.SimpleWriter(str(source)) as writer:
                for obj in osmium.FileProcessor(xml):writer.add(obj)
            with patch('world_builder.osm.index.KEYS',{b'building',b'highway',b'amenity'}):build_index(source)
            before=index_path(source).stat().st_mtime_ns
            extract=root/'extract.osm.pbf'
            extract_indexed(source,extract,(41.705,15.726,41.707,15.728))
            self.assertEqual(index_path(source).stat().st_mtime_ns,before)
            coverage=root/'coverage.geojson'
            coverage.write_text(json.dumps({'type':'Polygon','coordinates':[[[15.726,41.705],[15.728,41.705],
                [15.728,41.707],[15.726,41.707],[15.726,41.705]]]}))
            output=root/'sector.sqlite';build_dataset(extract,coverage,output,name='test')
            tile=tile_at(41.70605,15.7271);dataset=Dataset(output)
            self.assertGreaterEqual(dataset.feature_schema,6)
            chunk=dataset.get_chunk(tile)
            self.assertEqual(len(chunk['street_objects']),2)
            self.assertEqual(len(chunk['barriers']),1)
            self.assertEqual(len(chunk['openings']),1)
            world=compose_snapshot((chunk,chunk),GeoFrame.for_tile(tile))
            self.assertEqual(len(world.street_objects),2)
            self.assertEqual(len(world.barriers),1)
            self.assertEqual(len(world.openings),1)
            self.assertEqual(world.barriers[0].kind,'retaining_wall')
            self.assertEqual(world.barriers[0].height,3)
            self.assertTrue(world.openings[0].passable)
