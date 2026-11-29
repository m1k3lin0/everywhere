"""Arricchimento delle scene, compatibile anche con i chunk gia presenti in cache."""

from copy import deepcopy
from math import cos, sin, tau
from data_store.codec import in_ring
from .catalog import default_catalog
from .inference import infer_style
from .parts import attach_parts


def base_id(value):
    """Ricollega parti geometriche alla way o relazione OSM che le ha generate."""
    return value.split(".", 1)[0]


def polygon_area(ring):
    """Misura l'area per scegliere l'impronta principale quando un POI e su un edificio."""
    return abs(sum(a[0] * b[1] - b[0] * a[1]
                   for a, b in zip(ring, (*ring[1:], ring[0])))) / 2 if ring else 0


def apply_appearance(building, metadata, catalog):
    """Aggiunge identita e ricetta, correggendo soltanto altezze di default note."""
    feature = {**metadata, **building}
    feature["osm_tags"] = {**metadata.get("osm_tags", {}), **building.get("osm_tags", {})}
    if metadata.get("kind"):
        feature.setdefault("kind",metadata["kind"])
    # Nei vecchi chunk Wikidata e sul POI, non sul poligono dell'edificio.
    if metadata.get("wikidata"):
        feature.setdefault("wikidata", metadata["wikidata"])
    appearance = catalog.resolve(feature)
    if not appearance:
        return
    for key in ("name", "wikidata"):
        if feature.get(key):
            building[key] = feature[key]
    entry = catalog.identify(feature)
    if entry and building.get("height_src", "default") == "default":
        building["height"] = max(entry["height"],building.get("min_height",0)+.1)
        building["height_src"] = "catalog"
    elif not entry and building.get("height_src", "default") == "default":
        automatic = infer_style(feature)
        if automatic:
            building["height"] = max(automatic.default_height,building.get("min_height",0)+.1)
            building["height_src"] = "inferred"
    if feature.get("osm_tags"):
        building["osm_tags"] = feature["osm_tags"]
    if feature.get("kind"):
        building["kind"] = feature["kind"]
    building.setdefault("render", {})["landmark"] = appearance.document()


def decorate_document(document, catalog=None, *, copy_document=True):
    """Unisce edifici e POI in una copia, senza modificare cache o riferimenti originali."""
    catalog = catalog or default_catalog(document.get("landmark_mode")=="enhanced")
    # Il builder puo passare un documento appena creato, di cui possiede tutti
    # i dati mutabili; le API pubbliche continuano a proteggere gli originali.
    result = deepcopy(document) if copy_document else document
    result["landmark_mode"] = "enhanced" if catalog.use_presets else "auto"
    chunks = result["chunks"]
    attach_parts(chunks)
    buildings = [b for c in chunks for b in c["layers"].get("buildings", [])]
    points = {}
    for chunk in chunks:
        for poi in chunk["layers"].get("landmarks", []):
            if not poi.get("point") and poi.get("outer"):
                from shapely.geometry import Polygon
                center=Polygon(poi["outer"],poi.get("holes",[])).centroid
                poi["point"]=[center.x,center.y]
            points.setdefault(poi["id"], (poi, chunk))
    by_id = {}
    for building in buildings:
        identity = base_id(building["id"])
        if identity not in by_id or polygon_area(building["outer"]) > polygon_area(by_id[identity]["outer"]):
            by_id[identity] = building
    linked = set()
    for poi, _ in points.values():
        target = by_id.get(base_id(poi["id"]))
        automatic = infer_style(poi)
        architectural = automatic and automatic.model in ("tower","lattice_tower","church","mosque","castle","amphitheatre","arch","pyramid")
        if target is None and (catalog.identify(poi) or architectural) and poi.get("point"):
            candidates = [b for b in buildings if in_ring(poi["point"], b["outer"])
                          and (catalog.identify(poi) or
                               polygon_area(b["outer"]) <= automatic.default_width*automatic.default_depth*4)]
            target = max(candidates, key=lambda b: polygon_area(b["outer"]), default=None)
        if target is not None:
            apply_appearance(target, poi, catalog)
            linked.add(poi["id"])
    for building in buildings:
        apply_appearance(building, {}, catalog)
    # Evita la doppia rappresentazione quando un sito e mappato come punto e area.
    known = [(b.get("render", {}).get("landmark", {}).get("key"), b) for b in buildings]
    for poi, chunk in points.values():
        if poi["id"] in linked or not poi.get("point"):
            continue
        appearance = catalog.resolve(poi)
        if appearance is None:
            continue
        x, y = poi["point"]
        if any(key == appearance.key and in_ring((x, y), b["outer"]) for key, b in known):
            continue
        entry = catalog.identify(poi)
        automatic = infer_style(poi)
        width, depth = (entry["width"], entry["depth"]) if entry else (automatic.default_width, automatic.default_depth)
        if poi.get("outer"):
            outer=deepcopy(poi["outer"])
        elif appearance.model in ("lattice_tower", "pyramid", "arch"):
            outer = [(x - width/2, y - depth/2), (x + width/2, y - depth/2),
                     (x + width/2, y + depth/2), (x - width/2, y + depth/2)]
        else:
            outer = [(x + cos(tau*i/32)*width/2, y + sin(tau*i/32)*depth/2) for i in range(32)]
        synthetic = {"id": "poi:" + poi["id"], "outer": outer, "holes": deepcopy(poi.get("holes",[])), "poi_id": poi["id"],
                     "type": "monument", "height": poi.get("height") or (entry["height"] if entry else automatic.default_height),
                     "height_src": "height" if poi.get("height") else ("catalog" if entry else "inferred"), "landmark": True,
                     "name": poi.get("name"), "wikidata": poi.get("wikidata"),
                     "osm_tags": dict(poi.get("osm_tags",{})),
                     "render": {"landmark": appearance.document()}}
        chunk["layers"].setdefault("buildings", []).append(synthetic)
        known.append((appearance.key, synthetic))
    return result
