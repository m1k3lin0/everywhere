"""Interfaccia minima per sostituire la cache su disco con un altro archivio."""

from typing import Protocol


class ChunkDiskCache(Protocol):
    """La cache restituisce chunk neutrali e non genera dati quando mancano."""

    def get(self, tile: tuple[int, int, int]) -> dict | None:
        """Legge il chunk o restituisce None per dati mancanti o danneggiati."""
        ...

    def put(self, tile: tuple[int, int, int], chunk: dict) -> dict:
        """Salva un chunk e restituisce le statistiche aggiornate della cache."""
        ...

    def prune(self) -> dict:
        """Applica quota e scadenza ai dati derivati e restituisce le statistiche."""
        ...

