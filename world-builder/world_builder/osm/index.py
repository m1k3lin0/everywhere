"""Indice persistente di blocchi e riferimenti; le geometrie restano nel PBF.

Non contiene coordinate per ogni nodo, tag o modelli del gioco. Le associazioni
per intervalli di ID sono conservative: il lettore verifica poi gli ID esatti.
"""

from bisect import bisect_right
from data_store.memory import MemoryCache
from itertools import accumulate
import json
import io
from pathlib import Path
import sqlite3
import time

import numpy as np

from world_builder.osm.blocks import MESSAGES, read_frame
from world_builder.osm.tags import PBF_KEYS,RELATION_SCHEMA

VERSION = 1
ZOOM = 12
SHIFT = 12  # Una voce inversa per gruppo di 4096 ID, non per riferimento.
KEYS = {key.encode() for key in PBF_KEYS}


def index_path(source):
    """Deriva il percorso del sidecar persistente che indicizza il PBF originale."""
    return Path(str(Path(source).resolve()) + ".windex.sqlite")


def signature(source):
    """Identifica il file per percorso, dimensione e data di modifica senza rileggerlo interamente."""
    source = Path(source).resolve()
    stat = source.stat()
    return {"path": str(source), "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def cells(lons, lats):
    """Associa vettorialmente le coordinate dei nodi alle celle geografiche dell'indice."""
    scale = 1 << ZOOM
    lat = np.deg2rad(np.clip(lats, -85.05112878, 85.05112878))
    x = np.clip(np.floor((lons + 180) / 360 * scale), 0, scale - 1).astype(np.int64)
    y = np.clip(np.floor((1 - np.arcsinh(np.tan(lat)) / np.pi) / 2 * scale), 0, scale - 1).astype(np.int64)
    return np.unique(y * scale + x)


def node_columns(group, block):
    """Decodifica vettoriale di nodi densi e semplici: ID, lon, lat."""
    if group.HasField("dense") and len(group.dense.id):
        dense = group.dense
        if len(dense.id) != len(dense.lat) or len(dense.id) != len(dense.lon):
            raise ValueError("PBF: coordinate dense incomplete")
        ids = np.cumsum(np.asarray(dense.id, dtype=np.int64))
        lat = np.cumsum(np.asarray(dense.lat, dtype=np.int64))
        lon = np.cumsum(np.asarray(dense.lon, dtype=np.int64))
        yield (ids, (lon * block.granularity + block.lon_offset) * 1e-9,
               (lat * block.granularity + block.lat_offset) * 1e-9)
    if group.nodes:
        ids = np.array([n.id for n in group.nodes], dtype=np.int64)
        lat = np.array([n.lat for n in group.nodes], dtype=np.int64)
        lon = np.array([n.lon for n in group.nodes], dtype=np.int64)
        yield (ids, (lon * block.granularity + block.lon_offset) * 1e-9,
               (lat * block.granularity + block.lat_offset) * 1e-9)


def build_index(source, output=None, *, force=False):
    """Una sola lettura sequenziale, pubblicazione atomica solo a completamento."""
    source = Path(source).resolve()
    output = Path(output or index_path(source)).resolve()
    if output == source:
        raise ValueError("L'indice non puo sostituire il PBF")
    if output.exists() and not force:
        with PbfIndex(source, output) as index:
            print(f"[indice pronto] {output} ({output.stat().st_size / 1024**2:.1f} MiB)", flush=True)
            return index.metadata
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.with_suffix(".building")
    staging.unlink(missing_ok=True)
    initial = signature(source)
    connection = sqlite3.connect(staging)
    start = report = time.monotonic()
    counts = {"nodes": 0, "ways": 0, "relations": 0, "blocks": 0}
    try:
        connection.executescript("""
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            PRAGMA cache_size=-65536;
            PRAGMA temp_store=FILE;
            CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE header(data BLOB NOT NULL);
            CREATE TABLE blocks(bid INTEGER PRIMARY KEY,offset INTEGER,size INTEGER);
            CREATE TABLE ranges(kind INTEGER,lo INTEGER,hi INTEGER,bid INTEGER,
                                PRIMARY KEY(kind,lo,bid)) WITHOUT ROWID;
            CREATE TABLE cells(cell INTEGER,bid INTEGER,PRIMARY KEY(cell,bid)) WITHOUT ROWID;
            CREATE TABLE refs(kind INTEGER,bucket INTEGER,bid INTEGER,
                              PRIMARY KEY(kind,bucket,bid)) WITHOUT ROWID;
        """)
        print("[indice] lettura sequenziale del PBF; nessuna geometria viene generata...", flush=True)
        with source.open("rb") as stream:
            first = read_frame(stream)
            if not first or first[0] != "OSMHeader":
                raise ValueError("Sorgente non PBF: manca OSMHeader")
            header = MESSAGES["HeaderBlock"].FromString(first[2])
            if b"HistoricalInformation" in header.required_features:
                raise ValueError("Usa un estratto corrente, non un PBF storico con piu versioni")
            connection.execute("INSERT INTO header VALUES (?)", (first[1],))
            while True:
                offset = stream.tell()
                frame = read_frame(stream)
                if frame is None:
                    break
                kind, raw, payload = frame
                if kind != "OSMData":
                    continue
                block = MESSAGES["PrimitiveBlock"].FromString(payload)
                counts["blocks"] += 1
                bid = counts["blocks"]
                connection.execute("INSERT INTO blocks VALUES (?,?,?)", (bid, offset, len(raw)))
                ids = [[], [], []]
                spatial = set()
                references = [set(), set(), set()]
                for group in block.primitivegroup:
                    for node_ids, lons, lats in node_columns(group, block):
                        ids[0].extend((int(node_ids.min()), int(node_ids.max())))
                        counts["nodes"] += len(node_ids)
                        spatial.update(map(int, cells(lons, lats)))
                    # Solo ID e riferimenti: niente tag, geometrie o classificazione.
                    for way in group.ways:
                        ids[1].append(way.id)
                        references[0].update(ref >> SHIFT for ref in accumulate(way.refs))
                    counts["ways"] += len(group.ways)
                    for relation in group.relations:
                        ids[2].append(relation.id)
                        if len(relation.memids) != len(relation.types):
                            raise ValueError("PBF: membri di relazione incompleti")
                        geometric = any(block.stringtable.s[key] == b"type" and block.stringtable.s[value] == b"multipolygon"
                                        for key,value in zip(relation.keys,relation.vals))
                        if not geometric or not any(block.stringtable.s[key] in KEYS for key in relation.keys):
                            continue
                        for ref, ref_type in zip(accumulate(relation.memids), relation.types):
                            if ref_type in (0, 1):
                                references[ref_type + 1].add(ref >> SHIFT)
                    counts["relations"] += len(group.relations)
                for entity, values in enumerate(ids):
                    if values:
                        if min(values) <= 0:
                            raise ValueError("L'indice richiede ID OSM positivi")
                        connection.execute("INSERT INTO ranges VALUES (?,?,?,?)",
                                           (entity, min(values), max(values), bid))
                connection.executemany("INSERT INTO cells VALUES (?,?)", ((cell, bid) for cell in sorted(spatial)))
                for ref_kind, buckets in enumerate(references):
                    connection.executemany("INSERT INTO refs VALUES (?,?,?)",
                                           ((ref_kind, bucket, bid) for bucket in sorted(buckets)))
                if bid % 100 == 0:
                    connection.commit()
                now = time.monotonic()
                if now - report > 5:
                    percent = stream.tell() / initial["bytes"] * 100
                    print(f"[indice] {percent:.1f}% | {bid:,} blocchi | {now - start:.0f} s | "
                          f"{staging.stat().st_size / 1024**2:.1f} MiB", flush=True)
                    report = now
        if signature(source) != initial:
            raise ValueError("Il PBF e cambiato durante l'indicizzazione")
        metadata = {"version": VERSION, "relation_schema":RELATION_SCHEMA, "source": initial, "zoom": ZOOM, "shift": SHIFT,
                    "complete": True, "counts": counts, "seconds": round(time.monotonic() - start, 2)}
        connection.executemany("INSERT INTO metadata VALUES (?,?)",
                               [(key, json.dumps(value)) for key, value in metadata.items()])
        connection.commit()
        connection.close()
        staging.replace(output)
        print(f"[indice pronto] {output}\nDimensione: {output.stat().st_size / 1024**2:.1f} MiB; "
              f"tempo: {metadata['seconds']:.1f} s", flush=True)
        return metadata
    except BaseException:
        connection.close()
        staging.unlink(missing_ok=True)
        raise


class PbfIndex:
    """Ricerche conservative nel sidecar; letture seek soltanto dei blocchi candidati."""

    def __init__(self, source, path=None):
        """Valida l'indice e apre PBF e database in sola lettura con una piccola cache di blocchi."""
        self.source = Path(source).resolve()
        self.path = Path(path or index_path(source)).resolve()
        self.connection = self.stream = None
        try:
            self.connection = sqlite3.connect(self.path.as_uri() + "?mode=ro&immutable=1", uri=True)
            self.metadata = {key: json.loads(value) for key, value in
                             self.connection.execute("SELECT key,value FROM metadata")}
            recorded = self.metadata.get("source", {})
            current = signature(self.source)
            # Rinominare la cartella non cambia i blocchi del PBF: conserva
            # l'indice se nome del file, dimensione e data restano identici.
            same_source = all(recorded.get(key) == current[key] for key in ("bytes", "mtime_ns"))
            same_source = same_source and Path(recorded.get("path", "")).name == self.source.name
            if (not self.metadata.get("complete") or self.metadata.get("version") != VERSION
                    or not same_source):
                raise ValueError("Indice PBF obsoleto o incompleto: ricrealo con index --force")
            self.header = self.connection.execute("SELECT data FROM header").fetchone()[0]
            self.ranges = [list(self.connection.execute(
                "SELECT lo,hi,bid FROM ranges WHERE kind=? ORDER BY lo", (kind,))) for kind in range(3)]
            self.starts = [[row[0] for row in rows] for rows in self.ranges]
            self.disjoint = [all(a[1] < b[0] for a, b in zip(rows, rows[1:])) for rows in self.ranges]
            self.stream = self.source.open("rb")
            self.cache = MemoryCache(32)
            self.read_blocks = set()
            self.bytes_read = 0
            self.last_report = time.monotonic()
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        """Permette l'uso con with, mantenendo aperto il lettore per una sola operazione."""
        return self

    def __exit__(self, *args):
        """Chiude file e database anche quando l'operazione termina con un errore."""
        self.close()

    def close(self):
        """Rilascia le risorse possedute dal componente e annulla eventuali lavori attivi."""
        if self.stream is not None:
            self.stream.close()
        if self.connection is not None:
            self.connection.close()

    def spatial_blocks(self, bbox):
        """Trova i blocchi che contengono nodi nelle celle intersecate dal rettangolo richiesto."""
        from world_builder.geo import tile_at
        south, west, north, east = bbox
        _, x0, y0 = tile_at(north, west, ZOOM)
        _, x1, y1 = tile_at(south, east, ZOOM)
        result = set()
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                result.update(row[0] for row in self.connection.execute(
                    "SELECT bid FROM cells WHERE cell=?", (y * (1 << ZOOM) + x,)))
        return result

    def reference_blocks(self, kind, object_ids):
        """Trova blocchi candidati di ways o relazioni usando gruppi di ID referenziati."""
        buckets = sorted({value >> SHIFT for value in object_ids})
        result = set()
        for start in range(0, len(buckets), 500):
            batch = buckets[start:start + 500]
            placeholders = ",".join("?" for _ in batch)
            result.update(row[0] for row in self.connection.execute(
                f"SELECT bid FROM refs WHERE kind=? AND bucket IN ({placeholders})", [kind, *batch]))
        return result

    def nodes_in_bbox(self, bbox):
        """Decodifica soltanto i blocchi candidati e seleziona i nodi del rettangolo con NumPy."""
        from world_builder.osm.blocks import read_frame as decode_frame
        south, west, north, east = bbox
        chosen = set()
        for bid in sorted(self.spatial_blocks(bbox)):
            frame = decode_frame(io.BytesIO(self.frame(bid)))
            block = MESSAGES["PrimitiveBlock"].FromString(frame[2])
            for group in block.primitivegroup:
                for ids, lons, lats in node_columns(group, block):
                    mask = (lons >= west) & (lons <= east) & (lats >= south) & (lats <= north)
                    chosen.update(map(int, ids[mask]))
        return chosen

    def object_blocks(self, kind, object_ids):
        """Trova i blocchi degli ID richiesti, verificando anche intervalli sovrapposti."""
        result = set()
        rows, starts = self.ranges[kind], self.starts[kind]
        for object_id in object_ids:
            if self.disjoint[kind]:
                position = bisect_right(starts, object_id) - 1
                if position >= 0 and object_id <= rows[position][1]:
                    result.add(rows[position][2])
            else:
                result.update(row[0] for row in self.connection.execute(
                    "SELECT bid FROM ranges WHERE kind=? AND lo<=? AND hi>=?",
                    (kind, object_id, object_id)))
        return result

    def frame(self, bid):
        """Legge un blocco compresso con seek e lo conserva in una piccola cache LRU."""
        raw = self.cache.get(bid)
        if raw is not None:
            self.cache.move_to_end(bid)
            return raw
        offset, size = self.connection.execute("SELECT offset,size FROM blocks WHERE bid=?", (bid,)).fetchone()
        self.stream.seek(offset)
        raw = self.stream.read(size)
        if len(raw) != size:
            raise ValueError("Il PBF e incompleto o e cambiato")
        self.bytes_read += size
        self.read_blocks.add(bid)
        if time.monotonic() - self.last_report > 5:
            print(f"[indice] letti {len(self.read_blocks):,} blocchi candidati, "
                  f"{self.bytes_read / 1024**2:.1f} MiB", flush=True)
            self.last_report = time.monotonic()
        self.cache[bid] = raw
        # Massimo 32 blocchi compressi; nessuna cache nazionale in RAM.
        self.cache.trim()
        return raw

    def objects(self, block_ids, entities, pool, filters=()):
        """Passa gruppi limitati di blocchi a libosmium, applicando filtri nativi prima di arrivare a Python."""
        import osmium
        # Un lettore libosmium per gruppo, non uno per fileblock: il costo di
        # apertura/chiusura dei suoi buffer domina su migliaia di blocchi piccoli.
        parts, size = [self.header], 0
        for bid in sorted(block_ids):
            raw = self.frame(bid)
            parts.append(raw)
            size += len(raw)
            if size >= 8 * 1024**2 or len(parts) >= 65:
                buffer = osmium.io.FileBuffer(b"".join(parts), "pbf")
                processor = osmium.FileProcessor(buffer, entities, thread_pool=pool)
                for filt in filters:
                    processor.with_filter(filt)
                yield from processor
                parts, size = [self.header], 0
        if len(parts) > 1:
            buffer = osmium.io.FileBuffer(b"".join(parts), "pbf")
            processor = osmium.FileProcessor(buffer, entities, thread_pool=pool)
            for filt in filters:
                processor.with_filter(filt)
            yield from processor


def extract_indexed(source, output, bbox, *, path=None):
    """Estratto con riferimenti completi, senza scansioni sequenziali del paese."""
    import osmium
    started = time.monotonic()
    south, west, north, east = bbox
    chosen = [set(), set(), set()]

    def id_filter(kind, ids):
        """Crea un filtro nativo per selezionare soltanto gli ID del tipo OSM richiesto."""
        tracker = osmium.IdTracker()
        add = (tracker.add_node, tracker.add_way, tracker.add_relation)[kind]
        for object_id in ids:
            add(object_id)
        return tracker, tracker.id_filter()

    with PbfIndex(source, path) as index:
        pool = osmium.io.ThreadPool(2)
        chosen[0] = index.nodes_in_bbox(bbox)
        seed_nodes = chosen[0].copy()
        tracker, _ = id_filter(0, seed_nodes)
        candidates = index.reference_blocks(0, seed_nodes)
        # Filtro esatto in C++: i blocchi candidati contengono spesso molte ways
        # estranee. Solo quelle che referenziano i nodi scelti arrivano a Python.
        for way in index.objects(candidates, osmium.osm.WAY, pool, (tracker.contains_filter(),)):
            if any(node.ref in seed_nodes for node in way.nodes):
                chosen[1].add(way.id)
                chosen[0].update(node.ref for node in way.nodes)
        for object_id in chosen[1]:
            tracker.add_way(object_id)
        candidates = index.reference_blocks(1, seed_nodes) | index.reference_blocks(2, chosen[1])
        if index.metadata.get("relation_schema",1) < RELATION_SCHEMA:
            # I vecchi indici non indicizzavano building:part: bastano i blocchi
            # delle relazioni gia localizzati, senza ricostruire l'indice nazionale.
            candidates.update(row[2] for row in index.ranges[2])
        required = [set(), set(), set()]
        for relation in index.objects(candidates, osmium.osm.RELATION, pool, (tracker.contains_filter(),)):
            # Route, reti e siti amministrativi non producono volumi nel builder.
            # Le parti sono associate geometricamente: type=building non serve
            # a trascinare nell'estratto membri remoti o riferimenti non presenti.
            if relation.tags.get("type") != "multipolygon" or not any(tag.k.encode() in KEYS for tag in relation.tags):
                continue
            if any((m.type == "n" and m.ref in seed_nodes) or
                   (m.type == "w" and m.ref in chosen[1]) for m in relation.members):
                chosen[2].add(relation.id)
                for m in relation.members:
                    required[{"n": 0, "w": 1, "r": 2}[m.type]].add(m.ref)
        # Chiusura transitiva delle relazioni, con protezione dai cicli.
        visited = chosen[2].copy()
        pending = required[2] - visited
        while pending:
            found = set()
            pending_tracker, filt = id_filter(2, pending)
            for relation in index.objects(index.object_blocks(2, pending), osmium.osm.RELATION, pool, (filt,)):
                if relation.id not in pending:
                    continue
                found.add(relation.id)
                for m in relation.members:
                    required[{"n": 0, "w": 1, "r": 2}[m.type]].add(m.ref)
            if found != pending:
                raise ValueError("PBF incompleto: mancano relazioni referenziate")
            visited.update(found)
            chosen[2].update(found)
            pending = required[2] - visited
        pending_ways = required[1] - chosen[1]
        found = set()
        pending_tracker, filt = id_filter(1, pending_ways)
        for way in index.objects(index.object_blocks(1, pending_ways), osmium.osm.WAY, pool, (filt,)):
            if way.id in pending_ways:
                found.add(way.id)
                chosen[0].update(n.ref for n in way.nodes)
        if found != pending_ways:
            raise ValueError("PBF incompleto: mancano ways referenziate")
        chosen[1].update(found)
        chosen[0].update(required[0])
        # Solo oggetti selezionati, con ordine nodi -> ways -> relazioni.
        with osmium.SimpleWriter(str(output), thread_pool=pool) as writer:
            for kind, entities in enumerate((osmium.osm.NODE, osmium.osm.WAY, osmium.osm.RELATION)):
                found = set()
                pending_tracker, filt = id_filter(kind, chosen[kind])
                for obj in index.objects(index.object_blocks(kind, chosen[kind]), entities, pool, (filt,)):
                    if obj.id in chosen[kind] and obj.id not in found:
                        writer.add(obj)
                        found.add(obj.id)
                if found != chosen[kind]:
                    raise ValueError("PBF incompleto: mancano oggetti referenziati")
        stats = {"blocks": len(index.read_blocks), "total_blocks": index.metadata["counts"]["blocks"],
                 "bytes_read": index.bytes_read, "source_bytes": index.metadata["source"]["bytes"],
                 "seconds": round(time.monotonic() - started, 2)}
        print(f"[indice] estratto locale: {stats['blocks']}/{stats['total_blocks']} blocchi; "
              f"{stats['bytes_read'] / 1024**2:.1f} MiB letti in {stats['seconds']:.1f} s", flush=True)
        return stats
