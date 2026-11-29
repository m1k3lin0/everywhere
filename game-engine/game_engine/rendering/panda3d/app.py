"""Applicazione Panda3D: collega streaming neutrale, simulazione e grafica."""
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from functools import partial
from panda3d.core import LineSegs
from .renderer import PandaRenderer
from .scene import SceneVisuals
from .chunks import ChunkSceneVisuals
from data_store.graphics_cache import GraphicsCache
from game_engine.core.visual_chunks import VisualChunkPlanner
from game_engine.core.barriers import attach_infrastructure
from game_engine.core.navigation import navigation_for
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
        self.graphics_archive=None
        self.graphics_worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix="world-graphics")
        self.landing_request=None;self.landing_tile=None
        self.overview=None
        self.graphics_cache=GraphicsCache(max_items=192,max_bytes=256*1024**2)
        self.visual_planner=VisualChunkPlanner()
        from game_engine.core.standard_buildings import stylize_scene
        scene=self.visual_planner.attach(attach_infrastructure(stylize_scene(scene)))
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
        from .overview import OverviewVisuals
        self.overview=OverviewVisuals(self.render)
        self.frame = GeoFrame.for_tile(scene.reference_tile)
        lat, lon = self.frame.geographic(self.player.x, self.player.y)
        builder=partial(prepare_game_snapshot,catalog=default_catalog(stream_settings.landmark_presets),terrain_builder=terrain_builder,visual_planner=self.visual_planner)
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

    def create_visuals(self,scene):
        """Le viste locali condividono soltanto chunk completi, costruiti sul worker."""
        if scene.visual_chunks:
            if self.graphics_archive is None:
                from .archive import GraphicsArchive
                self.graphics_archive=GraphicsArchive(self.textures)
            return ChunkSceneVisuals(self.render,scene,self.textures,self.graphics_cache,
                                     materials_enabled=getattr(getattr(self,"urban",None),"enabled",True),
                                     refinement_worker=self.graphics_worker,progressive=False,archive=self.graphics_archive)
        return SceneVisuals(self.render,scene,self.textures)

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
        if getattr(getattr(self,"session",None),"mode",None) is not None and self.session.mode.overview:
            if hasattr(self,"boundary_visual"):self.boundary_visual.hide()
            return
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
        self.apply_detail_level()
        pending=self.pending_visuals
        if pending is not None and pending.urban is not None and pending.urban.enabled!=self.urban.enabled:
            pending.urban.toggle()

    def progress_visuals(self):
        """Dedica pochi millisecondi del frame alla nuova scena nascosta e la pubblica quando completa."""
        if self.visual_iterator is None:
            snapshot = self.stream.take_snapshot()
            if snapshot is None:
                return
            if self.bootstrap_tile is not None and self.bootstrap_tile not in snapshot[1].tiles:
                return
            if self.landing_tile is not None and self.landing_tile not in snapshot[1].tiles:return
            self.pending_snapshot = snapshot
            self.pending_visuals = self.create_visuals(snapshot[1])
            self.visual_iterator = self.pending_visuals.build_iter()
        deadline = perf_counter() + 0.004
        try:
            while perf_counter() < deadline:
                next(self.visual_iterator)
        except StopIteration:
            self.publish_snapshot()
        except Exception as error:
            print(f"[grafica chunk] {error}")
            self.limit_message = "Zona iniziale senza terra libera: premi 2 per volare" if self.bootstrap_tile is not None and self.session.mode.key=="person" else "Impossibile preparare questa zona; la mappa precedente resta disponibile"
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
        if self.session.mode.key!="person":profile=None
        collision_world.active_profile=profile
        navigation=navigation_for(scene,collision_world);navigation.mode=self.session.mode
        point_free=navigation.path_is_free((x,y),(x,y),self.player.radius)
        if self.bootstrap_tile is not None and not point_free:
            # Alla prima apertura si puo scegliere un punto libero; durante il
            # gioco gli aggiornamenti non teletrasportano invece il giocatore.
            bounds = frame.bounds_for(self.bootstrap_tile)
            initial_region = replace(scene, bounds=bounds, loaded_bounds=(bounds,))
            free = spawn_player(initial_region,validator=lambda px,py,r:navigation.path_is_free((px,py),(px,py),r))
            x, y = free.x, free.y
            collision_world.active_profile=None
            point_free=navigation.path_is_free((x,y),(x,y),self.player.radius)
            print("Punto iniziale occupato: scelta una posizione libera nello stesso chunk.")
        if not point_free:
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
            if self.urban.enabled != enabled:
                self.urban.toggle()
            visual.root.show()
            self.apply_detail_level()
            self.sync_player_visual()
            self.bootstrap_tile = None
            self.player_visual.show()
            self.attribution_label.setText(self.attribution_text())
            self.configure_mode_zoom()
            self.topdown.width = self.topdown.clamp_width(self.topdown.width)
            self.draw_loaded_boundary()
            self.follow_player()
            self.refresh_hud()
            self.limit_message = ""
            if self.landing_request is not None:
                requested=self.landing_request;self.landing_request=self.landing_tile=None
                self.pending_visuals=self.visual_iterator=self.pending_snapshot=None
                if not self.change_mode(requested):
                    # Restiamo in volo; nessuno spawn o teletrasporto al rientro.
                    self.mode_message='Discesa rifiutata: usa 2 per cercare un punto libero';self.mode_message_until=perf_counter()+8
            self.apply_detail_level()
            print(f"[stream] scena aggiornata: {len(scene.tiles)} chunk, {len(scene.buildings)} edifici")
        self.pending_visuals = self.visual_iterator = self.pending_snapshot = None

    def update_stream_status(self):
        """Aggiorna l'HUD con chunk pronti, spazio della cache ed eventuali attese o errori."""
        if self.stream is None:
            return
        if self.session.mode.overview and self.landing_request is None:
            count=self.overview.ready;total=len(self.overview.wanted)
            label='Globo offline' if self.session.mode.key=='rocket' else 'Vista regionale offline'
            status=f'{label} | Tile leggere: {count}/{total} | Cache geografica: {len(self.overview.cache)}/128 | Chunk urbani sospesi'
            if self.overview.error:status='Mappa mondiale: '+self.overview.error
            if perf_counter()<self.mode_message_until:status=self.mode_message+' | '+status
            self.limit_label.setText(status)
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
            total=len(self.pending_visuals.scene.visual_chunks)
            done=len(getattr(self.pending_visuals,'resources',{}))
            status += f" | Dettagli completi: {done}/{total}"
        elif self.stream.downloading is not None:
            status += " | Caricamento vicini..."
        elif self.stream.last_error:
            status += " | "+self.stream.last_error
        if self.bootstrap_tile is None and self.boundary_distance < max(15, self.player.speed * 0.25):
            if getattr(self.stream.provider, "offline_only", False) and self.stream.downloading is None and self.visual_iterator is None:
                status += " | Limite del dataset o dei chunk pronti"
            else:
                status += " | Attendi la zona oltre il bordo arancione"
        detail_count=getattr(self.active_visuals,'pending_details',0)
        if detail_count:status+=f' | Zona giocabile: dettagli in arrivo ({detail_count})'
        if self.limit_message:
            status = self.limit_message
        if perf_counter()<self.mode_message_until:status=self.mode_message+" | "+status
        self.limit_label.setText(status)

    def update_player(self, task):
        """Aggiorna movimento, caricamento e stato della visuale per il frame corrente."""
        if self.bootstrap_tile is not None or self.landing_request is not None:
            for key in self.keys:
                self.keys[key] = False
        previous = (self.player.x, self.player.y)
        result = super().update_player(task)
        self.update_boundary_hint()
        if self.stream is None:
            return result
        lat, lon = self.frame.geographic(self.player.x, self.player.y)
        if self.session.mode.overview:
            self.overview.update(lat,lon,self.topdown.width,(self.player.x,self.player.y),self.session.mode.key=='rocket')
            if self.landing_request is None:
                self.update_stream_status()
                return result
        dt = max(0.001, min(self.clock.getDt(), 0.05))
        velocity = ((self.player.x - previous[0]) / dt, (self.player.y - previous[1]) / dt)
        try:
            self.stream.update(lat, lon, velocity)
        except ValueError as error:
            self.limit_message = str(error)
        self.progress_visuals()
        visual=self.active_visuals
        if self.visual_iterator is None and visual is not None and hasattr(visual,'refine'):
            if visual.refine():self.apply_detail_level()
        now = perf_counter()
        if now - self.status_clock > 0.25:
            self.update_stream_status()
            self.status_clock = now
        return result

    def apply_detail_level(self):
        """Mostra una sola rappresentazione; mantiene intatte le risorse urbane in cache."""
        super().apply_detail_level()
        if self.overview is None:return
        macro=self.session.mode.overview
        self.overview.root.show() if macro else self.overview.root.hide()
        for root in getattr(self,'map_roots',()):root.hide() if macro else root.show()
        if hasattr(self,'boundary_visual') and macro:self.boundary_visual.hide()

    def change_mode(self,key=None):
        """Rientro asincrono dal mondo geografico, senza costruire chunk urbani durante il viaggio."""
        from game_engine.core.mobility import MODES,MODE_BY_KEY
        from world_builder.geo import tile_at
        from world_builder.overview import DEFAULT_OVERVIEW
        requested=key if key is not None else MODES[(self.session.selection+1)%len(MODES)].key
        mode=MODE_BY_KEY[requested]
        self.session.selection=next(i for i,m in enumerate(MODES) if m.key==requested)
        if mode.overview and not DEFAULT_OVERVIEW.is_file():
            self.mode_message='Prepara la mappa: python world-builder/prepare_overview.py --download';self.mode_message_until=perf_counter()+8
            return False
        if self.landing_request is not None:
            if not mode.overview:return False
            self.landing_request=self.landing_tile=None
        lat,lon=self.frame.geographic(self.player.x,self.player.y)
        tile=tile_at(lat,lon)
        if self.session.mode.overview and not mode.overview and tile not in self.scene.tiles:
            if not self.stream.provider.contains(lat,lon):
                self.mode_message='Discesa non disponibile: manca il dataset locale di questa zona';self.mode_message_until=perf_counter()+8
                return False
            self.landing_request=requested;self.landing_tile=tile
            self.limit_message='Preparazione della discesa: movimento sospeso fino ai chunk pronti'
            self.stream.set_radius(4 if requested=='plane' else 3 if requested=='helicopter' else self.stream.settings.radius)
            self.stream.dirty=True
            self.cancel_pending_visuals()
            return False
        changed=super().change_mode(requested)
        if not changed:return False
        self.apply_detail_level()
        self.attribution_label.setText(self.attribution_text()+(' | Natural Earth; rilievo GMT/SRTM15+' if mode.overview else ''))
        self.stream.set_radius(4 if requested=='plane' else 3 if requested=='helicopter' else self.stream.settings.radius)
        if mode.overview:
            self.bootstrap_tile=None;self.player_visual.show()
            self.cancel_pending_visuals()
        return True

    def cancel_pending_visuals(self):
        """Annulla solo il lavoro grafico incompleto; le risorse condivise restano valide."""
        if self.pending_visuals is not None:self.pending_visuals.close()
        self.pending_visuals=self.visual_iterator=self.pending_snapshot=None

    def destroy(self):
        """Annulla lo streaming e libera nodi e framebuffer prima della chiusura della finestra."""
        if getattr(self,"overview",None) is not None:self.overview.close()
        if getattr(self, "stream", None) is not None:
            self.stream.close()
        if getattr(self, "pending_visuals", None) is not None:
            self.pending_visuals.close()
        if getattr(self, "active_visuals", None) is not None:
            self.active_visuals.close()
        if hasattr(self,"graphics_worker"):self.graphics_worker.shutdown(wait=True,cancel_futures=True)
        if hasattr(self,"graphics_cache"):self.graphics_cache.close()
        super().destroy()
