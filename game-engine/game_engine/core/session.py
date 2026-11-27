"""Simulazione sostituibile, utilizzabile anche da un frontend senza Panda3D."""

from math import hypot
from .player import spawn_player
from .collision import CollisionWorld
from world_builder.scene import compose_snapshot


def prepare_game_snapshot(sources, frame, *, catalog=None,terrain_builder=None):
    """Prepara scena e collisioni in background prima della pubblicazione grafica."""
    scene = compose_snapshot(sources, frame,catalog=catalog)
    if terrain_builder is not None:
        scene=terrain_builder(scene)
    return frame, scene, CollisionWorld(scene)


class GameSession:
    """Mantiene giocatore e collisioni; non legge tastiera e non disegna."""

    def __init__(self, scene, *, collision_factory=CollisionWorld):
        """Sceglie uno spawn sicuro e costruisce il componente di collisione."""
        self.scene = scene
        self.player = spawn_player(scene)
        self.world = collision_factory(scene)

    def set_scene(self, scene, collision_world):
        """Sostituisce insieme scena fisica e collisioni mantenendo il giocatore."""
        self.scene = scene
        self.world = collision_world

    def move(self, dx, dy, seconds):
        """Normalizza la direzione e applica movimento e collisioni in metri."""
        length = hypot(dx, dy)
        if length:
            distance = self.player.speed * max(0, min(seconds, .05))
            self.world.move(self.player, dx / length * distance, dy / length * distance)

