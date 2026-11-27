"""PBF locale come sorgente; soltanto i settori visitati vengono convertiti."""

from data_store.memory import MemoryCache
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import tempfile

from world_builder.geo import tile_bounds
from world_builder.sources.processed import Dataset
from world_builder.osm.tags import FEATURE_SCHEMA

from data_store.paths import SECTOR_CACHE, WORLD_WORKER
RECIPE = 1


def register_pbf(source, coverage, output, *, name):
    """Registra percorso e copertura del PBF senza convertire le geometrie del paese."""
    source, coverage, output = map(lambda p: Path(p).resolve(), (source, coverage, output))
    if not source.is_file() or not coverage.is_file():
        raise ValueError("Servono il PBF locale e il GeoJSON della copertura")
    if not str(source).lower().endswith(".pbf"):
        raise ValueError("La sorgente deve essere un file .osm.pbf")
    stat = source.stat()
    document = {"format": "local-pbf", "recipe": RECIPE, "name": name,
                "source": os.path.relpath(source,output.parent), "source_bytes": stat.st_size,
                "source_mtime_ns": stat.st_mtime_ns,
                "coverage": json.loads(coverage.read_text(encoding="utf-8"))}
    document["id"] = sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()[:32]
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    temporary.replace(output)
    return output


class LazyDataset:
    offline_only = True
    zoom = 16
    feature_schema = FEATURE_SCHEMA

    def __init__(self, path, *, cache_root=None, max_bytes=512 * 1024**2, max_days=30):
        """Valida descrittore e sorgente, carica la copertura e prepara la cache dei settori."""
        from shapely.geometry import shape
        from shapely.ops import unary_union
        self.path = Path(path).resolve()
        self.metadata = json.loads(self.path.read_text(encoding="utf-8"))
        if self.metadata.get("format") != "local-pbf" or self.metadata.get("recipe") != RECIPE:
            raise ValueError("Descrittore PBF non supportato: ripeti prepare")
        self.source = (self.path.parent / self.metadata["source"]).resolve()
        stat = self.source.stat()
        if (stat.st_size, stat.st_mtime_ns) != (self.metadata["source_bytes"], self.metadata["source_mtime_ns"]):
            raise ValueError("Il PBF e cambiato: ripeti prepare per aggiornare la cache")
        document = self.metadata["coverage"]
        if document.get("type") == "FeatureCollection":
            self.coverage = unary_union([shape(f["geometry"]) for f in document["features"]])
        else:
            self.coverage = shape(document.get("geometry", document))
        if self.coverage.is_empty or self.coverage.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError("Copertura geografica non valida")
        self.id = self.metadata["id"]
        if len(self.id) != 32 or any(c not in "0123456789abcdef" for c in self.id):
            raise ValueError("Identificativo PBF non valido")
        self.cache_root = Path(cache_root or SECTOR_CACHE).resolve()
        self.root = self.cache_root / self.id
        self.max_bytes, self.max_days = max_bytes, max_days
        if max_bytes <= 0 or max_days <= 0:
            raise ValueError("Quota e scadenza devono essere positive")
        self.lock = threading.Lock()
        self.child = None
        self.closed = False
        self.masks = MemoryCache(512)
        self.prune()

    def contains(self, lat, lon):
        """Verifica che il punto geografico appartenga alla copertura reale del dataset."""
        from shapely.geometry import Point
        from world_builder.geo import tile_at
        tile_at(lat, lon)  # Validazione anche dei valori non finiti.
        return self.coverage.covers(Point(lon, lat))

    def domain(self, tile):
        """Restituisce i poligoni di copertura della tile, compresi eventuali buchi."""
        from shapely.geometry import box, mapping
        tile = tuple(tile)
        if tile[0] != 16:
            return ()
        if tile not in self.masks:
            s, w, n, e = tile_bounds(tile)
            clipped = self.coverage.intersection(box(w, s, e, n))
            parts = [clipped] if clipped.geom_type == "Polygon" else getattr(clipped, "geoms", ())
            self.masks[tile] = tuple(mapping(p)["coordinates"] for p in parts
                                     if p.geom_type == "Polygon" and p.area > 0)
            self.masks.trim()
        return self.masks[tile]

    def available(self, tile):
        """Indica se la tile interseca la copertura e puo essere generata localmente."""
        return bool(self.domain(tuple(tile)))

    def prune(self, protected=None):
        """Elimina dati derivati scaduti o meno recenti finche la cache rispetta la quota, senza toccare i sorgenti."""
        files = [(p.stat().st_mtime, p, p.stat().st_size) for p in self.cache_root.glob("*/12-*-*.sqlite")
                 if p.resolve().is_relative_to(self.cache_root)
                 and len(p.parent.name) == 32
                 and all(c in "0123456789abcdef" for c in p.parent.name)]
        total = sum(size for _, _, size in files)
        for stamp, path, size in sorted(files):
            if path == protected:
                continue
            if total <= self.max_bytes and stamp >= time.time() - self.max_days * 86400:
                continue
            path.unlink(missing_ok=True)
            total -= size
        return total

    def get_chunk(self, tile):
        """Carica o genera i livelli di una tile e li restituisce nel suo riferimento in metri."""
        tile = tuple(tile)
        if not self.available(tile):
            raise ValueError("Chunk fuori dalla copertura del PBF locale")
        sector = (12, tile[1] >> 4, tile[2] >> 4)
        path = self.root / f"12-{sector[1]}-{sector[2]}.sqlite"
        rebuild = not path.exists()
        if not rebuild:
            try:
                rebuild = Dataset(path).metadata.get("feature_schema",1) < self.feature_schema
            except (OSError,ValueError):
                rebuild = True
            if rebuild:
                print(f"[settore] aggiorno tag e parti OSM: {path.name} (solo PBF locale)",flush=True)
        if rebuild:
            self.root.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="sector-job-", dir=self.root) as work:
                work = Path(work).resolve()
                if not work.is_relative_to(self.root):
                    raise ValueError("Percorso temporaneo non valido")
                staging = work / "sector.sqlite"
                command = [sys.executable, "-X", "utf8", str(WORLD_WORKER),
                           "--manifest", str(self.path), "--output", str(staging),
                           "--x", str(sector[1]), "--y", str(sector[2])]
                with self.lock:
                    if self.closed:
                        raise RuntimeError("Generazione locale annullata")
                    self.child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                  text=True, encoding="utf-8", errors="replace",
                                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    child = self.child
                tail = []
                try:
                    for line in child.stdout:
                        print(line, end="", flush=True)
                        tail = (tail + [line.strip()])[-5:]
                    if child.wait():
                        raise RuntimeError("Generazione settore fallita: " + " / ".join(tail))
                    staging.replace(path)
                finally:
                    if child.poll() is None:
                        child.terminate()
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            child.kill()
                            child.wait()
                    child.stdout.close()
                    with self.lock:
                        self.child = None
        if self.closed:
            raise RuntimeError("Generazione locale annullata")
        try:
            chunk = Dataset(path).get_chunk(tile)
        except (OSError, ValueError):
            path.unlink(missing_ok=True)
            raise
        path.touch()
        # Il settore corrente puo superare la quota mentre e in uso; dopo la lettura
        # viene eliminato se non entra nella cache. Il PBF resta sempre intatto.
        self.prune(protected=path)
        if path.stat().st_size > self.max_bytes:
            path.unlink()
        return chunk

    def close(self):
        """Rilascia le risorse possedute dal componente e annulla eventuali lavori attivi."""
        with self.lock:
            self.closed = True
            if self.child is not None and self.child.poll() is None:
                self.child.terminate()


def open_dataset(path, **kwargs):
    """Seleziona l'adattatore per descrittori PBF o per archivi locali gia elaborati."""
    return LazyDataset(path, **kwargs) if Path(path).suffix == ".json" else Dataset(path)
