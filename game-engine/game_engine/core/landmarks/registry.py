"""Registro sostituibile: una ricetta seleziona un generatore di mesh puro."""

from .amphitheatre import build_amphitheatre
from .architecture import (build_church, build_mosque, build_castle, build_pantheon,
                           build_pyramid, build_ruins, build_small_monument, build_arch)
from .towers import build_arcaded_tower, build_lattice_tower, build_tower
from .osm_buildings import build_osm_building
from .navona import build_four_rivers


class LandmarkMeshLibrary:
    """Permette di aggiungere o rimpiazzare generatori senza toccare parser o streaming."""

    def __init__(self):
        """Registra gli archetipi disponibili; le identita specifiche rimangono nel catalogo."""
        self.builders = {"four_rivers":build_four_rivers,"amphitheatre": build_amphitheatre, "church": build_church,
                         "mosque": build_mosque, "castle": build_castle, "pantheon": build_pantheon,
                         "pyramid": build_pyramid, "ruins": build_ruins,
                         "arcaded_tower": build_arcaded_tower, "lattice_tower": build_lattice_tower,
                         "tower":build_tower,"arch":build_arch,"osm_building":build_osm_building,
                         **{key: build_small_monument for key in ("obelisk", "fountain", "statue")}}

    def register(self, model, builder):
        """Sostituisce un archetipo con una funzione che emette MeshPart numerici."""
        self.builders[model] = builder

    def supports(self, building):
        """Distingue ricette realizzabili da quelle che richiedono il fallback generico."""
        return bool(building.landmark and building.landmark.model in self.builders)

    def build(self, building):
        """Emette le parti del modello, una alla volta, nel riferimento metrico della scena."""
        yield from self.builders[building.landmark.model](building)
