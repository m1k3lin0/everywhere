"""Impostazioni della nuova visuale, separate da simulazione e dati OSM."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ViewSettings:
    view_width: float = 160.0  # Metri visibili in orizzontale al suolo.
    min_view_width: float = 70.0
    max_view_width: float = 550.0
    horizontal_fov: float = 50.0
    pixel_scale: int = 4  # 1280x720 -> 320x180.
    player_speed: float = 36.0
    boost_multiplier: float = 3.0
    marker_pixels: float = 3.0  # Pixel della risoluzione interna.
    snap_camera: bool = False  # Movimento continuo; evita scatti sui tetti prospettici.


VIEW = ViewSettings()

GROUND_COLOR = (0.39, 0.40, 0.36, 1)
ROAD_COLOR = (0.24, 0.26, 0.28, 1)
SHADOW_COLOR = (0.20, 0.22, 0.24, 0.16)  # Patina trasparente: preserva texture e dettagli sottostanti.
ROOF_EDGE_COLOR = (0.40, 0.39, 0.36, 1)
FACE_AMBIENT = 0.84  # Luce diffusa minima sui modelli procedurali.
ROOF_MIN_BRIGHTNESS = 0.40  # Evita superfici superiori quasi nere, anche con materiali scuri OSM.
ROOF_COLORS = (
    (0.62, 0.53, 0.44, 1),
    (0.68, 0.60, 0.49, 1),
    (0.55, 0.57, 0.54, 1),
    (0.65, 0.64, 0.58, 1),
    (0.58, 0.48, 0.41, 1),
)
