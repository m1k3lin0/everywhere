"""Mare locale da coste dirette: niente falsi oceani per frammenti aperti o isole."""
import unittest
from shapely.geometry import Point,box
from shapely.ops import unary_union
from world_builder.osm.coast import sea_polygons


class CoastTests(unittest.TestCase):
    def test_water_is_right_of_directed_coastline_and_adjacent_sector_matches(self):
        path=[(5,-2),(5,12)]
        sea=unary_union(sea_polygons([path],(0,0,10,10)))
        self.assertAlmostEqual(sea.area,50)
        self.assertTrue(sea.covers(Point(8,5)));self.assertFalse(sea.covers(Point(2,5)))
        reversed=unary_union(sea_polygons([path[::-1]],(0,0,10,10)))
        self.assertAlmostEqual(reversed.area,50)
        right=unary_union(sea_polygons([path],(10,0,20,10)))
        self.assertAlmostEqual(right.area,100)
        left=sea_polygons([path],(-10,0,0,10))
        self.assertEqual(left,[])

    def test_island_remains_land_and_dangling_fragment_does_not_flood_the_area(self):
        island=[(3,3),(7,3),(7,7),(3,7),(3,3)]
        sea=unary_union(sea_polygons([island],(0,0,10,10)))
        self.assertAlmostEqual(sea.area,84)
        self.assertFalse(sea.covers(Point(5,5)))
        self.assertEqual(sea_polygons([[(5,3),(5,7)]],(0,0,10,10)),[])
        self.assertEqual(sea_polygons([],(0,0,10,10)),[])

    def test_small_rounding_gap_is_joined_but_large_gap_with_island_does_not_flood_land(self):
        coast=[[(5,-2),(5,5)],[(5.0000004,5.0000002),(5,12)]]
        sea=unary_union(sea_polygons(coast,(0,0,10,10)))
        self.assertAlmostEqual(sea.area,50,places=4)
        island=[(7,7),(8,7),(8,8),(7,8),(7,7)]
        broken=[[(5,-2),(5,4)],[(5,6),(5,12)],island]
        self.assertEqual(sea_polygons(broken,(0,0,10,10)),[])

    def test_imported_coast_preserves_shared_nodes_and_water_stays_outside_buildings(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from contextlib import closing
        import json
        from data_store.codec import decode_paths
        from world_builder.osm.importer import build_dataset
        from world_builder.sources.processed import Dataset,LAYERS
        from world_builder.geo import tile_at,GeoFrame
        from world_builder.scene import compose_snapshot
        xml='''<osm version="0.6">
        <node id="1" lat="41.7049" lon="15.7272"/>
        <node id="2" lat="41.7061" lon="15.7272"/>
        <node id="3" lat="41.7071" lon="15.7272"/>
        <node id="10" lat="41.7058" lon="15.7264"/>
        <node id="11" lat="41.7058" lon="15.7266"/>
        <node id="12" lat="41.7060" lon="15.7266"/>
        <node id="13" lat="41.7060" lon="15.7264"/>
        <way id="100"><nd ref="1"/><nd ref="2"/><tag k="natural" v="coastline"/></way>
        <way id="101"><nd ref="2"/><nd ref="3"/><tag k="natural" v="coastline"/></way>
        <way id="110"><nd ref="10"/><nd ref="11"/><nd ref="12"/><nd ref="13"/><nd ref="10"/><tag k="building" v="house"/></way>
        </osm>'''
        with TemporaryDirectory() as folder:
            root=Path(folder);source=root/'coast.osm';source.write_text(xml)
            coverage=root/'coverage.geojson'
            coverage.write_text(json.dumps({'type':'Polygon','coordinates':[[[15.726,41.705],[15.728,41.705],
                [15.728,41.707],[15.726,41.707],[15.726,41.705]]]}))
            output=root/'coast.sqlite';build_dataset(source,coverage,output,name='coast')
            dataset=Dataset(output)
            self.assertEqual(dataset.metadata['sea_regions'],1)
            with closing(dataset.connect()) as con:
                paths=[decode_paths(row[0])[0] for row in con.execute('SELECT geometry FROM features WHERE layer=? ORDER BY osm_id',(LAYERS.index('coastlines'),))]
            self.assertEqual(paths[0][-1],paths[1][0])
            self.assertEqual(tuple(paths[0][-1]),(15.7272,41.7061))
            tile=tile_at(41.7059,15.7265);frame=GeoFrame.for_tile(tile)
            world=compose_snapshot((dataset.get_chunk(tile),),frame)
            from shapely.geometry import Polygon
            sea=unary_union([Polygon(s.outer,s.holes) for s in world.surfaces if s.kind=='sea'])
            for building in world.buildings:
                self.assertAlmostEqual(Polygon(building.outer,building.holes).intersection(sea).area,0)
