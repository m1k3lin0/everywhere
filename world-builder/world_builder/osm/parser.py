"""Classificazione OSM, altezze di default e ricostruzione di poligoni con cortili."""

import math

from world_builder.projection import Projector
from world_builder.osm.tags import semantic_tags

LEVEL_HEIGHT = 3.2        # metri per piano
FALLBACK_HEIGHT = 10.0    # se non sappiamo nulla dell'edificio
MIN_BUILDING_AREA = 4.0   # m2: sotto questa soglia e' rumore

# ---------- Tabelle di classificazione ----------

DEFAULT_HEIGHT = {
    "house": 7, "detached": 7, "semidetached_house": 7, "terrace": 8, "bungalow": 5,
    "residential": 14, "apartments": 18, "dormitory": 15, "hotel": 18,
    "commercial": 14, "retail": 8, "office": 20, "industrial": 8, "warehouse": 8,
    "garage": 3, "garages": 3, "shed": 3, "roof": 4, "carport": 3, "kiosk": 3,
    "church": 18, "cathedral": 35, "chapel": 8, "mosque": 18, "synagogue": 14,
    "temple": 14, "castle": 20, "monastery": 15,
    "hospital": 18, "school": 10, "university": 14, "public": 12, "civic": 14,
}
RELIGIOUS = {"church", "cathedral", "chapel", "mosque", "synagogue", "temple",
             "monastery", "shrine"}
LANDMARK_BUILDINGS = RELIGIOUS | {"castle"}
STRUCTURAL_BUILDINGS = LANDMARK_BUILDINGS | {"tower","bell_tower","minaret","lighthouse","pyramid","amphitheatre"}
LANDMARK_TAGS = ("wikidata", "historic", "heritage", "roof:shape", "roof:height",
                 "man_made", "amenity", "ruins", "artwork_type")

# highway -> (classe, larghezza in metri)
ROAD_CLASS = {
    "motorway": ("major", 12), "trunk": ("major", 12), "primary": ("major", 10),
    "secondary": ("major", 9), "tertiary": ("major", 8),
    "residential": ("street", 6), "unclassified": ("street", 6),
    "road": ("street", 6), "living_street": ("street", 5), "service": ("service", 4),
    "pedestrian": ("pedestrian", 5),
    "footway": ("path", 2), "path": ("path", 2), "steps": ("path", 2),
    "cycleway": ("path", 2.5), "track": ("path", 3), "bridleway": ("path", 2),
}
WATERWAY_WIDTH = {"river": 20, "canal": 10, "stream": 3, "ditch": 1.5, "drain": 1.5}


# ---------- Utilita' geometriche ----------



def way_points(geometry, proj):
    """Proietta la geometria di una way OSM nel riferimento metrico del chunk."""
    return [proj(p["lat"], p["lon"]) for p in (geometry or []) if p]


def is_closed(pts):
    """Riconosce una linea con almeno tre lati e primo punto ripetuto in chiusura."""
    return len(pts) >= 4 and pts[0] == pts[-1]


def ring_area(ring):
    """Calcola l'area assoluta di un anello con la formula dei prodotti incrociati."""
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def centroid(pts):
    """Calcola il punto medio dei vertici per classificare e posizionare gli oggetti."""
    return (round(sum(p[0] for p in pts) / len(pts), 1),
            round(sum(p[1] for p in pts) / len(pts), 1))


def point_in_ring(pt, ring):
    """Verifica con ray casting se un punto appartiene all'anello fornito."""
    x, y = pt
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def join_rings(segments):
    """Unisce segmenti aperti in anelli chiusi (servono per i multipoligoni)."""
    segs = [list(s) for s in segments if len(s) >= 2]
    rings = []
    while segs:
        ring = segs.pop()
        while ring[0] != ring[-1]:
            for i, s in enumerate(segs):
                if s[0] == ring[-1]:
                    ring.extend(s[1:])
                elif s[-1] == ring[-1]:
                    ring.extend(reversed(s[:-1]))
                elif s[-1] == ring[0]:
                    ring[:0] = s[:-1]
                elif s[0] == ring[0]:
                    ring[:0] = list(reversed(s[1:]))
                else:
                    continue
                segs.pop(i)
                break
            else:
                break  # nessun segmento si aggancia: l'anello non si chiude
        if len(ring) >= 4 and ring[0] == ring[-1]:
            rings.append(ring)
    return rings


