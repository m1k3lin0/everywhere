"""Giocatore, controlli di occupazione e ricerca dello spawn in puro Python."""

from dataclasses import dataclass
from math import hypot

from world_builder.coverage import coverage_edges, inside_coverage


@dataclass
class Player:
    """Posizione e raggio in metri, velocita in metri al secondo; nessun nodo grafico."""
    x: float
    y: float
    radius: float = 0.5
    speed: float = 12.0  # metri al secondo
    road_id: str | None = None


def point_in_ring(x, y, ring):
    """Controlla se un punto è dentro un poligono."""
    inside = False

    for index, start in enumerate(ring):
        end = ring[(index + 1) % len(ring)]
        x1, y1 = start
        x2, y2 = end

        if (y1 > y) != (y2 > y):
            crossing_x = x1 + (y - y1) * (x2 - x1) / (y2 - y1)

            if x < crossing_x:
                inside = not inside

    return inside


def distance_to_segment(x, y, start, end):
    """Distanza minima fra un punto e un segmento."""
    ax, ay = start
    bx, by = end

    dx = bx - ax
    dy = by - ay
    length_squared = dx * dx + dy * dy

    if length_squared == 0:
        return hypot(x - ax, y - ay)

    t = ((x - ax) * dx + (y - ay) * dy) / length_squared
    t = max(0.0, min(1.0, t))

    nearest_x = ax + t * dx
    nearest_y = ay + t * dy

    return hypot(x - nearest_x, y - nearest_y)


def touches_building(x, y, radius, building):
    """Controlla se il cerchio del giocatore tocca un edificio, rispettando i suoi cortili."""
    if getattr(building,"parts",()):
        return any(touches_building(x,y,radius,part) for part in building.collision_shapes)
    if getattr(building,"min_height",0) >= 2:
        return False
    inside_outer = point_in_ring(x, y, building.outer)
    inside_hole = any(
        point_in_ring(x, y, hole)
        for hole in building.holes
    )

    # Il centro del giocatore si trova nel volume dell'edificio.
    if inside_outer and not inside_hole:
        return True

    # Anche un centro esterno può essere troppo vicino al muro.
    for ring in (building.outer, *building.holes):
        for index, start in enumerate(ring):
            end = ring[(index + 1) % len(ring)]

            if distance_to_segment(x, y, start, end) <= radius:
                return True

    return False


def can_stand(scene, x, y, radius):
    """Verifica che il cerchio sia nella copertura caricata e fuori dagli edifici."""
    left, bottom, right, top = scene.bounds

    # L'intero cerchio deve rimanere entro i confini.
    if not (
        left + radius <= x <= right - radius
        and bottom + radius <= y <= top - radius
    ):
        return False

    rectangles = scene.loaded_bounds or (scene.bounds,)
    if not inside_coverage((x, y), rectangles, scene.playable_polygons):
        return False
    if any(distance_to_segment(x, y, a, b) <= radius
           for a, b in coverage_edges(rectangles, scene.playable_polygons)):
        return False

    from .barriers import network_for_scene
    network=network_for_scene(scene)
    if network is not None and not network.free((x,y),(x,y),radius):return False

    return not any(
        touches_building(x, y, radius, building)
        for building in scene.buildings
    )


def spawn_player(scene,*,validator=None):
    """Trova una posizione libera vicina al centro della scena oppure segnala che non esiste."""
    radius = 0.5
    valid=validator or (lambda x,y,r:can_stand(scene,x,y,r))
    left, bottom, right, top = scene.bounds
    center_x = (left + right) / 2
    center_y = (bottom + top) / 2

    if valid(center_x, center_y, radius):
        return Player(center_x, center_y, radius)

    # Cerchiamo sulla mappa con una griglia di cinque metri,
    # provando prima le posizioni più vicine al centro.
    spacing = 5.0
    columns = int((right - left) / spacing)
    rows = int((top - bottom) / spacing)

    candidates = [
        (left + (column + 0.5) * spacing,
         bottom + (row + 0.5) * spacing)
        for column in range(columns)
        for row in range(rows)
    ]

    candidates.sort(
        key=lambda point: (
            (point[0] - center_x) ** 2
            + (point[1] - center_y) ** 2
        )
    )

    for x, y in candidates:
        if valid(x, y, radius):
            return Player(x, y, radius)

    raise RuntimeError(
        "Nessuna posizione libera trovata sulla griglia di ricerca."
    )




