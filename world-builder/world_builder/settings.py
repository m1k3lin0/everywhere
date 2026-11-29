"""Configurazione dello streaming locale, separata dai parametri grafici."""

from dataclasses import dataclass
from math import isfinite
from data_store.settings import CacheSettings


@dataclass(frozen=True)
class StreamSettings(CacheSettings):
    radius: int = 1
    complete_neighborhood: bool = False  # Pubblica solo il vicinato pronto, senza snapshot parziali.
    retry_seconds: float = 30
    landmark_presets: bool = True
    terrain_enabled: bool = False
    dem_folder: str | None = None
    elevation_dataset: str | None = None

    def __post_init__(self):
        """Controlla che la RAM contenga il vicinato e che i retry siano validi."""
        super().__post_init__()
        if self.radius not in (1, 2, 3, 4):
            raise ValueError("Il raggio supportato e da 1 a 4")
        if self.max_memory_chunks < (2 * self.radius + 1)**2:
            raise ValueError("La memoria deve contenere almeno il vicinato attivo")
        if not isfinite(self.retry_seconds) or self.retry_seconds <= 0:
            raise ValueError("L'intervallo di riprova deve essere positivo")

