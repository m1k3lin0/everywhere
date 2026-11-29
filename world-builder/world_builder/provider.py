"""Provider esclusivamente locale: nessuna richiesta HTTP e nessun worker online."""



from data_store.chunk_cache import GeneratedCache
from world_builder.sources.local_pbf import open_dataset
from world_builder.contracts import WorldSource
from data_store.contracts import ChunkDiskCache

from data_store.paths import CHUNK_CACHE


class DatasetProvider:
    offline_only = True

    def __init__(self, path, settings, *, source_factory=None, cache_factory=None):
        """Collega una sorgente sostituibile alla cache su disco e alle quote configurate."""
        self.settings = settings
        self.dataset: WorldSource = (source_factory or open_dataset)(path, max_bytes=settings.max_sector_bytes,
                                    max_days=settings.max_age_days)
        self.name = self.dataset.metadata["name"]
        self.cache: ChunkDiskCache = (cache_factory or GeneratedCache)(
            CHUNK_CACHE,
            self.dataset.id, settings.max_disk_bytes, settings.max_age_days,
        )
        self.cache_stats = self.cache.prune()
        self.closed = False

    def contains(self, lat, lon):
        """Verifica che il punto geografico appartenga alla copertura reale del dataset."""
        return self.dataset.contains(lat, lon)

    def available(self, tile):
        """Indica se la tile interseca la copertura e puo essere generata localmente."""
        return self.dataset.available(tuple(tile))

    def seed(self, tile):
        """Legge soltanto la cache del chunk; restituisce None se servirebbe generarlo."""
        if not self.available(tile):
            return None
        chunk = self.cache.get(tuple(tile))
        required = getattr(self.dataset,"feature_schema",1)
        return chunk if chunk is not None and chunk.get("feature_schema",1) >= required else None

    def fetch(self, tile, protected=()):
        """Riusa la cache oppure chiede il chunk alla sorgente e salva il risultato compresso."""
        if self.closed:
            raise RuntimeError("Dataset chiuso")
        chunk = self.seed(tile)
        if chunk is None:
            chunk = self.dataset.get_chunk(tuple(tile))
            self.cache_stats = self.cache.put(tuple(tile), chunk)
        return {"chunk": chunk, "cache": self.cache_stats}

    def fetch_many(self,tiles,protected=()):
        """Legge fino a otto vicini pronti dopo il primo, senza avviare altri settori freddi."""
        tiles=tuple(tiles)
        if not tiles:return []
        first=tiles[0];results=[self.fetch(first,protected)]
        for tile in tiles[1:8]:
            chunk=self.seed(tile)
            if chunk is not None:results.append({'chunk':chunk,'cache':self.cache_stats});continue
            # Dopo la prima conversione, le altre tile del medesimo settore
            # sono semplici query SQLite. Non estendere il batch a un altro PBF freddo.
            same_sector=tile[0]==first[0] and tile[1]>>4==first[1]>>4 and tile[2]>>4==first[2]>>4
            if not hasattr(self.dataset,'source') or same_sector:
                try:results.append(self.fetch(tile,protected))
                except (OSError,ValueError,RuntimeError):continue
        return results

    def close(self):
        """Rilascia le risorse possedute dal componente e annulla eventuali lavori attivi."""
        self.closed = True
        close = getattr(self.dataset, "close", None)
        if close is not None:
            close()
