"""Simulazione sostituibile, utilizzabile anche da un frontend senza Panda3D."""

from math import hypot,atan2,degrees
from .player import spawn_player
from .collision import CollisionWorld
from .road_levels import RoadLevels
from .barriers import attach_infrastructure
from .mobility import MODES,MODE_BY_KEY
from .navigation import navigation_for
from world_builder.scene import compose_snapshot


def prepare_game_snapshot(sources, frame, *, catalog=None,terrain_builder=None,visual_planner=None):
    """Prepara scena e collisioni in background prima della pubblicazione grafica."""
    from .standard_buildings import stylize_scene
    scene = stylize_scene(compose_snapshot(sources, frame,catalog=catalog))
    if terrain_builder is not None:
        scene=terrain_builder(scene)
    scene=attach_infrastructure(scene)
    if visual_planner is not None:scene=visual_planner.attach(scene)
    world=CollisionWorld(scene)
    navigation_for(scene,world)
    return frame, scene, world


class GameSession:
    """Mantiene giocatore e collisioni; non legge tastiera e non disegna."""

    def __init__(self, scene, *, collision_factory=CollisionWorld):
        """Sceglie uno spawn sicuro e costruisce il componente di collisione."""
        scene=attach_infrastructure(scene)
        self.scene = scene
        self.road_levels=RoadLevels(scene)
        self.player = spawn_player(scene)
        self.world = collision_factory(scene)
        self.navigation=navigation_for(scene,self.world) if hasattr(self.world,"path_is_free") else None
        self.mode=MODES[0]
        self.selection=0
        self.elapsed=0.
        self.heading=0.
        self.moving=False
        self.message=""

    def set_scene(self,scene,collision_world,*,position=None):
        """Preserva anche il livello attivo se la catena OSM cambia ID al cambio di chunk."""
        scene=attach_infrastructure(scene)
        previous=self.road_levels.profiles.get(self.player.road_id)
        old_height=previous.height_at(self.player.x,self.player.y) if previous else None
        self.scene=scene
        self.road_levels=RoadLevels(scene)
        self.world=collision_world
        self.navigation=navigation_for(scene,collision_world) if hasattr(collision_world,"path_is_free") else None
        if self.navigation is not None:self.navigation.mode=self.mode
        x,y=position or (self.player.x,self.player.y)
        profile=self.road_levels.profiles.get(self.player.road_id)
        if previous is not None and profile is None:
            choices=[p for p in self.road_levels.profiles.values() if p.road.tunnel==previous.road.tunnel
                     and p.road.layer==previous.road.layer and p.contains(x,y)]
            profile=min(choices,key=lambda p:abs(p.height_at(x,y)-old_height),default=None)
        if self.mode.key!="person":profile=None
        self.player.road_id=profile.road.id if profile else None
        if hasattr(self.world,"active_profile"):self.world.active_profile=profile

    def select_mode(self,key=None):
        """Cicla anche dopo un tentativo rifiutato, senza teleportare o finire dentro ostacoli."""
        if key is not None and key not in MODE_BY_KEY:raise ValueError("Mezzo sconosciuto: "+str(key))
        self.selection=(self.selection+1)%len(MODES) if key is None else next(i for i,m in enumerate(MODES) if m.key==key)
        mode=MODES[self.selection]
        if self.navigation is None:
            self.message='Questa simulazione non supporta i mezzi'
            return False
        old_mode=self.navigation.mode
        old_profile=getattr(self.world,'active_profile',None)
        self.navigation.mode=mode
        if mode.key!='person':self.world.active_profile=None
        point=(self.player.x,self.player.y)
        allowed=self.navigation.path_is_free(point,point,mode.radius)
        if not allowed:
            self.navigation.mode=old_mode;self.world.active_profile=old_profile
            self.message='Barca: raggiungi acqua libera in volo' if mode.key=='boat' else 'Discesa non possibile: cerca terra libera' if mode.key=='person' else 'Attendi i chunk pronti'
            return False
        self.mode=mode;self.player.radius=mode.radius;self.player.speed=mode.speed
        if mode.key!='person':self.player.road_id=None
        self.message='Mezzo: '+mode.label
        return True

    def position_is_free(self):
        """Usa la politica attiva per il comando di verifica del debugger."""
        point=(self.player.x,self.player.y)
        return self.navigation.path_is_free(point,point,self.player.radius) if self.navigation is not None else True

    def move(self, dx, dy, seconds):
        """Stesse regole continue per ogni mezzo; volo e acqua cambiano solo la politica."""
        self.elapsed+=max(0,min(seconds,.25))
        length=hypot(dx,dy);self.moving=False
        if not length:return
        start=(self.player.x,self.player.y)
        self.heading=degrees(atan2(dx,dy))%360
        distance=self.player.speed*max(0,min(seconds,.05))
        target=(self.player.x+dx/length*distance,self.player.y+dy/length*distance)
        profile=self.road_levels.select(*start,self.player.road_id,target=target) if self.mode.key=='person' else None
        self.player.road_id=profile.road.id if profile else None
        if hasattr(self.world,'active_profile'):self.world.active_profile=profile
        if self.mode.overview:
            from math import cos,radians
            from world_builder.geo import GeoFrame,MAX_LATITUDE
            frame=GeoFrame.for_tile(self.scene.reference_tile)
            lat,lon=frame.geographic(*start)
            lon=(lon+dx/length*distance/(111320*max(.09,cos(radians(lat))))+180)%360-180
            lat=max(-MAX_LATITUDE+.00001,min(MAX_LATITUDE-.00001,lat+dy/length*distance/111132))
            self.player.x,self.player.y=frame.project(lat,lon)
        else:
            movement=self.navigation or self.world
            movement.move(self.player,dx/length*distance,dy/length*distance)
        self.moving=hypot(self.player.x-start[0],self.player.y-start[1])>1e-5
