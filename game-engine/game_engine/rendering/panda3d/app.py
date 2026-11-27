"""Applicazione Panda3D: collega streaming neutrale, simulazione e grafica."""
from dataclasses import replace
from time import perf_counter
from functools import partial
from panda3d.core import LineSegs
from .renderer import PandaRenderer
from .scene import SceneVisuals
from .settings import VIEW
from game_engine.core.player import can_stand, spawn_player, distance_to_segment
from game_engine.core.session import prepare_game_snapshot
from world_builder.coverage import coverage_edges
from world_builder.geo import GeoFrame
from world_builder.settings import StreamSettings
from world_builder.streaming import WorldStream
from world_builder.landmarks.catalog import default_catalog

class GameApplication(PandaRenderer):
    def __init__(self, scene, stream_settings=StreamSettings(), settings=VIEW, *, provider=None,
                 bootstrap_tile=None):
        """Collega simulazione, streaming e costruzione incrementale della visuale Panda3D."""
        self.bootstrap_tile = bootstrap_tile
        self.stream = None
        self.pending_visuals = None
        self.active_visuals = None
        self.visual_iterator = None
        self.pending_snapshot = None
        self.boundary_distance = 999
        self.limit_message = ""
        terrain_builder=None
        if stream_settings.terrain_enabled:
            settings=replace(settings,max_view_width=max(settings.max_view_width,1600))
            from world_builder.terrain.local import attach_terrain,open_elevation
            terrain_builder=partial(attach_terrain,source=open_elevation(folder=stream_settings.dem_folder,dataset=stream_settings.elevation_dataset))
        super().__init__(scene, settings)
        self.frame = GeoFrame.for_tile(scene.reference_tile)
        lat, lon = self.frame.geographic(self.player.x, self.player.y)
        builder=partial(prepare_game_snapshot,catalog=default_catalog(stream_settings.landmark_presets),terrain_builder=terrain_builder)
        self.stream = WorldStream(lat, lon, stream_settings, provider, snapshot_builder=builder)
        self.stream.reference = self.frame
        self.active_visuals = self.initial_visuals
        self.map_roots = [self.initial_visuals.root]
        self.draw_loaded_boundary()
        self.accept("t", self.toggle_details)
        self.status_clock = 0.0
        if self.bootstrap_tile is not None:
            self.player_visual.hide()
        self.update_stream_status()

    def set_start_position(self, lat, lon):
        """Proietta la partenza geografica e usa lo spawn sicuro se il punto e occupato."""
        x, y = self.frame.project(lat, lon)
        if can_stand(self.scene, x, y, self.player.radius):
            self.player.x, self.player.y = x, y
            self.sync_player_visual()
            self.follow_player()
        else:
            print("Punto occupato: scelta una posizione libera nello stesso chunk.")

    def draw_loaded_boundary(self):
        """Disegna soltanto il limite esterno della copertura attualmente pronta."""
        if hasattr(self, "boundary_visual"):
            self.boundary_visual.removeNode()
        lines = LineSegs("available-world-border")
        lines.setColor(1, 0.65, 0.18, 1)
        lines.setThickness(1)
        rectangles = self.scene.loaded_bounds or (self.scene.bounds,)
        self.loaded_edges = coverage_edges(rectangles, self.scene.playable_polygons)
        for start, end in self.loaded_edges:
            # Segue il pendio anche sul limite dei chunk.
            count=max(1,int(max(abs(end[i]-start[i]) for i in (0,1))/10)+1)
            for j in range(count+1):
                x,y=(start[i]+(end[i]-start[i])*j/count for i in (0,1))
                z=float(self.scene.terrain.height_at(x,y)) if self.scene.terrain is not None else 0
                if j==0:lines.moveTo(x,y,z+.08)
                else:lines.drawTo(x,y,z+.08)
        self.boundary_visual = self.render.attachNewNode(lines.create())
        self.boundary_visual.setLightOff()

    def update_boundary_hint(self):
        # UrbanView chiama questo metodo anche durante l'inizializzazione.
        """Mostra il bordo quando il giocatore si avvicina a una zona ancora indisponibile."""
        if not hasattr(self, "loaded_edges"):
            return
        self.boundary_distance = min(
            (distance_to_segment(self.player.x, self.player.y, a, b)
             for a, b in self.loaded_edges), default=999,
        )
        if self.boundary_distance < max(30, self.player.speed * 0.6):
            self.boundary_visual.show()
        else:
            self.boundary_visual.hide()

    def toggle_details(self):
        """Cambia lo stato dei materiali del mondo attivo, anche dopo uno scambio di scena."""
        self.urban.toggle()

    def progress_visuals(self):
        """Dedica pochi millisecondi del frame alla nuova scena nascosta e la pubblica quando completa."""
        if self.visual_iterator is None:
            snapshot = self.stream.take_snapshot()
            if snapshot is None:
                return
            if self.bootstrap_tile is not None and self.bootstrap_tile not in snapshot[1].tiles:
                return
            self.pending_snapshot = snapshot
            self.pending_visuals = SceneVisuals(self.render, snapshot[1], self.textures)
            self.visual_iterator = self.pending_visuals.build_iter()
        deadline = perf_counter() + 0.004
        try:
            while perf_counter() < deadline:
                next(self.visual_iterator)
        except StopIteration:
            self.publish_snapshot()
        except Exception as error:
            print(f"[grafica chunk] {error}")
            self.limit_message = "Impossibile preparare questa zona; la mappa precedente resta disponibile"
            self.pending_visuals.close()
            self.pending_visuals = self.visual_iterator = self.pending_snapshot = None

    def publish_snapshot(self):
        """Scambia insieme scena grafica e collisioni, preservando posizione geografica e stato dei materiali."""
        frame, scene, collision_world = self.pending_snapshot
        lat, lon = self.frame.geographic(self.player.x, self.player.y)
        x, y = frame.project(lat, lon)
        levels=self.pending_visuals.road_levels
        profile=levels.profiles.get(self.player.road_id)
        previous=self.session.road_levels.profiles.get(self.player.road_id)
        if profile is None and previous is not None:
            candidates=[p for p in levels.profiles.values() if p.road.tunnel==previous.road.tunnel
                        and p.road.layer==previous.road.layer and p.contains(x,y)]
            old_height=previous.height_at(self.player.x,self.player.y)
            profile=min(candidates,key=lambda p:abs(p.height_at(x,y)-old_height),default=None)
        underground=profile is not None and profile.road.tunnel and profile.contains(x,y)
        if self.bootstrap_tile is not None and not (underground or can_stand(scene,x,y,self.player.radius)):
            # Alla prima apertura si puo scegliere un punto libero; durante il
            # gioco gli aggiornamenti non teletrasportano invece il giocatore.
            bounds = frame.bounds_for(self.bootstrap_tile)
            initial_region = replace(scene, bounds=bounds, loaded_bounds=(bounds,))
            free = spawn_player(initial_region)
            x, y = free.x, free.y
            print("Punto iniziale occupato: scelta una posizione libera nello stesso chunk.")
        if not (underground or can_stand(scene,x,y,self.player.radius)):
            # Non pubblicare una scena che metterebbe il giocatore dentro un ostacolo.
            self.pending_visuals.close()
            self.stream.dirty = True
            self.limit_message = "Aggiornamento zona in attesa: spostati leggermente dal bordo o dal muro"
        else:
            enabled = self.urban.enabled
            if self.active_visuals is not None:
                self.active_visuals.close()
            for root in self.map_roots:
                if not root.isEmpty():
                    root.removeNode()
            self.render.clearTexture()
            self.scene, self.frame = scene, frame
            self.stream.reference = frame
            self.session.set_scene(scene,collision_world,position=(x,y))
            self.player.x, self.player.y = x, y
            visual = self.pending_visuals
            self.active_visuals = visual
            self.map_roots = [visual.root]
            self.urban = visual.urban
            if not enabled:
                self.urban.toggle()
            visual.root.show()
            self.apply_contour_visibility()
            self.sync_player_visual()
            self.bootstrap_tile = None
            self.player_visual.show()
            highest = self.camera_clearance()
            self.attribution_label.setText(self.attribution_text())
            self.topdown.minimum_width = max(
                self.view_settings.min_view_width,
                (highest + 25) * 2 * self.topdown.half_fov_tangent,
            )
            self.topdown.maximum_width = max(self.view_settings.max_view_width, self.topdown.minimum_width)
            self.topdown.width = self.topdown.clamp_width(self.topdown.width)
            self.draw_loaded_boundary()
            self.follow_player()
            self.refresh_hud()
            self.limit_message = ""
            print(f"[stream] scena aggiornata: {len(scene.tiles)} chunk, {len(scene.buildings)} edifici")
        self.pending_visuals = self.visual_iterator = self.pending_snapshot = None

    def update_stream_status(self):
        """Aggiorna l'HUD con chunk pronti, spazio della cache ed eventuali attese o errori."""
        if self.stream is None:
            return
        wanted = self.stream.wanted
        wanted = tuple(tile for tile in wanted if self.stream.provider.available(tile))
        available = sum(tile in self.stream.sources for tile in wanted)
        status = f"Area: {len(self.scene.tiles)} chunk | Vicini disponibili: {available}/{len(wanted)}"
        if getattr(self.stream.provider, "name", None):
            status = self.stream.provider.name + " | " + status
        if self.bootstrap_tile is not None:
            status = f"Caricamento della zona iniziale... | Vicini disponibili: {available}/{len(wanted)}"
        used = self.stream.cache_stats.get("bytes", 0) / 1024 ** 2
        quota = self.stream.settings.max_disk_bytes / 1024 ** 2
        status += f" | Cache: {used:.1f}/{quota:.0f} MiB"
        if self.visual_iterator is not None:
            status += " | Preparazione zona..."
        elif self.stream.downloading is not None:
            status += " | Caricamento vicini..."
        elif self.stream.last_error:
            status += " | "+self.stream.last_error
        if self.bootstrap_tile is None and self.boundary_distance < max(15, self.player.speed * 0.25):
            if getattr(self.stream.provider, "offline_only", False) and self.stream.downloading is None and self.visual_iterator is None:
                status += " | Limite del dataset o dei chunk pronti"
            else:
                status += " | Attendi la zona oltre il bordo arancione"
        if self.limit_message:
            status = self.limit_message
        self.limit_label.setText(status)

    def update_player(self, task):
        """Aggiorna movimento, caricamento e stato della visuale per il frame corrente."""
        if self.bootstrap_tile is not None:
            for key in self.keys:
                self.keys[key] = False
        previous = (self.player.x, self.player.y)
        result = super().update_player(task)
        self.update_boundary_hint()
        if self.stream is None:
            return result
        lat, lon = self.frame.geographic(self.player.x, self.player.y)
        dt = max(0.001, min(self.clock.getDt(), 0.05))
        velocity = ((self.player.x - previous[0]) / dt, (self.player.y - previous[1]) / dt)
        try:
            self.stream.update(lat, lon, velocity)
        except ValueError as error:
            self.limit_message = str(error)
        self.progress_visuals()
        now = perf_counter()
        if now - self.status_clock > 0.25:
            self.update_stream_status()
            self.status_clock = now
        return result

    def destroy(self):
        """Annulla lo streaming e libera nodi e framebuffer prima della chiusura della finestra."""
        if getattr(self, "stream", None) is not None:
            self.stream.close()
        if getattr(self, "pending_visuals", None) is not None:
            self.pending_visuals.close()
        if getattr(self, "active_visuals", None) is not None:
            self.active_visuals.close()
        super().destroy()
