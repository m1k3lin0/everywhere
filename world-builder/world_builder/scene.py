"""Assembla dati neutri in background; nessuna chiamata a Panda3D."""

from copy import deepcopy

from world_builder.models import scene_from_document
from world_builder.geo import GeoFrame
from world_builder.landmarks.resolver import decorate_document


LAYERS = ("buildings", "roads", "railways", "squares", "water", "waterways", "green", "landmarks", "building_parts")


def compose_document(sources, frame, *, catalog=None):
    """Trasforma i chunk nel riferimento comune e deduplica gli edifici per ID OSM."""
    chunks = []
    selected = {}
    for source in sources:
        tile = (source["z"], source["x"], source["y"])
        origin = source["origin"]
        projection = source.get("projection") or vars(GeoFrame.for_tile(tile))

        def point(local):
            """Porta un punto dai metri del chunk ai metri del riferimento comune."""
            return frame.project(origin["lat"] + local[1] / projection["ky"],
                                 origin["lon"] + local[0] / projection["kx"])

        layers = {name: deepcopy(source.get(name, [])) for name in LAYERS}
        for features in layers.values():
            for feature in features:
                for key in ("outer", "points"):
                    if key in feature:
                        feature[key] = [point(p) for p in feature[key]]
                if "holes" in feature:
                    feature["holes"] = [[point(p) for p in ring] for ring in feature["holes"]]
                if "point" in feature:
                    feature["point"] = point(feature["point"])
        for building in layers["buildings"]:
            previous = selected.get(building["id"])
            if previous is None or (building.get("owned") and not previous.get("owned")):
                selected[building["id"]] = building
        domain = [{"outer": [frame.project(lat, lon) for lon, lat in p["outer"]],
                   "holes": [[frame.project(lat, lon) for lon, lat in r] for r in p.get("holes", [])]}
                  for p in source.get("domain", [])]
        chunks.append({"tile": tile, "bounds_m": frame.bounds_for(tile), "layers": layers, "domain": domain})
    for chunk in chunks:
        chunk["layers"]["buildings"] = [
            building for building in chunk["layers"]["buildings"]
            if selected[building["id"]] is building
        ]
    return decorate_document({
        "chunks": chunks, "reference_tile": frame.tile,
        "origin": {"lat": frame.lat, "lon": frame.lon},
        "axes": {"x": "east", "y": "north"},
        "attribution": "© OpenStreetMap contributors, ODbL",
    },catalog)


def compose_snapshot(sources, frame, *, catalog=None):
    """Compone una scena immutabile nel riferimento del giocatore."""
    return scene_from_document(compose_document(sources, frame,catalog=catalog),catalog=catalog)
