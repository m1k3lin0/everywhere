"""Associazione geometrica delle parti OSM ai rispettivi edifici, senza cataloghi."""

from copy import deepcopy
from .inference import positive_number


def normalize_part(part, parent=None):
    """Normalizza quote e tetti; eredita dal genitore solo i dati non specificati dalla parte."""
    parent = parent or {}
    tags = {key:value for key,value in parent.get("osm_tags",{}).items()
            if key in ("building:colour","building:color","building:material")}
    tags.update(part.get("osm_tags",{}))
    minimum = max(0,float(part.get("min_height",0)))
    height = float(part["height"])
    if part.get("height_src","default") == "default" and parent.get("height"):
        height = float(parent["height"])
    height = max(minimum+.1,height)
    roof_height = positive_number(tags.get("roof:height"))
    if roof_height is None and positive_number(tags.get("roof:levels")):
        roof_height = positive_number(tags["roof:levels"])*3.2
    shape = tags.get("roof:shape","flat")
    if roof_height is None:
        roof_height = 0 if shape == "flat" else (height-minimum)*.3
    return {"id":part["id"],"outer":deepcopy(part["outer"]),"holes":deepcopy(part.get("holes",[])),
            "height":height,"min_height":minimum,"roof_shape":shape,
            "roof_height":min(max(0,roof_height),height-minimum),"osm_tags":tags}


def attach_parts(chunks):
    """Associa ogni parte una sola volta al piu piccolo edificio che ne contiene l'impronta."""
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree
    buildings = [b for c in chunks for b in c["layers"].get("buildings",[]) if not b.get("poi_id")]
    # Un documento gia arricchito deve rimanere idempotente.
    attached = {p["id"] for b in buildings for p in b.get("parts",[])}
    parts = {}
    for chunk in chunks:
        for part in chunk["layers"].get("building_parts",[]):
            parts.setdefault(part["id"],(part,chunk))
    if not parts:
        return
    polygons = [Polygon(b["outer"],b.get("holes",[])) for b in buildings]
    tree = STRtree(polygons) if polygons else None
    for part,chunk in parts.values():
        if part["id"] in attached:
            continue
        polygon = Polygon(part["outer"],part.get("holes",[]))
        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            continue
        candidates = []
        if tree is not None:
            for index in tree.query(polygon):
                parent = polygons[index]
                if parent.is_valid and parent.area >= polygon.area*.8 and parent.intersection(polygon).area >= polygon.area*.8:
                    candidates.append(int(index))
        if candidates:
            index = min(candidates,key=lambda i:polygons[i].area)
            building = buildings[index]
            building.setdefault("outline_height",building["height"])
            normalized = normalize_part(part,{**building,"height":building["outline_height"]})
            building.setdefault("parts",[]).append(normalized)
            building["height"] = max(building["height"],normalized["height"])
            building["height_src"] = "parts"
        else:
            standalone = deepcopy(part)
            standalone["parts"] = [normalize_part(part)]
            standalone["part_only"] = True
            chunk["layers"].setdefault("buildings",[]).append(standalone)
        attached.add(part["id"])
    # Si completa solo il margine non descritto dalle parti. Un vuoto interamente
    # racchiuso dalle parti e un cortile/arena: l'outline non deve coprirlo.
    from shapely.ops import unary_union
    for building in buildings:
        if not building.get("parts") or building.get("parts_complete"):
            continue
        polygon = Polygon(building["outer"],building.get("holes",[]))
        occupied = unary_union([Polygon(p["outer"],p.get("holes",[])) for p in building["parts"]])
        remaining = polygon.difference(occupied)
        components = [remaining] if remaining.geom_type == "Polygon" else getattr(remaining,"geoms",())
        for i,component in enumerate(components):
            # Piccole fessure derivano dalla semplificazione indipendente degli anelli.
            if component.geom_type != "Polygon" or component.area < max(.01,polygon.area*.0001):
                continue
            if component.distance(polygon.exterior) > .2:
                building.setdefault("holes",[]).append(list(component.exterior.coords)[:-1])
                continue
            residual = {**building,"id":building["id"]+f".remaining{i}",
                        "outer":list(component.exterior.coords)[:-1],
                        "holes":[list(r.coords)[:-1] for r in component.interiors],
                        "height":building.get("outline_height",building["height"]),"height_src":"height"}
            building["parts"].append(normalize_part(residual))
        building["parts_complete"] = True
