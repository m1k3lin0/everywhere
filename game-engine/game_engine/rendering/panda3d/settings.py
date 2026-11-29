"""Impostazioni della nuova visuale, separate da simulazione e dati OSM."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ViewSettings:
    view_width: float = 160.0  # Metri visibili in orizzontale al suolo.
    min_view_width: float = 70.0
    max_view_width: float = 550.0
    horizontal_fov: float = 50.0
    pixel_scale: int = 2  # Vista locale 648x366 -> 1296x732; macro a scala 3.
    player_speed: float = 44.0
    boost_multiplier: float = 3.0
    marker_pixels: float = 3.0  # Pixel della risoluzione interna.
    snap_camera: bool = False  # Movimento continuo; evita scatti sui tetti prospettici.


VIEW = ViewSettings()

# Alias compatibili: la palette non dipende dal backend Panda3D.
from game_engine.core.visual_theme import (
    PAVEMENT_COLOR as GROUND_COLOR, SHADOW_COLOR, ROOF_EDGE_COLOR,
    TILE_ROOF_COLORS as ROOF_COLORS, ROAD_COLORS,
)
ROAD_COLOR = ROAD_COLORS["major"]
FACE_AMBIENT = 0.84
ROOF_MIN_BRIGHTNESS = 0.40
