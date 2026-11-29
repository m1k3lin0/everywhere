"""Riconoscimento senza catalogo, dettagli S3DB e aggiornamento locale dei vecchi settori."""

from copy import deepcopy
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import osmium

from world_builder.landmarks.catalog import LandmarkCatalog
from world_builder.landmarks.resolver import decorate_document
from world_builder.models import scene_from_document
from world_builder.geo import tile_at,tile_bounds,GeoFrame
from world_builder.osm.parser import parse_chunk
from world_builder.osm.importer import build_dataset
from world_builder.osm.index import build_index,index_path,extract_indexed
from world_builder.osm.tags import FEATURE_SCHEMA
from world_builder.sources.local_pbf import LazyDataset,register_pbf
from world_builder.sources.processed import Dataset
from world_builder.scene import compose_snapshot

FIXTURES=Path(__file__).parent/"fixtures"


def scene_document(buildings=(),parts=(),landmarks=()):
    """Documento metrico senza nomi di luoghi o identita registrate."""
    return {"reference_tile":[16,0,0],"origin":{"lat":0,"lon":0},"axes":{"x":"east","y":"north"},
            "attribution":"OSM","chunks":[{"tile":[16,0,0],"bounds_m":[-10,-10,100,100],
            "layers":{"buildings":list(buildings),"building_parts":list(parts),"landmarks":list(landmarks)}}]}


def box_entry(identity,x0,y0,x1,y1,height=15,minimum=0,**tags):
    """Costruisce un volume semplice con tag espliciti e quote assolute dal terreno."""
    return {"id":identity,"outer":[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],"holes":[],
            "type":"yes","height":height,"height_src":"height","min_height":minimum,"osm_tags":tags}


