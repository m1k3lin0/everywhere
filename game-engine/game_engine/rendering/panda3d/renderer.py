"""Backend Panda3D: finestra, input e presentazione della simulazione."""
from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import AntialiasAttrib, ClockObject, TextNode, loadPrcFileData,LineSegs,TransparencyAttrib,NodePath
from game_engine.core.session import GameSession
from .camera import TopDownCamera
from .pixels import PixelView
from .actor import ActorSprite
from game_engine.core.mobility import MODES
from time import perf_counter
from .scene import SceneVisuals
from .textures import TextureLibrary
from .settings import VIEW, GROUND_COLOR

loadPrcFileData("", "window-title OSM World\nwin-size 1296 732\nwin-fixed-size true\nsync-video true")


class PandaRenderer(ShowBase):
    """Traduce scene e input in chiamate Panda3D; la fisica resta in GameSession."""

    def __init__(self, scene, settings=VIEW):
        """Crea finestra, scena iniziale e collegamenti ai comandi del giocatore."""
        super().__init__()
        from .diagnostics import RenderDiagnostics
        self.diagnostics=RenderDiagnostics(self.win)
        self.accept("f3",self.diagnostics.toggle)
        from game_engine.core.barriers import attach_infrastructure
        scene=attach_infrastructure(scene)
        self.scene = scene
        self.view_settings = settings
        self.contours_enabled=True
        self.disableMouse()
        self.setBackgroundColor(*GROUND_COLOR[:3])
        self.render.setAntialias(AntialiasAttrib.MNone)
        self.configure_camera()
        self.draw_labels()
        self.textures = TextureLibrary()
        self.initial_visuals = self.create_visuals(scene)
        for _ in self.initial_visuals.build_iter():
            pass
        self.initial_visuals.root.show()
        self.urban = self.initial_visuals.urban
        self.session = GameSession(scene)
        self.player = self.session.player
        # Passaggio separato dopo il filtro del mondo: i contorni non possono
        # attraversare il mezzo. La stessa lente mantiene la proiezione coerente.
        self.actor_scene=NodePath('actor-overlay')
        self.actor_camera=self.makeCamera(self.win,sort=5,scene=self.actor_scene,
                                         lens=self.cam.node().getLens(),camName='actor-overlay-camera')
        self.actor_camera.reparentTo(self.camera)
        self.actor_camera.setPosHpr(0,0,0,0,0,0)
        self.player_visual=self.actor_scene.attachNewNode('player')
        self.actor=ActorSprite(self.player_visual)
        self.mode_message='';self.mode_message_until=0
        self.sync_player_visual()
        self.pixel_view = PixelView(self.win, self.cam, settings.pixel_scale)
        self.pixel_view.set_enabled(True)
        self.clock = ClockObject.getGlobalClock()
        self.base_speed = settings.player_speed
        self.player.speed = self.base_speed
        self.keys = {key: False for key in ("w", "a", "s", "d", "arrow_up", "arrow_down", "arrow_left", "arrow_right")}
        self.boost_keys = {key: False for key in ("space",)}
        for key in self.keys:
            self.accept(key, self.set_key, [key, True])
            self.accept(key + "-up", self.set_key, [key, False])
        for key in self.boost_keys:
            self.accept(key, self.set_boost, [key, True])
            self.accept(key + "-up", self.set_boost, [key, False])
        for key, factor in (("wheel_up", .85), ("page_up", .85), ("wheel_down", 1/.85), ("page_down", 1/.85)):
            self.accept(key, self.zoom, [factor])
        self.accept("r", self.reset_zoom)
        self.accept("v", self.check_position)
        self.accept("m",self.change_mode)
        for number,mode in enumerate(MODES,1):self.accept(str(number),self.change_mode,[mode.key])
        self.accept("c",self.toggle_relief_camera)
        self.accept("h",self.toggle_contours)
        self.accept("escape", self.userExit)
        self.follow_player()
        self.refresh_hud()
        self.taskMgr.add(self.update_player, "update-player")

    def create_visuals(self,scene):
        """Punto di sostituzione del costruttore grafico, indipendente da input e camera."""
        return SceneVisuals(self.render,scene,self.textures)

    @property
    def collision_world(self):
        """Espone l'attuale componente di collisione della simulazione."""
        return self.session.world

    def sync_player_visual(self):
        """Trasferisce la posizione in metri del giocatore al suo indicatore."""
        mode=getattr(getattr(self,"session",None),"mode",MODES[0])
        height=0 if mode.overview else self.terrain_height()+5 if mode.airborne else self.player_height()+.2
        self.player_visual.setPos(self.player.x,self.player.y,height)
        if hasattr(self,"actor"):
            pixels=self.pixel_view.resolution[0] if hasattr(self,"pixel_view") else self.win.getXSize()//self.view_settings.pixel_scale
            self.actor.update(self.session.mode.key,self.session.elapsed,self.session.moving,
                              self.session.heading,self.topdown.width/max(1,pixels))
        if hasattr(self,"session"):
            profile=self.session.road_levels.profiles.get(self.player.road_id)
            occluded=mode.key=='person' and profile is not None and profile.road.tunnel
            self.actor.card.hide() if occluded else self.actor.card.show()
            self.update_tunnel_hint()

    def update_tunnel_hint(self):
        """Mostra una linea tratteggiata del solo tunnel attivo, leggibile attraverso il terreno."""
        profile=self.session.road_levels.profiles.get(self.player.road_id)
        key=(self.player.road_id,self.scene.reference_tile,profile.ends) if profile and profile.road.tunnel else None
        if key==getattr(self,"tunnel_hint_key",None):return
        old=getattr(self,"tunnel_hint",None)
        if old is not None:old.removeNode()
        self.tunnel_hint_key=key
        if key is None:return
        from math import ceil
        line=LineSegs("active-tunnel-route")
        line.setColor(.48,.75,.83,.65);line.setThickness(1)
        count=max(1,min(2000,ceil(profile.length/7)))
        for i in range(count):
            if i%2:continue
            a=profile.line.interpolate(profile.length*i/count)
            b=profile.line.interpolate(profile.length*(i+1)/count)
            line.moveTo(a.x,a.y,profile.height_at(a.x,a.y)+.15)
            line.drawTo(b.x,b.y,profile.height_at(b.x,b.y)+.15)
        self.tunnel_hint=self.render.attachNewNode(line.create())
        self.tunnel_hint.setTransparency(TransparencyAttrib.MAlpha)
        self.tunnel_hint.setLightOff();self.tunnel_hint.setDepthTest(False)
        self.tunnel_hint.setDepthWrite(False);self.tunnel_hint.setBin("fixed",40)

    def terrain_height(self):
        """Legge la quota grafica; il giocatore e le collisioni conservano coordinate XY."""
        terrain=self.scene.terrain
        return float(terrain.height_at(self.player.x,self.player.y)) if terrain is not None else 0.0

    def player_height(self):
        """Mantiene il puntino sul livello stradale scelto, anche sotto un cavalcavia."""
        if self.session.mode.overview:return self.session.mode.clearance
        if self.session.mode.airborne:
            return self.session.navigation.flight_height(self.player.x,self.player.y,self.session.mode.clearance)
        profile=self.session.road_levels.profiles.get(self.player.road_id)
        return profile.height_at(self.player.x,self.player.y) if profile else self.terrain_height()

    def camera_clearance(self):
        """Mantiene lo zoom urbano; i rilievi vengono controllati solo nella zona visibile."""
        return max((b.height for b in self.scene.buildings),default=0)

    def attribution_text(self):
        """Accompagna il mondo con i crediti dei dati realmente utilizzati."""
        return self.scene.attribution+(" | "+self.scene.terrain.attribution if self.scene.terrain is not None else "")

    def update_player(self, task):
        """Legge i tasti, aggiorna la simulazione e segue il giocatore ogni frame."""
        self.diagnostics.update(self.clock.getDt(),self)
        if hasattr(self.win,"getProperties") and not self.win.getProperties().getForeground():
            for key in self.keys:
                self.keys[key] = False
            for key in self.boost_keys:
                self.boost_keys[key] = False
            self.player.speed = self.base_speed
            self.refresh_hud()
            return task.cont
        dx = int(self.keys["d"] or self.keys["arrow_right"]) - int(self.keys["a"] or self.keys["arrow_left"])
        dy = int(self.keys["w"] or self.keys["arrow_up"]) - int(self.keys["s"] or self.keys["arrow_down"])
        self.session.move(dx, dy, self.clock.getDt())
        self.sync_player_visual()
        self.follow_player()
        self.refresh_hud()
        return task.cont

    def destroy(self):
        """Libera framebuffer e nodi iniziali prima di chiudere Panda3D."""
        if hasattr(self, "pixel_view"):
            self.pixel_view.close()
        if hasattr(self,"actor_camera"):
            self.win.removeDisplayRegion(self.actor_camera.node().getDisplayRegion(0))
            self.actor_camera.removeNode();self.actor_scene.removeNode()
        if hasattr(self, "initial_visuals"):
            self.initial_visuals.close()
        if hasattr(self,"diagnostics"):self.diagnostics.close()
        super().destroy()

    def configure_camera(self):
        """Configura la camera verticale e la sua altezza in base alla scena e alle preferenze."""
        highest = self.camera_clearance()
        self.topdown = TopDownCamera(
            self.camera, self.cam.node(),
            self.win.getXSize() / self.win.getYSize(),
            self.view_settings, highest,
        )

    def draw_labels(self):
        """Crea HUD, comandi e attribuzione OSM alla risoluzione della finestra."""
        self.title_label = OnscreenText(
            text="", pos=(-1.72, 0.93), scale=0.037,
            fg=(1, 1, 1, 1), shadow=(0, 0, 0, 0.8),
            align=TextNode.ALeft, mayChange=True,
        )
        self.help_label = OnscreenText(
            text="WASD/frecce: muovi | M/1-6: mezzo | Spazio: turbo | Rotella: zoom | R: reset | T: texture | C: inclina | H: quote | V: verifica | F3: prestazioni",
            pos=(-1.72, -0.89), scale=0.031,
            fg=(1, 1, 1, 1), shadow=(0, 0, 0, 0.8), align=TextNode.ALeft,
        )
        self.attribution_label = OnscreenText(
            text=self.attribution_text(), pos=(-1.72, -0.96), scale=0.023,mayChange=True,
            fg=(1, 1, 1, 1), shadow=(0, 0, 0, 0.8), align=TextNode.ALeft,
        )

        self.limit_label = OnscreenText(
            text="", pos=(-1.72, .84), scale=.037, fg=(1, .72, .27, 1),
            shadow=(0, 0, 0, .9), align=TextNode.ALeft, mayChange=True,
        )

    def follow_player(self):
        """Trasferisce la posizione corrente alla camera, tenendo conto della modalita pixelata."""
        pixels = self.pixel_view.resolution[0] if self.pixel_view.enabled else None
        terrain=self.scene.terrain
        ground=self.terrain_height()
        if terrain is not None and not self.session.mode.overview:
            import numpy as np
            for _ in range(3):
                half=self.topdown.width*.6
                xs=np.abs(terrain.xs-self.player.x)<=half
                ys=np.abs(terrain.ys-self.player.y)<=half
                peak=float(terrain.heights[np.ix_(ys,xs)].max()) if xs.any() and ys.any() else ground
                safe=(peak-ground+self.camera_clearance()+25)*2*self.topdown.half_fov_tangent
                if safe<=self.topdown.width:break
                self.topdown.width=safe
        self.topdown.follow(self.player.x,self.player.y,pixels,ground_height=0 if self.session.mode.overview else ground,
                            surface_height=0 if self.session.mode.overview else ground)
        if hasattr(self.pixel_view,"update_camera"):self.pixel_view.update_camera(self.topdown.lens,self.topdown.width,self.session.mode.key)

    def apply_contour_visibility(self):
        """Applica la scelta anche alle scene pubblicate durante lo streaming."""
        for node in self.render.findAllMatches("**/terrain-contours"):
            show=self.contours_enabled and getattr(getattr(self,"session",None),"mode",MODES[0]).detail_level==0
            node.show() if show else node.hide()

    def toggle_contours(self):
        """Alterna le curve di quota; camera, geometrie e quote restano identiche."""
        self.contours_enabled=not self.contours_enabled
        self.apply_contour_visibility()

    def toggle_relief_camera(self):
        """Alterna la vista verticale e una lieve inclinazione per leggere fisicamente i rilievi."""
        if self.session.mode.overview:return
        self.topdown.relief_view=not self.topdown.relief_view
        self.follow_player()
        self.refresh_hud()

    def refresh_hud(self):
        """Mostra ampiezza della vista, risoluzione interna e velocita corrente."""
        width, height = self.pixel_view.resolution
        profile=self.session.road_levels.profiles.get(self.player.road_id)
        mode=" | Galleria" if profile and profile.road.tunnel else " | Ponte" if profile else ""
        self.title_label.setText(
            f"{'Vista rilievo' if self.topdown.relief_view else 'Vista dall alto'} | {self.topdown.width:.0f} m | "
            f"{width}x{height} | {self.session.mode.label} | {self.player.speed:.0f} m/s"
            +(f" | Quota: {self.player_height():.1f} m" if self.scene.terrain is not None or self.session.mode.airborne else "")+mode
        )

    def zoom(self, factor):
        """Applica il fattore di zoom rispettando i limiti della camera e aggiorna la visuale."""
        self.topdown.zoom(factor)
        self.follow_player()
        self.sync_player_visual()
        self.refresh_hud()

    def reset_zoom(self):
        """Ripristina lo zoom iniziale e riallinea camera e testo dell'HUD."""
        self.topdown.width=self.topdown.clamp_width(self.session.mode.view_width)
        self.follow_player()
        self.refresh_hud()

    def change_mode(self,key=None):
        """Comando del debugger: regole nel core, input e messaggio nel backend."""
        changed=self.session.select_mode(key)
        self.mode_message=self.session.message;self.mode_message_until=perf_counter()+5
        self.limit_label.setText(self.mode_message)
        if changed:
            self.base_speed=self.view_settings.player_speed if self.session.mode.key=='person' else self.session.mode.speed
            boost=self.view_settings.boost_multiplier if any(self.boost_keys.values()) else 1
            self.player.speed=self.base_speed*boost
            self.configure_mode_zoom()
            if self.session.mode.overview:self.topdown.relief_view=False
            self.topdown.width=self.topdown.clamp_width(self.session.mode.view_width)
            self.apply_detail_level()
            self.sync_player_visual();self.follow_player();self.refresh_hud()
        stream=getattr(self,'stream',None)
        if stream is not None and self.bootstrap_tile is not None:stream.dirty=True
        return changed

    def configure_mode_zoom(self):
        """Limiti coerenti con il LOD: una mappa nazionale non diventa una falsa via urbana."""
        mode=self.session.mode
        # Cambia il buffer solo passando fra viste locali e panoramiche.
        scale=3 if mode.overview else self.view_settings.pixel_scale
        if self.pixel_view.scale!=scale:
            self.pixel_view.scale=scale;self.pixel_view.set_enabled(True)
        self.topdown.minimum_width=mode.view_width*.35 if mode.overview else max(self.view_settings.min_view_width,(max(self.camera_clearance(),mode.clearance)+80)*2*self.topdown.half_fov_tangent)
        self.topdown.maximum_width=max(self.topdown.minimum_width,mode.max_view_width or (mode.view_width*2 if mode.airborne else self.view_settings.max_view_width))

    def apply_detail_level(self):
        """Cambia solo visibilita dei gruppi statici; non duplica o rigenera i chunk."""
        visual=getattr(self,'active_visuals',None) or getattr(self,'initial_visuals',None)
        if visual is not None and hasattr(visual,'set_detail_level'):
            visual.set_detail_level(self.session.mode.detail_level)
        self.apply_contour_visibility()

    def set_boost(self, key, pressed):
        """Aggiorna lo stato dei tasti turbo e la velocita della simulazione."""
        self.boost_keys[key] = pressed
        boost = self.view_settings.boost_multiplier if any(self.boost_keys.values()) else 1
        self.player.speed = self.base_speed * boost
        self.refresh_hud()

    def set_key(self, key, pressed):
        """Memorizza pressione o rilascio di un tasto di movimento."""
        self.keys[key] = pressed

    def check_position(self):
        """Stampa la posizione e verifica che il giocatore sia ancora in uno spazio libero."""
        free=self.session.position_is_free()
        print(
            f"Posizione: {self.player.x:.2f}, "
            f"{self.player.y:.2f}; libera: {free}"
        )

