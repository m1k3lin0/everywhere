"""Simulazione sostituibile, utilizzabile anche da un frontend senza Panda3D."""

from math import hypot
from .player import spawn_player
from .collision import CollisionWorld
from .road_levels import RoadLevels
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
        self.road_levels=RoadLevels(scene)
        self.player = spawn_player(scene)
        self.world = collision_factory(scene)

    def set_scene(self,scene,collision_world,*,position=None):
        """Preserva anche il livello attivo se la catena OSM cambia ID al cambio di chunk."""
        previous=self.road_levels.profiles.get(self.player.road_id)
        old_height=previous.height_at(self.player.x,self.player.y) if previous else None
        self.scene=scene
        self.road_levels=RoadLevels(scene)
        self.world=collision_world
        x,y=position or (self.player.x,self.player.y)
        profile=self.road_levels.profiles.get(self.player.road_id)
        if previous is not None and profile is None:
            choices=[p for p in self.road_levels.profiles.values() if p.road.tunnel==previous.road.tunnel
                     and p.road.layer==previous.road.layer and p.contains(x,y)]
            profile=min(choices,key=lambda p:abs(p.height_at(x,y)-old_height),default=None)
        self.player.road_id=profile.road.id if profile else None
        if hasattr(self.world,"active_profile"):self.world.active_profile=profile

    def move(self, dx, dy, seconds):
        """Normalizza la direzione e applica movimento e collisioni in metri."""
        length = hypot(dx, dy)
        if length:
            distance = self.player.speed * max(0,min(seconds,.05))
            target=(self.player.x+dx/length*distance,self.player.y+dy/length*distance)
            profile=self.road_levels.select(self.player.x,self.player.y,self.player.road_id,target=target)
            self.player.road_id=profile.road.id if profile else None
            if hasattr(self.world,"active_profile"):self.world.active_profile=profile
            self.world.move(self.player, dx / length * distance, dy / length * distance)

