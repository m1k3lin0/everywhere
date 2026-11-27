"""Contratti dei mattoncini: implementabili anche con sorgenti e cache diverse."""

from typing import Protocol

Tile = tuple[int, int, int]


class WorldSource(Protocol):
    """Produce chunk neutrali da una sorgente locale, senza dipendere dal renderer."""
    id: str
    metadata: dict

    def contains(self, lat: float, lon: float) -> bool:
        """Indica se il punto e realmente coperto dalla sorgente."""
        ...

    def available(self, tile: Tile) -> bool:
        """Indica se la tile interseca la copertura del dataset."""
        ...

    def get_chunk(self, tile: Tile) -> dict:
        """Genera i livelli di una tile in metri locali, conservando gli ID OSM."""
        ...


class ChunkProvider(Protocol):
    """Combina sorgente e cache; lo streamer non conosce il formato dei file."""

    def seed(self, tile: Tile) -> dict | None:
        """Restituisce subito un chunk gia in cache, senza avviare elaborazioni."""
        ...

    def available(self, tile: Tile) -> bool:
        """Indica se il provider puo produrre dati per questa tile."""
        ...

    def fetch(self, tile: Tile, protected=()) -> dict:
        """Carica o genera un chunk; viene invocato su un thread di lavoro."""
        ...

    def close(self):
        """Annulla eventuali worker e rilascia le risorse della sorgente."""
        ...

