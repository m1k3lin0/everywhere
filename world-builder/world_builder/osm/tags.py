"""Versione e campi semantici OSM conservati per il riconoscimento offline."""

FEATURE_SCHEMA = 8
RELATION_SCHEMA = 2
PBF_KEYS = ("building", "building:part", "highway", "railway", "natural", "waterway", "leisure",
            "landuse", "historic", "heritage", "tourism", "place", "wikidata", "man_made",
            "amenity", "barrier", "roof:shape", "archaeological_site", "memorial", "monument")
SEMANTIC_TAGS = ("historic", "heritage", "wikidata", "building:part", "building:shape",
                 "building:levels", "building:min_level", "building:architecture", "building:material",
                 "building:colour", "building:color", "min_height", "roof:shape", "roof:height",
                 "roof:levels", "roof:angle", "roof:orientation", "roof:direction", "roof:colour",
                 "roof:color", "roof:material", "man_made", "amenity", "ruins", "artwork_type",
                 "tower:type", "tower:construction", "tower:shape", "archaeological_site",
                 "memorial", "monument", "religion", "diameter", "width", "length", "direction")


def semantic_tags(tags):
    """Conserva solo gli indizi utili alla forma; evita di duplicare tutti i tag OSM."""
    return {key: tags[key] for key in SEMANTIC_TAGS if key in tags}
