"""Importazione streaming PBF: riusa classificazione, altezze e archetipi esistenti."""

from collections import Counter
from data_store.memory import MemoryCache
from datetime import datetime, timezone
import gc
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4
import zlib

from world_builder.projection import Projector
from world_builder.geo import tile_at, tile_bounds
from world_builder.osm.parser import parse_chunk, is_landmark, keep_landmark
from data_store.codec import SCALE, encode_paths
from world_builder.geo import tile_bounds as dataset_tile_bounds
from world_builder.sources.processed import FORMAT_VERSION, LAYERS
from world_builder.osm.tags import PBF_KEYS, FEATURE_SCHEMA

KEYS = PBF_KEYS


def load_coverage(path):
    """Legge e valida una copertura GeoJSON poligonale, unendo eventuali feature multiple."""
    from shapely.geometry import shape
    from shapely import make_valid
    from shapely.ops import unary_union
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if doc.get("type") == "FeatureCollection":
        geometry = unary_union([shape(feature["geometry"]) for feature in doc["features"]])
    elif doc.get("type") == "Feature":
        geometry = shape(doc["geometry"])
    else:
        geometry = shape(doc)
    geometry = make_valid(geometry)
    if geometry.is_empty or geometry.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError("La copertura deve essere un poligono GeoJSON non vuoto")
    return geometry


def polygons(geometry):
    """Visita ricorsivamente una geometria Shapely ed emette soltanto le sue componenti poligonali."""
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygons(part)


def build_domain(connection, coverage, zoom):
    """Indicizza la copertura come quadtree, conservando i poligoni solo nelle tile di bordo."""
    from shapely.geometry import box
    counts = Counter()

    def visit(tile, parent):
        """Suddivide una cella finche e interamente coperta oppure raggiunge lo zoom dei chunk."""
        south, west, north, east = dataset_tile_bounds(tile)
        rectangle = box(west, south, east, north)
        clipped = parent.intersection(rectangle)
        if clipped.is_empty or clipped.area == 0:
            return
        if clipped.covers(rectangle):
            connection.execute("INSERT INTO domain VALUES (?,?,?,NULL)", tile)
            counts["full"] += 1
        elif tile[0] == zoom:
            rings = [[list(poly.exterior.coords)[:-1],
                      *[list(r.coords)[:-1] for r in poly.interiors]]
                     for poly in polygons(clipped) if poly.area > 0]
            connection.execute("INSERT INTO domain VALUES (?,?,?,?)", (*tile, zlib.compress(
                json.dumps(rings, separators=(",", ":")).encode(), 9)))
            counts["partial"] += 1
        else:
            z, x, y = tile
            for dx in (0, 1):
                for dy in (0, 1):
                    visit((z + 1, x * 2 + dx, y * 2 + dy), clipped)

    visit((0, 0, 0), coverage)
    connection.commit()
    return dict(counts)