class AutomaticRecognitionTests(unittest.TestCase):
    def setUp(self):
        self.catalog=LandmarkCatalog(use_presets=False)

    def test_unregistered_monuments_do_not_need_names_or_wikidata(self):
        examples=[({"type":"amphitheatre"},"amphitheatre"),
                  ({"type":"yes","osm_tags":{"archaeological_site":"pyramid"}},"pyramid"),
                  ({"osm_tags":{"historic":"arch"}},"arch"),
                  ({"osm_tags":{"man_made":"tower","tower:construction":"lattice"}},"lattice_tower"),
                  ({"osm_tags":{"man_made":"obelisk"}},"obelisk"),
                  ({"osm_tags":{"roof:shape":"onion"},"type":"yes"},"osm_building")]
        for feature,model in examples:
            result=self.catalog.resolve(feature)
            self.assertEqual(result.model,model)
            self.assertEqual(result.identity_source,"osm_tags")
            self.assertTrue(result.evidence)

    def test_opaque_identity_and_monument_name_alone_never_invent_a_shape(self):
        self.assertIsNone(self.catalog.resolve({"name":"Famous monument","wikidata":"Q999999999"}))
        self.assertIsNone(self.catalog.resolve({"type":"yes","historic":"monument"}))

    def test_known_identity_uses_signature_model_and_preserves_explicit_parts_and_height(self):
        parent=box_entry("known",0,0,30,10,20)
        parent.update(wikidata="Q10285",name="Colosseo")
        part=box_entry("part",0,0,30,10,40,0,**{"building:part":"yes","roof:shape":"dome","roof:height":"10"})
        decorated=decorate_document(scene_document([parent],[part]),LandmarkCatalog())
        b=decorated["chunks"][0]["layers"]["buildings"][0]
        self.assertEqual(b["render"]["landmark"]["model"],"amphitheatre")
        self.assertTrue(b["parts"])
        self.assertEqual(b["height"],40)

    def test_part_assignment_deduplication_and_partial_outline_completion(self):
        parent=box_entry("b",0,0,30,10,15)
        part=box_entry("p",0,0,5,10,22,0,**{"building:part":"yes"})
        data=scene_document([parent],[part,deepcopy(part)])
        once=decorate_document(data,self.catalog)
        twice=decorate_document(once,self.catalog)
        self.assertEqual(once,twice)
        b=scene_from_document(twice).buildings[0]
        self.assertEqual(len(b.parts),2)
        self.assertEqual(sum(1 for p in b.parts if p.id=="p"),1)
        self.assertEqual(b.height,22)

    def test_parts_enclosing_a_courtyard_do_not_generate_a_filled_roof(self):
        parent=box_entry("outline",0,0,30,30,15)
        parts=[box_entry("south",0,0,30,5),box_entry("north",0,25,30,30),
               box_entry("west",0,5,5,25),box_entry("east",25,5,30,25)]
        once=decorate_document(scene_document([parent],parts),self.catalog)
        self.assertEqual(once,decorate_document(once,self.catalog))
        b=scene_from_document(once).buildings[0]
        self.assertEqual(len(b.parts),4)
        self.assertEqual(len(b.holes),1)
        from shapely.geometry import Point,Polygon
        self.assertFalse(any(Polygon(p.outer,p.holes).covers(Point(15,15)) for p in b.parts))

    def test_unnamed_point_and_non_building_polygon_preserve_shape(self):
        tile=tile_at(41.7064,15.727)
        raw={"elements":[{"type":"node","id":1,"lat":41.7064,"lon":15.727,
                          "tags":{"man_made":"obelisk","height":"19"}},
                         {"type":"way","id":2,"tags":{"historic":"arch","height":"12"},
                          "geometry":[{"lat":41.7064,"lon":15.727},{"lat":41.7064,"lon":15.7272},
                                      {"lat":41.7065,"lon":15.7272},{"lat":41.7065,"lon":15.727},
                                      {"lat":41.7064,"lon":15.727}]}]}
        layers=parse_chunk(raw,tile_bounds(tile))
        self.assertEqual(len(layers["landmarks"]),2)
        polygon=next(p for p in layers["landmarks"] if p["id"]=="w2")
        self.assertEqual(len(polygon["outer"]),4)
        doc=scene_document(landmarks=layers["landmarks"])
        decorated=decorate_document(doc,self.catalog)
        buildings=decorated["chunks"][0]["layers"]["buildings"]
        self.assertEqual({b["render"]["landmark"]["model"] for b in buildings},{"arch","obelisk"})
        self.assertEqual(next(b["outer"] for b in buildings if b["poi_id"]=="w2"),polygon["outer"])


