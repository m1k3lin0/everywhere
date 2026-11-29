"""Modello immutabile della scena e adattamento del formato JSON, senza motore grafico."""

import json
from dataclasses import dataclass
from pathlib import Path
from world_builder.landmarks.catalog import LandmarkAppearance
from world_builder.landmarks.resolver import decorate_document


Point = tuple[float, float]
Ring = tuple[Point, ...]



@dataclass(frozen=True)
class BuildingPart:
    """Volume Simple 3D Buildings con impronta, quota inferiore e copertura propria."""
    id: str
    outer: Ring
    holes: tuple[Ring,...]
    height: float
    min_height: float = 0
    roof_shape: str = "flat"
    roof_height: float = 0
    tags: tuple[tuple[str,object],...] = ()


@dataclass(frozen=True)
class Building:
    """Impronta, cortili e altezza in metri; condivisi da grafica e collisioni."""
    id: str
    outer: Ring
    holes: tuple[Ring, ...]
    height: float
    archetype: str = "block"
    name: str | None = None
    wikidata: str | None = None
    landmark: LandmarkAppearance | None = None
    parts: tuple[BuildingPart,...] = ()
    tags: tuple[tuple[str,object],...] = ()
    min_height: float = 0
    part_only: bool = False

    @property
    def collision_shapes(self):
        """Usa i volumi a quota pedonale; le parti alte lasciano libero il passaggio inferiore."""
        if self.parts:
            return tuple(p for p in self.parts if p.min_height < 2
                         and dict(p.tags).get("building:part") != "roof")
        return (self,) if self.min_height < 2 else ()


@dataclass(frozen=True)
class Road:
    """Polilinea stradale con larghezza in metri e classe di rappresentazione."""
    id: str
    points: tuple[Point, ...]
    width: float
    road_class: str = "street"
    highway: str = "residential"
    bridge: bool = False
    tunnel: bool = False
    layer: int = 0
    surface: str = ""
    tracktype: str = ""
    lanes: str = ""
    tunnel_kind: str = ""


@dataclass(frozen=True)
class Railway:
    """Singolo asse ferroviario OSM; scartamento in metri e nessun legame con il renderer."""
    id:str
    points:Ring
    railway:str="rail"
    gauge:float=1.435
    bridge:bool=False
    tunnel:bool=False
    layer:int=0
    tunnel_kind:str=""
    service:str=""

    @property
    def width(self):
        """Larghezza stilizzata della massicciata intorno alle due rotaie."""
        return self.gauge+1.8

    def as_road(self):
        """Adatta il tracciato ai profili di ponti e gallerie gia condivisi con le strade."""
        return Road("rail:"+self.id,self.points,self.width,highway="railway",bridge=self.bridge,
                    tunnel=self.tunnel,layer=self.layer,tunnel_kind=self.tunnel_kind)


def railway_gauge(entry):
    """OSM esprime gauge in millimetri; i valori assenti usano un ripiego dichiarato."""
    fallback=1.0 if entry.get("railway")=="narrow_gauge" else 1.435
    try:
        gauge=float(str(entry.get("gauge","")).split(";")[0])/1000
        return gauge if .5<=gauge<=2.2 else fallback
    except (ValueError,TypeError):return fallback


@dataclass(frozen=True)
class Surface:
    """Poligono di acqua, verde, piazza o copertura, con eventuali anelli interni."""
    id: str
    layer: str
    outer: Ring
    holes: tuple[Ring, ...] = ()
    kind: str = ""
    tags: tuple[tuple[str,str],...] = ()


@dataclass(frozen=True)
class StreetObject:
    """Arredo puntuale reale; orientamento opzionale come espresso da OSM."""
    id: str
    point: Point
    kind: str
    height: float = 5.5
    direction: str | None = None
    layer: int = 0


@dataclass(frozen=True)
class Barrier:
    """Linea fisica OSM oppure guardrail stilizzato esplicitamente marcato come inferito."""
    id: str
    points: Ring
    kind: str = "wall"
    height: float = 2.
    layer: int = 0
    inferred: bool = False
    source_road: str = ""


