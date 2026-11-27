"""Prefetch seriale, LRU RAM e assemblaggio asincrono di snapshot immutabili."""

from data_store.memory import MemoryCache
from concurrent.futures import ThreadPoolExecutor
from time import monotonic

from world_builder.provider import DatasetProvider
from data_store.paths import DEFAULT_DATASET
from world_builder.geo import GeoFrame, neighbors, tile_at
from world_builder.scene import compose_snapshot
from world_builder.contracts import ChunkProvider


def prepare_snapshot(sources, frame):
    """Prepara in background una scena neutrale, senza inizializzare motore grafico o fisica."""
    scene = compose_snapshot(sources, frame)
    return frame, scene


class WorldStream:
    def __init__(self, lat, lon, settings, provider: ChunkProvider | None = None, *, snapshot_builder=prepare_snapshot):
        """Crea i worker seriali, il vicinato iniziale e la memoria LRU dei chunk."""
        self.settings = settings
        self.snapshot_builder = snapshot_builder
        self.provider = provider or DatasetProvider(DEFAULT_DATASET, settings)
        self.io = ThreadPoolExecutor(max_workers=1, thread_name_prefix="world-read")
        self.cpu = ThreadPoolExecutor(max_workers=1, thread_name_prefix="world-prepare")
        self.sources = MemoryCache(settings.max_memory_chunks)
        self.failures = {}
        self.fetch_future = None
        self.snapshot_future = None
        self.ready = None
        self.center = tile_at(lat, lon)
        self.reference = GeoFrame.for_tile(self.center)
        self.snapshot_center = None
        self.wanted = neighbors(self.center, settings.radius)
        self.dirty = False
        self.closed = False
        self.last_error = ""
        self.next_schedule_check = 0.0
        self.downloading = None
        self.cache_stats = getattr(self.provider, "cache_stats", {"bytes": 0, "removed": 0})
        for tile in self.wanted:
            chunk = self.provider.seed(tile)
            if chunk is not None:
                self.sources[tile] = chunk
        self.dirty = bool(self.sources)

    def update(self, lat, lon, velocity=(0, 0)):
        """Rileva i chunk necessari, raccoglie i risultati dei worker e pianifica i caricamenti mancanti."""
        if self.closed:
            return
        center = tile_at(lat, lon)
        if center != self.center:
            self.center = center
            self.wanted = neighbors(center, self.settings.radius)
            self.dirty = True
        now = monotonic()
        self.failures = {tile: until for tile, until in self.failures.items()
                         if tile in self.wanted or until > now}
        if self.fetch_future is not None and self.fetch_future.done():
            tile, future = self.downloading, self.fetch_future
            self.fetch_future = None
            self.downloading = None
            try:
                response = future.result()
                chunk = response["chunk"]
                if (chunk["z"], chunk["x"], chunk["y"]) != tile:
                    raise ValueError("Il provider ha restituito una tile diversa")
                self.sources[tile] = chunk
                self.sources.move_to_end(tile)
                self.cache_stats = response.get("cache", self.cache_stats)
                self.dirty = True
                self.last_error = ""
            except Exception as error:
                self.failures[tile] = now + self.settings.retry_seconds
                self.last_error = str(error)
                print(f"[dataset] {tile}: {error}")
        for tile in self.wanted:
            if tile in self.sources:
                self.sources.move_to_end(tile)
        self.sources.trim(self.wanted)

        if self.snapshot_future is not None and self.snapshot_future.done():
            try:
                result = self.snapshot_future.result()
                if self.snapshot_center == self.center:
                    self.ready = result
                    self.last_error = ""
                else:
                    self.dirty = True
            except Exception as error:
                self.last_error = str(error)
                print(f"[scena] {error}")
            self.snapshot_future = None
        if self.dirty and self.snapshot_future is None:
            sources = tuple(self.sources[t] for t in self.wanted if t in self.sources)
            if sources:
                x, y = self.reference.project(lat, lon)
                frame = GeoFrame.for_tile(self.center) if max(abs(x), abs(y)) > 2000 else self.reference
                self.snapshot_center = self.center
                self.snapshot_future = self.cpu.submit(
                    self.snapshot_builder, sources, frame,
                )
                self.dirty = False

        if self.fetch_future is None and now >= self.next_schedule_check:
            self.next_schedule_check = now + 0.25
            frame = GeoFrame.for_tile(center)
            px, py = frame.project(lat, lon)

            def priority(tile):
                """Dà precedenza alle tile vicine alla posizione prevista nella direzione di movimento."""
                left, bottom, right, top = frame.bounds_for(tile)
                dx, dy = (left + right) / 2 - px, (bottom + top) / 2 - py
                # Prefetch anche nella direzione di marcia, prima del cambio tile.
                return (dx - velocity[0] * 2) ** 2 + (dy - velocity[1] * 2) ** 2

            candidates = []
            for tile in self.wanted:
                if tile in self.sources or self.failures.get(tile, 0) > now:
                    continue
                if self.provider.available(tile):
                    candidates.append(tile)
            if candidates:
                self.downloading = min(candidates, key=priority)
                print(f"[stream] carico {self.downloading}")
                self.fetch_future = self.io.submit(self.provider.fetch, self.downloading, self.wanted)

    def take_snapshot(self):
        """Preleva una sola volta l'ultimo snapshot pronto per la pubblicazione."""
        ready, self.ready = self.ready, None
        return ready

    def close(self):
        """Rilascia le risorse possedute dal componente e annulla eventuali lavori attivi."""
        if self.closed:
            return
        self.closed = True
        self.provider.close()
        self.io.shutdown(wait=False, cancel_futures=True)
        self.cpu.shutdown(wait=False, cancel_futures=True)