class FeatureWriter:
    def __init__(self, connection, zoom=16, simplify=0.15):
        """Prepara scrittore SQLite e cache limitata degli attributi condivisi."""
        self.connection, self.zoom, self.simplify = connection, zoom, simplify
        self.styles = MemoryCache(8192)
        self.counts = Counter()
        self.skipped = 0
        self.written = 0

    def add_raw(self, raw, *, prefix=None, lines_only=False):
        """Adatta un oggetto OSM al parser comune, conserva i cortili e semplifica la topologia."""
        from shapely import make_valid
        from shapely.geometry import Polygon, LineString
        geometry = raw.get("geometry") or next(
            (m.get("geometry") for m in raw.get("members", []) if m.get("geometry")), None,
        )
        first = geometry[0] if geometry else raw
        if "lat" not in first or "lon" not in first:
            self.skipped += 1
            return
        _, x, y = tile_at(first["lat"], first["lon"], self.zoom)
        bounds = tile_bounds((self.zoom, x, y))
        projector = Projector(*bounds)
        layers = parse_chunk({"elements": [raw]}, bounds)
        for layer, features in layers.items():
            for feature in features:
                if layer=="coastlines":
                    # Le ways condividono nodi E7: non arrotondare separatamente
                    # gli estremi in riferimenti metrici diversi, altrimenti si aprono buchi.
                    from .coast import GeographicCoordinates
                    paths=[[(p["lon"],p["lat"]) for p in geometry]]
                    self.store(layer,feature,"line",paths,GeographicCoordinates())
                    continue
                if lines_only and "outer" in feature:
                    continue
                if prefix:
                    feature["id"] = prefix + feature["id"][1:]
                if "outer" in feature:
                    poly = make_valid(Polygon(feature["outer"], feature.get("holes", [])))
                    tolerance = 0 if feature.get("landmark") else self.simplify
                    if tolerance:
                        poly = poly.simplify(tolerance, preserve_topology=True)
                    parts = list(polygons(poly))
                    if not parts:
                        self.skipped += 1
                    for index, part in enumerate(parts):
                        entry = dict(feature)
                        if len(parts) > 1:
                            entry["id"] += f".part{index}"
                        paths = [list(part.exterior.coords)[:-1],
                                 *[list(r.coords)[:-1] for r in part.interiors]]
                        self.store(layer, entry, "polygon", paths, projector)
                elif "points" in feature:
                    line = LineString(feature["points"])
                    if self.simplify:
                        line = line.simplify(self.simplify, preserve_topology=True)
                    self.store(layer, feature, "line", [list(line.coords)], projector)
                else:
                    self.store(layer, feature, "point", [[feature["point"]]], projector)

    def store(self, layer, feature, kind, paths, projector):
        """Condivide gli attributi ripetuti e salva una geometria canonica con il suo ingombro geografico."""
        geographic = []
        for path in paths:
            converted = []
            for x, y in path:
                lat, lon = projector.to_latlon(x, y)
                converted.append((round(lon * SCALE) / SCALE, round(lat * SCALE) / SCALE))
            geographic.append(converted)
        if not geographic or not geographic[0]:
            self.skipped += 1
            return
        props = {k: v for k, v in feature.items()
                 if k not in ("id", "outer", "holes", "points", "point", "owned", "area") and v is not None}
        payload = zlib.compress(json.dumps(props, sort_keys=True, separators=(",", ":"),
                                          ensure_ascii=False, allow_nan=False).encode(), 9)
        sid = self.styles.get(payload)
        if sid is None:
            self.connection.execute("INSERT OR IGNORE INTO styles(payload) VALUES (?)", (payload,))
            sid = self.connection.execute("SELECT sid FROM styles WHERE payload=?", (payload,)).fetchone()[0]
            self.styles[payload] = sid
            self.styles.trim()
        else:
            self.styles.move_to_end(payload)
        cursor = self.connection.execute(
            "INSERT INTO features(layer,osm_id,sid,kind,geometry) VALUES (?,?,?,?,?) "
            "ON CONFLICT(layer,osm_id) DO UPDATE SET sid=excluded.sid,kind=excluded.kind,geometry=excluded.geometry RETURNING fid",
            (LAYERS.index(layer), feature["id"], sid,
             {"point": 0, "line": 1, "polygon": 2}[kind], encode_paths(geographic)),
        )
        fid = cursor.fetchone()[0]
        cursor.close()
        xs, ys = zip(*(p for path in geographic for p in path))
        self.connection.execute("INSERT OR REPLACE INTO spatial VALUES (?,?,?,?,?)",
                                (fid, min(xs), max(xs), min(ys), max(ys)))
        self.counts[layer] += 1
        self.written += 1
        if self.written % 10000 == 0:
            self.connection.commit()


