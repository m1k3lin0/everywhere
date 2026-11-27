"""Quote della cache: i sorgenti PBF e gli indici sono dati permanenti separati."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class CacheSettings:
    max_disk_bytes: int = 256 * 1024**2
    max_sector_bytes: int = 512 * 1024**2
    max_age_days: float = 30
    max_memory_chunks: int = 16

    def __post_init__(self):
        """Rifiuta quote non positive e durate non finite prima di creare file."""
        if self.max_disk_bytes < 1 or self.max_sector_bytes < 1 or self.max_memory_chunks < 1:
            raise ValueError("Le quote di disco e memoria devono essere positive")
        if not isfinite(self.max_age_days) or self.max_age_days <= 0:
            raise ValueError("La durata della cache deve essere positiva e finita")

