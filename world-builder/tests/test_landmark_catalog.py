"""Identita, compatibilita con vecchie cache e ricette esportabili dei monumenti."""

from copy import deepcopy
import json
import unittest
from world_builder.landmarks.catalog import LandmarkCatalog
from world_builder.landmarks.resolver import decorate_document
from world_builder.models import scene_from_document
from world_builder.osm.parser import parse_chunk
from world_builder.geo import tile_at,tile_bounds


def document(height_src="default"):
    """Riproduce i vecchi chunk: identita nel POI e solo un blocco nel livello edifici."""
    return {"reference_tile":[16,35042,24354],"origin":{"lat":41.89,"lon":12.49},
            "axes":{"x":"east","y":"north"},"attribution":"OSM",
            "chunks":[{"tile":[16,35042,24354],"bounds_m":[-100,-100,100,100],"layers":{
                "buildings":[{"id":"r1834818","outer":[[-90,-75],[90,-75],[90,75],[-90,75]],
                              "holes":[[[-30,-20],[30,-20],[30,20],[-30,20]]],"height":10,
                              "height_src":height_src,"type":"amphitheatre","name":"Colosseo","landmark":True}],
                "landmarks":[{"id":"r1834818","point":[0,0],"name":"Colosseo",
                              "wikidata":"Q10285","kind":"archaeological_site","is_building":True}]}}]}


class LandmarkCatalogTests(unittest.TestCase):
    def test_old_cache_identity_recovered_without_changing_input_or_collision_rings(self):
        original=document()
        before=deepcopy(original)
        scene=scene_from_document(original,catalog=LandmarkCatalog())
        building=scene.buildings[0]
        self.assertEqual(building.landmark.key,"colosseum")
        self.assertEqual(building.wikidata,"Q10285")
        self.assertEqual(building.height,48.5)
        self.assertEqual(building.outer,tuple(map(tuple,before["chunks"][0]["layers"]["buildings"][0]["outer"])))
        self.assertEqual(len(building.holes),1)
        self.assertEqual(original,before)

    def test_explicit_osm_height_is_not_replaced_by_catalog_default(self):
        scene=scene_from_document(document("height"),catalog=LandmarkCatalog())
        self.assertEqual(scene.buildings[0].height,10)

    def test_json_recipe_is_idempotent_and_needs_no_renderer_objects(self):
        first=decorate_document(document(),LandmarkCatalog())
        second=decorate_document(json.loads(json.dumps(first)))
        self.assertEqual(first,second)
        recipe=second["chunks"][0]["layers"]["buildings"][0]["render"]["landmark"]
        self.assertEqual(recipe["model"],"amphitheatre")
        self.assertEqual(recipe["parameters"]["bays"],80)

    def test_metro_and_hotel_named_after_a_monument_are_not_matched(self):
        catalog=LandmarkCatalog()
        self.assertIsNone(catalog.resolve({"name":"Colosseo","wikidata":"Q1229235"}))
        self.assertIsNone(catalog.resolve({"name":"Hotel Mercure - Delta Colosseo","type":"hotel","landmark":True}))

    def test_known_node_links_to_existing_footprint_instead_of_duplicating_it(self):
        data=document()
        data["chunks"][0]["layers"]["landmarks"][0]["id"]="n100"
        data["chunks"][0]["layers"]["buildings"][0]["name"]=""
        scene=scene_from_document(data,catalog=LandmarkCatalog())
        self.assertEqual(len(scene.buildings),1)
        self.assertEqual(scene.buildings[0].landmark.key,"colosseum")

    def test_known_point_gets_a_matching_obstacle_and_is_not_duplicated(self):
        data=document()
        data["chunks"][0]["layers"]["buildings"]=[]
        data["chunks"][0]["layers"]["landmarks"]=[{"id":"n1","name":"Tour Eiffel","point":[0,0],"wikidata":"Q243"}]
        first=decorate_document(data,LandmarkCatalog())
        second=decorate_document(first)
        self.assertEqual(len(second["chunks"][0]["layers"]["buildings"]),1)
        self.assertEqual(scene_from_document(second).buildings[0].landmark.model,"lattice_tower")

    def test_unknown_historical_building_retains_generic_fallback(self):
        catalog=LandmarkCatalog()
        self.assertIsNone(catalog.resolve({"type":"apartments","historic":"yes","wikidata":"Q999999999"}))
        self.assertEqual(catalog.resolve({"type":"castle"}).model,"castle")
        self.assertEqual(catalog.resolve({"type":"mosque"}).model,"mosque")

    def test_parser_preserves_semantic_tags_for_new_sectors(self):
        tile=tile_at(41.89,12.49)
        tags={"building":"church","wikidata":"Q1","historic":"church","roof:shape":"gabled","name":"Test"}
        geometry=[{"lat":41.89,"lon":12.49},{"lat":41.89,"lon":12.4902},
                  {"lat":41.8902,"lon":12.4902},{"lat":41.8902,"lon":12.49},{"lat":41.89,"lon":12.49}]
        chunk=parse_chunk({"elements":[{"id":1,"type":"way","tags":tags,"geometry":geometry}]},tile_bounds(tile))
        self.assertEqual(chunk["buildings"][0]["wikidata"],"Q1")
        self.assertEqual(chunk["buildings"][0]["roof:shape"],"gabled")