def build_dataset(source, coverage_path, output, *, name, zoom=16, simplify=0.15):
    """Converte l'estratto locale in un archivio con geometrie compresse e indice spaziale, pubblicato atomicamente."""
    try:
        import osmium
        import shapely
    except ImportError as error:
        raise RuntimeError("Installa le dipendenze: python -m pip install -r requirements.txt") from error
    source, output = Path(source).resolve(), Path(output).resolve()
    if not source.is_file():
        raise ValueError(f"File OSM non trovato: {source}")
    if not 0 <= simplify <= 2:
        raise ValueError("La semplificazione deve essere tra 0 e 2 metri")
    output.parent.mkdir(parents=True, exist_ok=True)
    coverage = load_coverage(coverage_path)
    temporary = output.with_suffix(".building")
    temporary.unlink(missing_ok=True)
    connection = sqlite3.connect(temporary)
    connection.executescript("""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=FILE;
        PRAGMA cache_size=-65536;
        CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE styles(sid INTEGER PRIMARY KEY,payload BLOB NOT NULL UNIQUE);
        CREATE TABLE features(fid INTEGER PRIMARY KEY,layer INTEGER NOT NULL,osm_id TEXT NOT NULL,
            sid INTEGER NOT NULL,kind INTEGER NOT NULL,geometry BLOB NOT NULL,UNIQUE(layer,osm_id));
        CREATE VIRTUAL TABLE spatial USING rtree(fid,minx,maxx,miny,maxy);
        CREATE TABLE domain(z INTEGER,x INTEGER,y INTEGER,shape BLOB,PRIMARY KEY(z,x,y)) WITHOUT ROWID;
    """)
    print("Indicizzazione della copertura geografica...", flush=True)
    try:
        domain_stats = build_domain(connection, coverage, zoom)
        writer = FeatureWriter(connection, zoom, simplify)
        started = last_report = time.monotonic()
        print("Ricostruzione delle geometrie dell'estratto locale...", flush=True)
        processor = (osmium.FileProcessor(str(source))
                     .with_locations("flex_mem")
                     .with_areas(osmium.filter.KeyFilter(*KEYS))
                     .with_filter(osmium.filter.KeyFilter(*KEYS)))
        try:
            for obj in processor:
                tags = dict(obj.tags)
                try:
                    if obj.is_node():
                        if tags.get("place") != "square" and not (
                            keep_landmark(tags) or tags.get("amenity")=="bench" or tags.get("highway")=="street_lamp"
                            or tags.get("barrier") in ("entrance","gate","lift_gate","swing_gate","kissing_gate","cycle_barrier")
                        ):
                            continue
                        if obj.location.valid():
                            writer.add_raw({"type": "node", "id": obj.id, "tags": tags,
                                            "lat": obj.lat, "lon": obj.lon})
                    elif obj.is_way():
                        line_needed = ("highway" in tags or "railway" in tags or "waterway" in tags
                                       or "barrier" in tags or tags.get("natural") in ("cliff","coastline") or tags.get("man_made")=="embankment")
                        if not line_needed and (obj.is_closed() or not is_landmark(tags)):
                            continue  # I poligoni vengono elaborati una sola volta come Area.
                        if any(not n.location.valid() for n in obj.nodes):
                            writer.skipped += 1
                            continue
                        geometry = [{"lat": n.lat, "lon": n.lon} for n in obj.nodes]
                        writer.add_raw({"type": "way", "id": obj.id, "tags": tags, "geometry": geometry},
                                       lines_only=True)
                    elif obj.is_area():
                        members = []
                        for outer in obj.outer_rings():
                            for role, ring in [("outer", outer), *[("inner", r) for r in obj.inner_rings(outer)]]:
                                members.append({"type": "way", "role": role,
                                                "geometry": [{"lat": n.lat, "lon": n.lon} for n in ring]})
                        writer.add_raw({"type": "relation", "id": obj.orig_id(), "tags": tags, "members": members},
                                       prefix="w" if obj.from_way() else "r")
                except (osmium.InvalidLocationError, ValueError, shapely.errors.GEOSException):
                    writer.skipped += 1
                now = time.monotonic()
                if now - last_report > 5:
                    print(f"  {writer.written:,} elementi elaborati; {now - started:.0f} s", flush=True)
                    last_report = now
        finally:
            if processor.node_location_storage is not None:
                processor.node_location_storage.clear()
                processor.with_locations(None)
            del processor
            gc.collect()
        from .coast import write_coastal_water
        sea_regions=write_coastal_water(writer,coverage)
        counts = {LAYERS[layer]: count for layer, count in connection.execute("SELECT layer,count(*) FROM features GROUP BY layer")}
        metadata = {
            "sea_regions":sea_regions,
            "format": FORMAT_VERSION, "feature_schema":FEATURE_SCHEMA, "complete": True, "id": uuid4().hex,
            "name": name, "zoom": zoom, "created_utc": datetime.now(timezone.utc).isoformat(),
            "source": source.name, "source_bytes": source.stat().st_size,
            "simplify_m": simplify, "counts": counts, "skipped": writer.skipped,
            "domain": domain_stats, "attribution": "© OpenStreetMap contributors, ODbL",
            "layers": list(LAYERS), "geometry_encoding": "e7-delta-varint-zlib",
        }
        connection.executemany("INSERT INTO metadata VALUES (?,?)",
                               [(k, json.dumps(v, ensure_ascii=False)) for k, v in metadata.items()])
        connection.commit()
        print("Compattazione dell'archivio...", flush=True)
        connection.execute("VACUUM")
        connection.close()
        temporary.replace(output)
        print(f"Dataset pronto: {output}\nDimensione: {output.stat().st_size / 1024**2:.1f} MiB\nElementi: {counts}", flush=True)
        if writer.skipped:
            print(f"Oggetti con geometrie incomplete o non valide ignorati: {writer.skipped}", flush=True)
        return metadata
    except BaseException:
        connection.close()
        raise

