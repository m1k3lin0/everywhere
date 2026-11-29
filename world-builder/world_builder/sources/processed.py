"""Archivio SQLite read-only: geometrie canoniche, stili condivisi, indice RTree."""

from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import sqlite3
import zlib
import re

from data_store.codec import decode_paths, in_polygon
from world_builder.geo import GeoFrame, tile_at, tile_bounds

FORMAT_VERSION = 1
LAYERS = ("buildings", "roads", "railways", "squares", "water", "waterways", "green", "landmarks", "building_parts", "street_objects", "barriers", "openings", "coastlines")


class Dataset:
    offline_only = True

    def __init__(self, path):
        """Verifica versione e completezza del settore SQLite prima di consentire letture."""
        self.path = Path(path).resolve()
        if not self.path.is_file():
            raise ValueError(f"Dataset non trovato: {self.path}. Preparalo con world-builder/manage.py")
        try:
            with closing(self.connect()) as connection:
                self.metadata = {k: json.loads(v) for k, v in connection.execute("SELECT key,value FROM metadata")}
        except (sqlite3.Error, ValueError) as error:
            raise ValueError("Archivio offline illeggibile: usa un dataset preparato, non il PBF grezzo") from error
        if (self.metadata.get("format") != FORMAT_VERSION or not self.metadata.get("complete")
                or any(key not in self.metadata for key in ("id", "zoom", "name"))):
            raise ValueError("Dataset incompleto o formato non supportato: rigenera l'archivio")
        self.id = self.metadata["id"]
        self.zoom = self.metadata["zoom"]
        self.feature_schema = self.metadata.get("feature_schema",1)
        if not isinstance(self.id, str) or not re.fullmatch(r"[0-9a-f]{32}", self.id):
            raise ValueError("Identificativo del dataset non valido")
        if self.zoom != 16:
            raise ValueError("Questo client richiede un dataset a zoom 16")

    def connect(self):
        """Apre il settore SQLite in sola lettura e senza modificare file o metadati."""
        return sqlite3.connect(self.path.as_uri() + "?mode=ro&immutable=1", uri=True)

    @lru_cache(maxsize=512)
    def domain(self, tile):
        """Restituisce i poligoni di copertura della tile, compresi eventuali buchi."""
        z, x, y = tile
        if z != self.zoom:
            return ()
        with closing(self.connect()) as connection:
            for level in range(z, -1, -1):
                row = connection.execute(
                    "SELECT shape FROM domain WHERE z=? AND x=? AND y=?",
                    (level, x >> (z - level), y >> (z - level)),
                ).fetchone()
                if row is None:
                    continue
                if row[0] is None:
                    south, west, north, east = tile_bounds(tile)
                    ring = ((west, south), (east, south), (east, north), (west, north))
                    return ((ring,),)
                # Una riga per ogni componente del multipoligono.
                components = json.loads(zlib.decompress(row[0]))
                return tuple(tuple(tuple(tuple(p) for p in ring) for ring in polygon) for polygon in components)
        return ()

    def contains(self, lat, lon):
        """Verifica che il punto geografico appartenga alla copertura reale del dataset."""
        return any(in_polygon((lon, lat), polygon) for polygon in self.domain(tile_at(lat, lon, self.zoom)))

    def available(self, tile):
        """Indica se la tile interseca la copertura e puo essere generata localmente."""
        return bool(self.domain(tuple(tile)))

    def get_chunk(self, tile):
        """Carica o genera i livelli di una tile e li restituisce nel suo riferimento in metri."""
        tile = tuple(tile)
        domain = self.domain(tile)
        if not domain:
            raise ValueError("Chunk fuori dalla copertura del dataset locale")
        frame = GeoFrame.for_tile(tile)
        south, west, north, east = tile_bounds(tile)
        output = {
            "feature_schema":self.metadata.get("feature_schema",1),
            "z": tile[0], "x": tile[1], "y": tile[2],
            "origin": {"lat": frame.lat, "lon": frame.lon},
            "projection": {"kx": frame.kx, "ky": frame.ky},
            "size_m": [(east - west) * frame.kx, (north - south) * frame.ky],
            "domain": [{"outer": polygon[0], "holes": polygon[1:]} for polygon in domain],
            "attribution": "© OpenStreetMap contributors, ODbL",
            **{layer: [] for layer in LAYERS},
        }
        with closing(self.connect()) as connection:
            rows = connection.execute(
                "SELECT f.layer,f.osm_id,s.payload,f.kind,f.geometry FROM spatial r "
                "JOIN features f ON f.fid=r.fid JOIN styles s ON s.sid=f.sid "
                "WHERE r.minx<=? AND r.maxx>=? AND r.miny<=? AND r.maxy>=? ORDER BY f.fid",
                (east, west, north, south),
            )
            styles = {}
            for layer, osm_id, payload, kind, geometry in rows:
                if isinstance(layer, int):
                    layer = LAYERS[layer]
                if isinstance(kind, int):
                    kind = ("point", "line", "polygon")[kind]
                props = styles.get(payload)
                if props is None:
                    props = styles[payload] = json.loads(zlib.decompress(payload))
                paths = decode_paths(geometry)
                local = [[frame.project(lat, lon) for lon, lat in path] for path in paths]
                feature = {"id": osm_id, **props}
                if kind == "polygon":
                    feature.update(outer=local[0], holes=local[1:])
                    cx = sum(p[0] for p in paths[0]) / len(paths[0])
                    cy = sum(p[1] for p in paths[0]) / len(paths[0])
                    feature["owned"] = tile_at(cy, cx, self.zoom) == tile
                elif kind == "line":
                    feature["points"] = local[0]
                else:
                    feature["point"] = local[0][0]
                output[layer].append(feature)
        return output
