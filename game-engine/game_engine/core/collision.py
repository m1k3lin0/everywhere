"""Collisioni continue del cerchio del giocatore contro edifici e limiti caricati."""

from game_engine.core.player import distance_to_segment, touches_building
from shapely.geometry import LineString
from world_builder.coverage import coverage_edges, inside_coverage


def segment_distance(a, b, c, d):
    """Distanza minima fra i segmenti AB e CD."""
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    qx, qy = c[0] - a[0], c[1] - a[1]

    denominator = rx * sy - ry * sx

    if denominator != 0:
        t = (qx * sy - qy * sx) / denominator
        u = (qx * ry - qy * rx) / denominator

        if 0 <= t <= 1 and 0 <= u <= 1:
            return 0.0

    return min(
        distance_to_segment(*a, c, d),
        distance_to_segment(*b, c, d),
        distance_to_segment(*c, a, b),
        distance_to_segment(*d, a, b),
    )


class CollisionWorld:
    def __init__(self, scene):
        """Precalcola bordi degli edifici e limiti caricati per i controlli del movimento."""
        self.bounds = scene.bounds
        self.active_profile=None
        self.rectangles = scene.loaded_bounds or (scene.bounds,)
        self.playable_polygons = scene.playable_polygons
        self.coverage_edges = coverage_edges(self.rectangles, self.playable_polygons)
        self.obstacles = []

        for building in (shape for b in scene.buildings for shape in b.collision_shapes):
            xs = [p[0] for p in building.outer]
            ys = [p[1] for p in building.outer]
            bounds = (min(xs), min(ys), max(xs), max(ys))

            edges = [
                (start, ring[(index + 1) % len(ring)])
                for ring in (building.outer, *building.holes)
                for index, start in enumerate(ring)
            ]

            self.obstacles.append((building, bounds, edges))

    def path_is_free(self, start, end, radius):
        """Verifica l'intero spostamento del cerchio del giocatore, evitando di saltare muri sottili."""
        left, bottom, right, top = self.bounds

        # Rettangolo che contiene tutto il percorso del cerchio.
        path_left = min(start[0], end[0]) - radius
        path_bottom = min(start[1], end[1]) - radius
        path_right = max(start[0], end[0]) + radius
        path_top = max(start[1], end[1]) + radius

        if (
            path_left < left
            or path_bottom < bottom
            or path_right > right
            or path_top > top
        ):
            return False

        if not (inside_coverage(start, self.rectangles, self.playable_polygons)
                and inside_coverage(end, self.rectangles, self.playable_polygons)):
            return False
        # Nessun muro fra due chunk adiacenti caricati; i buchi non caricati
        # restano invece chiusi finche dati e collisioni non sono pronti.
        if any(segment_distance(start, end, a, b) <= radius
               for a, b in self.coverage_edges):
            return False

        profile=self.active_profile
        if profile is not None and not profile.allows(start,end):return False
        if profile is not None and profile.road.tunnel and profile.corridor.covers(LineString((start,end))):
            return True
        for building, bounds, edges in self.obstacles:
            bx1, by1, bx2, by2 = bounds

            # Escludiamo subito gli edifici lontani dal percorso.
            if (
                path_right < bx1
                or path_left > bx2
                or path_top < by1
                or path_bottom > by2
            ):
                continue

            if (
                touches_building(*start, radius, building)
                or touches_building(*end, radius, building)
            ):
                return False

            # Il centro percorre un segmento; il raggio trasforma
            # quel percorso in una fascia con estremità arrotondate.
            for edge_start, edge_end in edges:
                if segment_distance(
                    start, end, edge_start, edge_end
                ) <= radius + 0.000001:
                    return False

        return True

    def move_axis(self, player, dx, dy):
        """Cerca il massimo tratto libero lungo un asse quando il movimento completo e bloccato."""
        if dx == 0 and dy == 0:
            return

        start = (player.x, player.y)
        end = (player.x + dx, player.y + dy)

        if self.path_is_free(start, end, player.radius):
            player.x, player.y = end
            return

        # Cerchiamo quanto possiamo avanzare prima del muro.
        low, high = 0.0, 1.0

        for _ in range(12):
            fraction = (low + high) / 2
            candidate = (
                start[0] + dx * fraction,
                start[1] + dy * fraction,
            )

            if self.path_is_free(start, candidate, player.radius):
                low = fraction
            else:
                high = fraction

        player.x = start[0] + dx * low
        player.y = start[1] + dy * low

    def move(self, player, dx, dy):
        """Applica il movimento consentito e lo scorrimento lungo gli ostacoli senza attraversarli."""
        start = (player.x, player.y)
        end = (player.x + dx, player.y + dy)

        if self.path_is_free(start, end, player.radius):
            player.x, player.y = end
            return

        # Scorrimento semplice lungo gli assi quando
        # il movimento diagonale incontra un ostacolo.
        self.move_axis(player, dx, 0)
        self.move_axis(player, 0, dy)