@dataclass(frozen=True)
class Opening:
    """Varco pedonale esplicito, con larghezza stimata quando non mappata."""
    id: str
    point: Point
    width: float = 2.5
    layer: int = 0
    passable: bool = True


@dataclass(frozen=True)
class WorldScene:
    """Snapshot immutabile: geometrie e copertura nel medesimo riferimento locale."""
    reference_tile: tuple[int, int, int]
    origin_latlon: tuple[float, float]
    bounds: tuple[float, float, float, float]
    buildings: tuple[Building, ...]
    attribution: str
    roads: tuple[Road, ...] = ()
    surfaces: tuple[Surface, ...] = ()
    loaded_bounds: tuple[tuple[float, float, float, float], ...] = ()
    tiles: tuple[tuple[int, int, int], ...] = ()
    playable_polygons: tuple[Surface, ...] = ()
    terrain: object | None = None  # TerrainPatch neutrale, opzionale; la fisica resta in XY.
    railways: tuple[Railway,...] = ()
    street_objects: tuple[StreetObject,...] = ()
    barriers: tuple[Barrier,...] = ()
    openings: tuple[Opening,...] = ()
    barrier_runs: tuple[Barrier,...] = ()  # Linee preparate con varchi, condivise da grafica e fisica.
    barrier_network: object | None = None
    visual_chunks: tuple = ()  # Piani grafici opzionali, senza oggetti del backend.


def road_layer(entry):
    """Layer ordina le strade: non e una quota in metri. I valori invalidi usano il tipo."""
    try:return max(-10,min(10,int(entry.get("layer"))))
    except (ValueError,TypeError):return 0 if entry.get("tunnel_kind") in ("building_passage","avalanche_protector","covered") else -1 if entry.get("tunnel") else 1 if entry.get("bridge") else 0


def read_ring(points) -> Ring:
    """Converte un anello JSON in una tupla immutabile di punti numerici."""
    return tuple((float(x), float(y)) for x, y in points)