def polygons_from_element(el, proj):
    """Restituisce una lista di (anello_esterno, [buchi]) senza il punto finale duplicato."""
    if el["type"] == "way":
        pts = way_points(el.get("geometry"), proj)
        return [(pts[:-1], [])] if is_closed(pts) else []
    if el["type"] == "relation":
        outers, inners = [], []
        for m in el.get("members", []):
            if m.get("type") != "way" or not m.get("geometry"):
                continue
            pts = way_points(m["geometry"], proj)
            (inners if m.get("role") == "inner" else outers).append(pts)
        inner_rings = join_rings(inners)
        result = []
        for o in join_rings(outers):
            holes = [h[:-1] for h in inner_rings if point_in_ring(h[0], o[:-1])]
            result.append((o[:-1], holes))
        return result
    return []


# ---------- Utilita' sui tag ----------

def parse_meters(value):
    """Interpreta una misura OSM in metri, rifiutando valori assenti, non validi o non finiti."""
    if not value:
        return None
    s = str(value).strip().lower().replace(",", ".")
    if s.endswith("m"):
        s = s[:-1].strip()
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) and v > 0 else None


def building_height(tags):
    """Altezza in metri e da dove arriva: tag height, piani, oppure default per tipo."""
    h = parse_meters(tags.get("height"))
    if h:
        return h, "height"
    levels = parse_meters(tags.get("building:levels"))
    if levels:
        roof = parse_meters(tags.get("roof:height")) or (parse_meters(tags.get("roof:levels")) or 0)*LEVEL_HEIGHT
        return round(levels * LEVEL_HEIGHT + roof, 1), "levels"
    return float(DEFAULT_HEIGHT.get(tags.get("building") or tags.get("building:part"), FALLBACK_HEIGHT)), "default"


def archetype(btype, height):
    """Sceglie l'archetipo visivo dell'edificio in base a tipo e altezza."""
    if btype in RELIGIOUS or btype == "castle":
        return "religious"
    if btype in ("industrial", "warehouse", "factory", "hangar"):
        return "industrial"
    if btype in ("garage", "garages", "shed", "roof", "carport", "kiosk", "hut", "cabin"):
        return "small"
    if btype in ("house", "detached", "semidetached_house", "terrace", "bungalow"):
        return "house"
    return "highrise" if height >= 30 else "block"


def is_landmark(tags):
    """Riconosce edifici e POI da preservare usando i tag storici, religiosi e turistici."""
    return (any(k in tags for k in ("historic", "heritage", "wikidata"))
            or tags.get("tourism") in ("attraction", "artwork")
            or tags.get("amenity") == "fountain"
            or tags.get("man_made") in ("obelisk","tower","lighthouse","water_tower","minaret","arch")
            or tags.get("building") in STRUCTURAL_BUILDINGS)


def keep_landmark(tags):
    """Conserva POI nominati o con una forma esplicita, anche se privi di nome e Wikidata."""
    structural = (tags.get("building") in STRUCTURAL_BUILDINGS
                  or tags.get("man_made") in ("obelisk","tower","lighthouse","water_tower","minaret","arch")
                  or tags.get("historic") in ("arch","city_gate","obelisk","statue")
                  or tags.get("amenity")=="fountain" or tags.get("artwork_type")=="statue"
                  or tags.get("memorial") in ("obelisk","statue"))
    return is_landmark(tags) and bool(tags.get("name") or tags.get("wikidata") or structural)


def flag(tags, key):
    """Interpreta un tag booleano OSM distinguendo valori affermativi e negativi."""
    return tags.get(key) not in (None, "no")


# ---------- Parsing del chunk ----------

