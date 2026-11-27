"""Regole generali per monumenti mai registrati nel catalogo, senza servizi esterni."""

from dataclasses import dataclass
from math import isfinite
from .resolver_geometry import footprint_metrics

SUPPORTED_ROOFS = {"flat", "gabled", "hipped", "pyramidal", "dome", "onion", "conical", "skillion", "round"}


@dataclass(frozen=True)
class InferredStyle:
    """Risultato spiegabile: famiglia geometrica, indizi e dimensioni di ripiego."""
    model: str
    parameters: tuple
    evidence: tuple[str, ...]
    confidence: str = "explicit"
    default_height: float = 10
    default_width: float = 4
    default_depth: float = 4


def positive_number(value):
    """Legge una misura positiva in metri; valori ambigui o non finiti restano assenti."""
    try:
        number = float(str(value).lower().strip().removesuffix("m").strip().replace(",", "."))
        return number if isfinite(number) and number > 0 else None
    except (TypeError, ValueError):
        return None


def tags_for(feature):
    """Unifica tag nuovi e attributi legacy senza interpretare Wikidata come una forma."""
    tags = dict(feature.get("osm_tags", {}))
    for key, value in feature.items():
        if isinstance(value, (str, int, float, bool)) and value is not None:
            tags.setdefault(key, value)
    tags.setdefault("building", feature.get("type", ""))
    if not tags.get("historic") and feature.get("kind"):
        tags["historic"] = feature["kind"]
    return tags


def infer_style(feature):
    """Deduce la famiglia da tag e geometria, mai dal nome o da una lista di identita."""
    tags = tags_for(feature)
    building = str(tags.get("building") or "").lower()
    historic = str(tags.get("historic", "")).lower()
    archaeological = str(tags.get("archaeological_site", "")).lower()
    man_made = str(tags.get("man_made", "")).lower()
    roof = str(tags.get("roof:shape", "")).lower()
    metrics = footprint_metrics(feature.get("outer", ()))
    width = positive_number(tags.get("diameter")) or positive_number(tags.get("width")) or 4
    depth = positive_number(tags.get("length")) or width
    if metrics:
        width, depth = metrics["width"], metrics["depth"]
    height = positive_number(feature.get("height")) or 10
    evidence, parameters = [], {}
    model = None
    confidence = "explicit"

    if feature.get("parts"):
        model, evidence = "osm_building", ["building:part"]
        height = max([height] + [p["height"] for p in feature["parts"]])
    elif building in ("amphitheatre", "amphitheater") or archaeological in ("amphitheatre", "amphitheater"):
        model = "amphitheatre"
        evidence = ["building=amphitheatre" if building.startswith("amphi") else "archaeological_site=amphitheatre"]
        if metrics:
            evidence.append("footprint:elliptical" if metrics["elliptical"] else "footprint:measured")
        parameters = {"bays": max(16,min(96,round((metrics["perimeter"] if metrics else 110)/6.8))),
                      "levels": max(1,min(4,round((positive_number(tags.get("building:levels")) or 3)))),
                      "ruined": tags.get("ruins") == "yes" or historic in ("ruins", "archaeological_site")}
        height = max(8,min(55,width*.26))
    elif building == "pyramid" or archaeological == "pyramid" or tags.get("memorial") == "pyramid":
        model,evidence = "pyramid", ["pyramid:type"]
        height = max(6,width*.6)
    elif historic in ("arch", "city_gate") or man_made == "arch" or tags.get("monument") in ("arch", "triumphal_arch"):
        model,evidence = "arch", ["historic="+historic if historic else "monument=arch"]
        width,depth = (width,depth) if metrics else (14,6)
        height = max(8,width*.85)
    elif man_made == "obelisk" or historic == "obelisk" or tags.get("memorial") == "obelisk":
        model,evidence = "obelisk", ["obelisk:type"]
        height = max(6,width*5)
    elif tags.get("amenity") == "fountain" or historic == "fountain":
        model,evidence,height = "fountain", ["amenity=fountain"], 4
    elif tags.get("artwork_type") == "statue" or historic == "statue" or tags.get("memorial") == "statue":
        model,evidence,height = "statue", ["statue:type"], 6
    elif (building in ("tower", "bell_tower", "clock_tower", "minaret", "lighthouse", "water_tower")
          or man_made in ("tower", "lighthouse", "water_tower", "minaret") or historic == "tower"):
        lattice = tags.get("tower:construction") == "lattice"
        model = "lattice_tower" if lattice else "tower"
        evidence = ["man_made="+man_made if man_made else "building="+building]
        if lattice:
            evidence.append("tower:construction=lattice")
            parameters["profile"] = "straight"
        parameters.update({"roof_shape": roof or ("conical" if building == "minaret" else "flat"),
                           "levels": max(1,min(12,round(positive_number(tags.get("building:levels")) or 5)))})
        height = max(10,width*3)
    elif roof in SUPPORTED_ROOFS or positive_number(tags.get("min_height")) or feature.get("min_height",0)>0:
        model,evidence = "osm_building", ["roof:shape="+roof] if roof else ["min_height"]
    elif tags.get("ruins") == "yes" or historic == "ruins":
        model,evidence = "ruins", ["historic=ruins"]
    elif building == "castle" or historic == "castle":
        model,evidence,height = "castle", ["castle:type"], 20
    elif building == "mosque":
        model,evidence,height = "mosque", ["building=mosque"], 24
    elif building in ("church", "cathedral", "basilica", "chapel", "monastery"):
        model,evidence,height = "church", ["building="+building], 18
    elif (metrics and historic not in ("", "no") and metrics["round"]
          and feature.get("height_src") == "height" and height/max(1,width) >= 2.5):
        model,evidence,confidence = "tower", ["historic="+historic,"footprint:round","height:slender"], "heuristic"
        parameters["roof_shape"] = roof or "flat"
    if not model:
        return None
    return InferredStyle(model,tuple(sorted(parameters.items())),tuple(evidence),confidence,height,width,depth)