def load_scene(path: Path) -> WorldScene:
    """Adatta il formato del builder alle strutture del client."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return scene_from_document(document)


def scene_from_document(document, *, catalog=None,decorated=False) -> WorldScene:
    """Adattatore comune per file e risposte del provider di chunk."""
    chunks = (document if decorated else decorate_document(document,catalog))["chunks"]

    if not chunks:
        raise ValueError("La scena non contiene chunk.")

    if document.get("axes") != {"x": "east", "y": "north"}:
        raise ValueError("Sistema di coordinate della scena non supportato.")

    buildings = []
    seen_ids = set()

    for chunk in chunks:
        for entry in chunk["layers"]["buildings"]:
            recipe = entry.get("render", {}).get("landmark")
            building_id = entry["id"]

            if building_id in seen_ids:
                raise ValueError(f"Edificio duplicato: {building_id}")

            seen_ids.add(building_id)

            buildings.append(
                Building(
                    id=building_id,
                    outer=read_ring(entry["outer"]),
                    holes=tuple(
                        read_ring(ring)
                        for ring in entry.get("holes", [])
                    ),
                    height=float(entry["height"]),
                    archetype=entry.get("render", {}).get(
                        "archetype", entry.get("archetype", "block")
                    ),
                    name=entry.get("name"), wikidata=entry.get("wikidata"),
                    landmark=LandmarkAppearance(recipe["key"], recipe["model"],
                        tuple(sorted(recipe.get("parameters", {}).items())),
                        recipe.get("identity_source", "tags"),tuple(recipe.get("evidence",())),
                        recipe.get("confidence","explicit")) if recipe else None,
                    parts=tuple(BuildingPart(p["id"],read_ring(p["outer"]),
                        tuple(read_ring(r) for r in p.get("holes",())),float(p["height"]),
                        float(p.get("min_height",0)),p.get("roof_shape","flat"),float(p.get("roof_height",0)),
                        tuple(sorted(p.get("osm_tags",{}).items()))) for p in entry.get("parts",())),
                    tags=tuple(sorted(entry.get("osm_tags",{}).items())),
                    min_height=float(entry.get("min_height",0)),part_only=entry.get("part_only",False),
                )
            )

    roads_by_id = {}

    for chunk in chunks:
        for entry in chunk["layers"].get("roads", []):
            points = read_ring(entry["points"])
            if len(points) < 2:
                continue

            # La stessa strada puo essere presente in piu chunk.
            roads_by_id.setdefault(
                entry["id"],
                Road(
                    id=entry["id"],
                    points=points,
                    width=float(entry["width"]),
                    road_class=entry.get("class", "street"),
                    highway=entry.get("highway", "residential"),
                    bridge=bool(entry.get("bridge")),tunnel=bool(entry.get("tunnel")),
                    layer=road_layer(entry),surface=entry.get("surface") or "",
                    tracktype=entry.get("tracktype") or "",lanes=str(entry.get("lanes") or ""),
                    tunnel_kind=entry.get("tunnel_kind") or "",
                ),
            )

    railways_by_id={}
    for chunk in chunks:
        for entry in chunk["layers"].get("railways",[]):
            points=read_ring(entry.get("points",()))
            if len(points)<2 or len(set(points))<2:continue
            railways_by_id.setdefault(entry["id"],Railway(
                entry["id"],points,entry.get("railway","rail"),railway_gauge(entry),
                bool(entry.get("bridge")),bool(entry.get("tunnel")),road_layer(entry),
                entry.get("tunnel_kind") or "",entry.get("service") or ""))

    surfaces_by_id = {}
    for chunk in chunks:
        for layer in ("green", "squares", "water"):
            for entry in chunk["layers"].get(layer, []):
                if not entry.get("outer"):
                    continue
                key = (layer, entry["id"])
                surfaces_by_id.setdefault(
                    key,
                    Surface(
                        id=entry["id"], layer=layer,kind=entry.get("kind", ""),
                        tags=tuple(sorted(entry.get("vegetation_tags",{}).items())),
                        outer=read_ring(entry["outer"]),
                        holes=tuple(read_ring(r) for r in entry.get("holes", [])),
                    ),
                )

    street_objects={}
    barriers={}
    openings={}
    for chunk in chunks:
        layers=chunk["layers"]
        for entry in layers.get("street_objects",()):
            street_objects.setdefault(entry["id"],StreetObject(entry["id"],tuple(entry["point"]),entry["kind"],
                float(entry.get("height") or 5.5),entry.get("direction"),road_layer(entry)))
        for entry in layers.get("barriers",()):
            points=read_ring(entry.get("points",()))
            if len(set(points))>=2:
                barriers.setdefault(entry["id"],Barrier(entry["id"],points,entry.get("kind","wall"),
                    float(entry.get("height") or 2),road_layer(entry)))
        for entry in layers.get("openings",()):
            openings.setdefault(entry["id"],Opening(entry["id"],tuple(entry["point"]),
                float(entry.get("width") or 2.5),road_layer(entry),bool(entry.get("passable",True))))

    bounds = (
        min(chunk["bounds_m"][0] for chunk in chunks),
        min(chunk["bounds_m"][1] for chunk in chunks),
        max(chunk["bounds_m"][2] for chunk in chunks),
        max(chunk["bounds_m"][3] for chunk in chunks),
    )

    origin = document["origin"]

    return WorldScene(
        reference_tile=tuple(document["reference_tile"]),
        origin_latlon=(origin["lat"], origin["lon"]),
        bounds=bounds,
        buildings=tuple(buildings),
        attribution=document["attribution"],
        roads=tuple(roads_by_id.values()),
        railways=tuple(railways_by_id.values()),
        surfaces=tuple(surfaces_by_id.values()),
        street_objects=tuple(street_objects.values()),barriers=tuple(barriers.values()),openings=tuple(openings.values()),
        loaded_bounds=tuple(tuple(c["bounds_m"]) for c in chunks),
        tiles=tuple(tuple(c["tile"]) for c in chunks if "tile" in c),
        playable_polygons=tuple(
            Surface(f"domain-{i}-{j}", "coverage", read_ring(p["outer"]),
                    tuple(read_ring(r) for r in p.get("holes", [])))
            for i, c in enumerate(chunks) for j, p in enumerate(c.get("domain", []))
        ),
    )