def parse_chunk(raw, bounds):
    """Classifica gli elementi OSM in edifici, strade, superfici e POI con altezze e geometrie locali."""
    proj = Projector(*bounds)
    out = {k: [] for k in ("buildings", "roads", "railways", "squares",
                           "water", "waterways", "green", "landmarks", "building_parts", "street_objects", "barriers", "openings", "coastlines")}

    def poly_entry(eid, idx, ring, holes, extra):
        """Crea una feature poligonale uniforme, preservando anello esterno e cortili."""
        c = centroid(ring)
        return {"id": eid if idx == 0 else f"{eid}.{idx}",
                "outer": ring, "holes": holes,
                "area": round(ring_area(ring), 1),
                "owned": proj.inside(c),   # il chunk "possiede" cio' che ha il baricentro dentro
                **extra}

    for el in raw.get("elements", []):
        tags = el.get("tags", {})
        eid = f"{el['type'][0]}{el['id']}"
        name = tags.get("name")
        polys = None

        def get_polys():
            """Ricostruisce i poligoni di ways e multipoligoni, assegnando i fori al loro anello esterno."""
            nonlocal polys
            if polys is None:
                polys = polygons_from_element(el, proj)
            return polys

        # Arredi e varchi sono punti OSM reali. Si ignorano gli oggetti interni.
        if el["type"]=="node" and tags.get("indoor")!="yes":
            point=proj(el["lat"],el["lon"])
            if tags.get("amenity")=="bench" or tags.get("highway")=="street_lamp":
                kind="bench" if tags.get("amenity")=="bench" else "street_lamp"
                out["street_objects"].append({"id":eid,"point":point,"kind":kind,
                    "height":min(12,parse_meters(tags.get("height")) or (5.5 if kind=="street_lamp" else .9)),
                    "direction":tags.get("direction"),"layer":tags.get("layer")})
            if tags.get("barrier") in ("entrance","gate","lift_gate","swing_gate","kissing_gate","cycle_barrier"):
                out["openings"].append({"id":eid,"point":point,"layer":tags.get("layer"),
                    "width":min(20,parse_meters(tags.get("width")) or 2.5),
                    "passable":tags.get("foot",tags.get("access")) not in ("no","private") and tags.get("locked")!="yes"})
        if el["type"]=="way":
            kind=tags.get("barrier")
            if kind not in ("guard_rail","wall","retaining_wall","fence","city_wall"):
                kind="cliff" if tags.get("natural")=="cliff" else "embankment" if tags.get("man_made")=="embankment" else None
            if kind:
                pts=way_points(el.get("geometry"),proj)
                if len({tuple(p) for p in pts})>=2:
                    out["barriers"].append({"id":eid,"points":pts,"kind":kind,"layer":tags.get("layer"),
                        "height":min(20,parse_meters(tags.get("height")) or (.85 if kind=="guard_rail" else 1.2 if kind=="fence" else 2.))})

        # --- edifici ---
        is_part = tags.get("building:part") not in (None,"no")
        if (tags.get("building") not in (None,"no")) or is_part:
            h, src = building_height(tags)
            minimum = parse_meters(tags.get("min_height")) or (parse_meters(tags.get("building:min_level")) or 0)*LEVEL_HEIGHT
            h = max(h,minimum+.1)
            building_type = tags.get("building:part") if is_part else tags["building"]
            for i, (ring, holes) in enumerate(get_polys()):
                e = poly_entry(eid, i, ring, holes, {
                    "type": building_type, "height": h, "height_src": src, "min_height":minimum,
                    "archetype": archetype(building_type, h), "osm_tags":semantic_tags(tags),
                    "landmark": is_landmark(tags), "name": name,
                    **{key: tags[key] for key in LANDMARK_TAGS if key in tags}})
                if e["area"] >= MIN_BUILDING_AREA:
                    out["building_parts" if is_part else "buildings"].append(e)

        # --- piazze e aree pedonali ---
        if tags.get("place") == "square" or (
                tags.get("highway") in ("pedestrian", "footway") and tags.get("area") == "yes"):
            kind = "square" if tags.get("place") == "square" else "pedestrian_area"
            if el["type"] == "node":
                out["squares"].append({"id": eid, "kind": kind, "name": name,
                                       "point": proj(el["lat"], el["lon"])})
            for i, (ring, holes) in enumerate(get_polys()):
                out["squares"].append(poly_entry(eid, i, ring, holes,
                                                 {"kind": kind, "name": name}))

        # --- strade (linee) ---
        hw = tags.get("highway")
        if hw and el["type"] == "way" and tags.get("area") != "yes":
            cls = ROAD_CLASS.get(hw.replace("_link", ""))
            if cls and tags.get("footway") not in ("sidewalk", "crossing"):
                pts = way_points(el.get("geometry"), proj)
                if len(pts) >= 2:
                    out["roads"].append({
                        "id": eid, "highway": hw, "class": cls[0],
                        "width": parse_meters(tags.get("width")) or cls[1],
                        "bridge": flag(tags, "bridge"), "tunnel": flag(tags, "tunnel"),
                        "layer": tags.get("layer"), "surface":tags.get("surface"),
                        "tunnel_kind":tags.get("tunnel"),
                        "tracktype":tags.get("tracktype"), "lanes":tags.get("lanes"),
                        "oneway": tags.get("oneway") == "yes",
                        "name": name, "points": pts})

        # --- ferrovie: conserva anche livello e tracciati coperti ---
        if tags.get("railway") in ("rail","light_rail","tram","narrow_gauge","funicular","subway") and el["type"]=="way":
            pts = way_points(el.get("geometry"), proj)
            if len(pts) >= 2:
                out["railways"].append({"id": eid, "railway": tags["railway"],
                                        "bridge":flag(tags,"bridge"),"tunnel":flag(tags,"tunnel"),
                                        "tunnel_kind":tags.get("tunnel"),"layer":tags.get("layer"),
                                        "gauge":tags.get("gauge"),"service":tags.get("service"),"points":pts})

        if tags.get("natural")=="coastline" and el["type"]=="way":
            points=way_points(el.get("geometry"),proj)
            if len({tuple(p) for p in points})>=2:
                out["coastlines"].append({"id":eid,"points":points})

        # --- acqua ---
        if tags.get("natural") == "water" or tags.get("waterway") == "riverbank":
            for i, (ring, holes) in enumerate(get_polys()):
                out["water"].append(poly_entry(eid, i, ring, holes,
                                               {"kind": tags.get("water", "water"), "name": name}))
        ww = tags.get("waterway")
        if ww in WATERWAY_WIDTH and el["type"] == "way" and not flag(tags, "tunnel") \
                and not flag(tags, "culvert"):
            pts = way_points(el.get("geometry"), proj)
            if len(pts) >= 2:
                out["waterways"].append({"id": eid, "kind": ww, "name": name,
                                         "width": parse_meters(tags.get("width")) or WATERWAY_WIDTH[ww],
                                         "points": pts})

        # --- verde ---
        gkind = tags.get("leisure") if tags.get("leisure") in ("park", "garden", "pitch") \
            else tags.get("landuse") if tags.get("landuse") in ("grass", "forest", "meadow", "orchard", "vineyard") \
            else tags.get("natural") if tags.get("natural") in ("wood","scrub","heath") else None
        if gkind:
            for i, (ring, holes) in enumerate(get_polys()):
                out["green"].append(poly_entry(eid, i, ring, holes, {"kind":gkind,"name":name,"vegetation_tags":{k:tags[k] for k in ("leaf_type","leaf_cycle","genus","species","crop") if k in tags}}))

        # --- monumenti / punti d'interesse (servono per i modelli speciali) ---
        if keep_landmark(tags):
            if el["type"] == "node":
                pt = proj(el["lat"], el["lon"])
            else:
                pts = way_points(el.get("geometry"), proj) if el["type"] == "way" else [
                    p for m in el.get("members", []) for p in way_points(m.get("geometry"), proj)]
                pt = centroid(pts) if pts else None
            if pt:
                metadata = {
                    "id": eid, "name": name, "wikidata": tags.get("wikidata"),
                    "kind": tags.get("historic") or tags.get("tourism") or tags.get("building"),
                    "is_building": "building" in tags, "point": pt,
                    "type": tags.get("building"),
                    "height": parse_meters(tags.get("height")),
                    "height_src": "height" if parse_meters(tags.get("height")) else "default",
                    "osm_tags":semantic_tags(tags),
                    **{key: tags[key] for key in LANDMARK_TAGS if key in tags}}
                if tags.get("building") in (None,"no") and not is_part and get_polys():
                    for i,(ring,holes) in enumerate(get_polys()):
                        extra={key:value for key,value in metadata.items() if key not in ("id","point")}
                        out["landmarks"].append(poly_entry(eid,i,ring,holes,{**extra,"landmark":True}))
                else:
                    out["landmarks"].append(metadata)

    return out