class OfflineSemanticUpgradeTests(unittest.TestCase):
    def test_automatic_mode_never_reads_the_curated_catalog(self):
        with patch.object(Path,"read_text",side_effect=AssertionError("catalogo non richiesto")):
            catalog=LandmarkCatalog(use_presets=False)
            self.assertEqual(catalog.resolve({"type":"amphitheatre"}).model,"amphitheatre")

    def test_real_pbf_preserves_parts_roofs_and_unnamed_tower_without_catalog_entries(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            source=folder/"detailed.osm.pbf"
            N,W,R=osmium.osm.mutable.Node,osmium.osm.mutable.Way,osmium.osm.mutable.Relation
            positions={1:(15.7271,41.7062),2:(15.7284,41.7062),3:(15.7284,41.7067),
                       4:(15.7271,41.7067),5:(15.7277,41.7062),6:(15.7277,41.7067)}
            with osmium.SimpleWriter(source) as writer:
                for identity,location in positions.items():
                    writer.add_node(N(id=identity,location=location))
                writer.add_node(N(id=100,location=(15.728,41.7069),tags={"man_made":"tower","height":"38"}))
                writer.add_way(W(id=10,nodes=[1,2,3,4,1],tags={"building":"yes","height":"20"}))
                writer.add_way(W(id=11,nodes=[1,5,6,4,1],tags={"building:part":"yes","height":"12",
                                "roof:shape":"dome","roof:height":"4","building:colour":"#aabbcc"}))
                writer.add_way(W(id=12,nodes=[5,2,3,6,5],tags={"building:part":"yes","height":"20","min_height":"4"}))
                writer.add_relation(R(id=30,tags={"type":"building"},members=[("w",10,"outline"),("w",11,"part"),("w",12,"part")]))
            output=folder/"detailed.sqlite"
            with patch("socket.socket",side_effect=AssertionError("Rete vietata")):
                build_dataset(source,FIXTURES/"coverage.geojson",output,name="Test")
                tile=tile_at(41.7064,15.7277)
                chunk=Dataset(output).get_chunk(tile)
            self.assertEqual(len(chunk["building_parts"]),2)
            self.assertEqual(chunk["feature_schema"],FEATURE_SCHEMA)
            scene=compose_snapshot((chunk,),GeoFrame.for_tile(tile))
            parent=next(b for b in scene.buildings if b.id=="w10")
            self.assertEqual(parent.landmark.model,"osm_building")
            self.assertEqual({p.roof_shape for p in parent.parts},{"dome","flat"})
            self.assertIn(4,{p.min_height for p in parent.parts})
            tower=next(b for b in scene.buildings if b.id=="poi:n100")
            self.assertEqual(tower.landmark.model,"tower")
            self.assertEqual(tower.height,38)

    def test_old_sector_is_upgraded_once_from_local_pbf_without_rebuilding_index(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            source=folder/"town.osm.pbf"
            with osmium.SimpleWriter(source) as writer:
                for obj in osmium.FileProcessor(FIXTURES/"town.osm"):
                    writer.add(obj)
            manifest=folder/"town.world.json"
            register_pbf(source,FIXTURES/"coverage.geojson",manifest,name="Test")
            build_index(source)
            stamp=index_path(source).stat().st_mtime_ns
            lazy=LazyDataset(manifest,cache_root=folder/"sectors")
            tile=tile_at(41.70643,15.72770)
            first=lazy.get_chunk(tile)
            sector=next(lazy.root.glob("*.sqlite"))
            with closing(sqlite3.connect(sector)) as connection:
                connection.execute("DELETE FROM metadata WHERE key='feature_schema'")
                connection.commit()
            with patch("socket.socket",side_effect=AssertionError("Rete vietata")):
                updated=lazy.get_chunk(tile)
            self.assertEqual(updated["feature_schema"],FEATURE_SCHEMA)
            self.assertEqual(first["buildings"],updated["buildings"])
            with patch("world_builder.sources.local_pbf.subprocess.Popen",side_effect=AssertionError("Rigenerazione ripetuta")):
                lazy.get_chunk(tile)
            self.assertEqual(index_path(source).stat().st_mtime_ns,stamp)

    def test_legacy_index_recovers_part_multipolygons_from_indexed_relation_blocks(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            source=folder/"parts.osm.pbf"
            N,W,R=osmium.osm.mutable.Node,osmium.osm.mutable.Way,osmium.osm.mutable.Relation
            with osmium.SimpleWriter(source) as writer:
                writer.add_node(N(id=1,location=(15.727,41.706)))
                writer.add_node(N(id=20000,location=(16,42)))
                writer.add_way(W(id=1,nodes=[1],tags={"building":"yes"}))
                writer.add_way(W(id=20000,nodes=[20000],tags={"building:part":"yes"}))
                writer.add_relation(R(id=1,tags={"type":"multipolygon","building:part":"yes"},members=[("w",1,"outer"),("w",20000,"inner")]))
            build_index(source)
            with closing(sqlite3.connect(index_path(source))) as connection:
                connection.execute("DELETE FROM metadata WHERE key='relation_schema'")
                connection.execute("DELETE FROM refs WHERE kind IN (1,2)")
                connection.commit()
            output=folder/"extract.osm.pbf"
            extract_indexed(source,output,(41.705,15.726,41.707,15.728))
            ways={obj.id for obj in osmium.FileProcessor(output,osmium.osm.WAY)}
            self.assertIn(20000,ways)
