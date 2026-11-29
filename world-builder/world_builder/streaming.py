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
        self.timings={}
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
        self.radius = settings.radius
        self.wanted = neighbors(self.center, self.radius)
        self.dirty = False
        self.closed = False
        self.last_error = ""
        self.next_schedule_check = 0.0
        self.next_prepare_check = 0.0
        self.downloading = None
        self.cache_stats = getattr(self.provider, "cache_stats", {"bytes": 0, "removed": 0})
        for tile in self.wanted:
            chunk = self.provider.seed(tile)
            if chunk is not None:
                self.sources[tile] = chunk
        self.dirty = bool(self.sources)

    def set_radius(self,radius):
        """Allarga solo il vicinato locale: la vista mondiale usa un altro provider."""
        if radius not in (1,2,3,4):raise ValueError('Raggio locale supportato: da 1 a 4')
        if radius==self.radius:return
        self.radius=radius
        self.sources.capacity=max(self.settings.max_memory_chunks,(2*radius+1)**2)
        self.wanted=neighbors(self.center,radius);self.dirty=True

    def measured(self,name,operation,*args):
        """Misura sul worker la durata reale della fase, esclusa l'attesa del frame principale."""
        started=monotonic()
        try:return operation(*args)
        finally:self.timings[name]=monotonic()-started

    def update(self, lat, lon, velocity=(0, 0)):
        """Rileva i chunk necessari, raccoglie i risultati dei worker e pianifica i caricamenti mancanti."""
        if self.closed:
            return
        center = tile_at(lat, lon)
        if center != self.center:
            self.center = center
            self.wanted = neighbors(center, self.radius)
            self.dirty = True
        now = monotonic()
        self.failures = {tile: until for tile, until in self.failures.items()
                         if tile in self.wanted or until > now}
        if self.fetch_future is not None and self.fetch_future.done():
            tile, future = self.downloading, self.fetch_future
            self.fetch_future = None
            self.downloading = None
            self.next_schedule_check=now
            try:
                response=future.result()
                responses=response if isinstance(response,list) else [response]
                if not responses:raise ValueError('Il provider non ha restituito il chunk richiesto')
                for index,item in enumerate(responses):
                    chunk=item['chunk'];key=(chunk['z'],chunk['x'],chunk['y'])
                    if (index==0 and key!=tile) or key not in self.fetch_tiles:raise ValueError('Il provider ha restituito una tile diversa')
                    self.sources[key]=chunk;self.sources.move_to_end(key)
                    self.cache_stats=item.get('cache',self.cache_stats)
                self.dirty=True
                if self.snapshot_future is None:self.next_prepare_check=max(self.next_prepare_check,now+.04)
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
        # Nel client a dettagli completi evita ricostruzioni ripetute del medesimo
        # vicinato mentre il lettore sta ancora raccogliendo i suoi dati.
        neighborhood_ready=not self.settings.complete_neighborhood or all(
            t in self.sources or t in self.failures or not self.provider.available(t) for t in self.wanted)
        if self.dirty and neighborhood_ready and self.snapshot_future is None and (now>=self.next_prepare_check or all(t in self.sources for t in self.wanted)):
            sources = tuple(self.sources[t] for t in self.wanted if t in self.sources)
            if sources:
                x, y = self.reference.project(lat, lon)
                frame = GeoFrame.for_tile(self.center) if max(abs(x), abs(y)) > 20000 else self.reference
                self.next_prepare_check=now+.15
                self.snapshot_center = self.center
                self.snapshot_future = self.cpu.submit(
                    self.measured, "prepare", self.snapshot_builder, sources, frame,
                )
                self.dirty = False

        if self.fetch_future is None and now >= self.next_schedule_check:
            self.next_schedule_check = now + 0.25
            frame = GeoFrame.for_tile(center)
            px, py = frame.project(lat, lon)

            def priority(tile):
                """DÃƒÆ’Ã†â€™Ãƒâ€ Ã¢â‚¬â„¢ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â  precedenza alle tile vicine alla posizione prevista nella direzione di movimento."""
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
                ordered=tuple(sorted(candidates,key=lambda t:(t!=center,priority(t))))
                self.downloading=ordered[0]
                self.fetch_tiles=ordered
                print(f"[stream] carico {self.downloading}")
                batch=getattr(self.provider,'fetch_many',None)
                self.fetch_future = self.io.submit(self.measured,'read',batch,ordered,self.wanted) if callable(batch) else self.io.submit(self.measured,'read',self.provider.fetch,self.downloading,self.wanted)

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
