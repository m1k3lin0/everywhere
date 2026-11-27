"""Backend Panda3D: finestra, input e presentazione della simulazione."""
from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import AntialiasAttrib, ClockObject, TextNode, loadPrcFileData
from game_engine.core.session import GameSession
from game_engine.core.player import can_stand
from .camera import TopDownCamera
from .pixels import PixelView
from .geometry import create_player_marker
from .scene import SceneVisuals
from .textures import TextureLibrary
from .settings import VIEW, GROUND_COLOR

loadPrcFileData("", "window-title OSM World\nwin-size 1280 720\nwin-fixed-size true\nsync-video true")


class PandaRenderer(ShowBase):
    """Traduce scene e input in chiamate Panda3D; la fisica resta in GameSession."""

    def __init__(self, scene, settings=VIEW):
        """Crea finestra, scena iniziale e collegamenti ai comandi del giocatore."""
        super().__init__()
        self.scene = scene
        self.view_settings = settings
        self.disableMouse()
        self.setBackgroundColor(*GROUND_COLOR[:3])
        self.render.setAntialias(AntialiasAttrib.MNone)
        self.configure_camera()
        self.draw_labels()
        self.textures = TextureLibrary()
        self.initial_visuals = SceneVisuals(self.render, scene, self.textures)
        for _ in self.initial_visuals.build_iter():
            pass
        self.initial_visuals.root.show()
        self.urban = self.initial_visuals.urban
        self.session = GameSession(scene)
        self.player = self.session.player
        self.player_visual = self.render.attachNewNode(create_player_marker())
        self.player_visual.setColor(1.0, .25, .15, 1)
        self.player_visual.setRenderModeThickness(settings.marker_pixels)
        self.player_visual.setLightOff()
        self.player_visual.setDepthTest(False)
        self.player_visual.setDepthWrite(False)
        self.player_visual.setBin("fixed", 50)
        self.sync_player_visual()
        self.pixel_view = PixelView(self.win, self.cam, settings.pixel_scale)
        self.pixel_view.set_enabled(True)
        self.clock = ClockObject.getGlobalClock()
        self.base_speed = settings.player_speed
        self.player.speed = self.base_speed
        self.keys = {key: False for key in ("w", "a", "s", "d", "arrow_up", "arrow_down", "arrow_left", "arrow_right")}
        self.boost_keys = {key: False for key in ("shift", "lshift", "rshift")}
        for key in self.keys:
            self.accept(key, self.set_key, [key, True])
            self.accept(key + "-up", self.set_key, [key, False])
        for key in self.boost_keys:
            self.accept(key, self.set_boost, [key, True])
            self.accept(key + "-up", self.set_boost, [key, False])
        for key, factor in (("wheel_up", .85), ("page_up", .85), ("wheel_down", 1/.85), ("page_down", 1/.85)):
            self.accept(key, self.zoom, [factor])
        self.accept("r", self.reset_zoom)
        self.accept("p", self.toggle_pixels)
        self.accept("v", self.check_position)
        self.accept("escape", self.userExit)
        self.follow_player()
        self.refresh_hud()
        self.taskMgr.add(self.update_player, "update-player")

    @property
    def collision_world(self):
        """Espone l'attuale componente di collisione della simulazione."""
        return self.session.world

    def sync_player_visual(self):
        """Trasferisce la posizione in metri del giocatore al suo indicatore."""
        self.player_visual.setPos(self.player.x, self.player.y, self.terrain_height()+.2)

    def terrain_height(self):
        """Legge la quota grafica; il giocatore e le collisioni conservano coordinate XY."""
        terrain=self.scene.terrain
        return float(terrain.height_at(self.player.x,self.player.y)) if terrain is not None else 0.0

    def camera_clearance(self):
        """Mantiene lo zoom urbano; i rilievi vengono controllati solo nella zona visibile."""
        return max((b.height for b in self.scene.buildings),default=0)

    def attribution_text(self):
        """Accompagna il mondo con i crediti dei dati realmente utilizzati."""
        return self.scene.attribution+(" | "+self.scene.terrain.attribution if self.scene.terrain is not None else "")

    def update_player(self, task):
        """Legge i tasti, aggiorna la simulazione e segue il giocatore ogni frame."""
        if not self.win.getProperties().getForeground():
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
        if self.scene.terrain is not None:self.refresh_hud()
        return task.cont

    def destroy(self):
        """Libera framebuffer e nodi iniziali prima di chiudere Panda3D."""
        if hasattr(self, "pixel_view"):
            self.pixel_view.close()
        if hasattr(self, "initial_visuals"):
            self.initial_visuals.close()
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
            text="WASD/frecce: muovi | Shift: turbo | Rotella: zoom | R: reset | P: pixel | T: texture | V: verifica",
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
        if terrain is not None:
            import numpy as np
            for _ in range(3):
                half=self.topdown.width*.6
                xs=np.abs(terrain.xs-self.player.x)<=half
                ys=np.abs(terrain.ys-self.player.y)<=half
                peak=float(terrain.heights[np.ix_(ys,xs)].max()) if xs.any() and ys.any() else ground
                safe=(peak-ground+self.camera_clearance()+25)*2*self.topdown.half_fov_tangent
                if safe<=self.topdown.width:break
                self.topdown.width=safe
        self.topdown.follow(self.player.x, self.player.y, pixels,ground_height=self.terrain_height())

    def refresh_hud(self):
        """Mostra ampiezza della vista, risoluzione interna e velocita corrente."""
        width, height = self.pixel_view.resolution
        self.title_label.setText(
            f"Vista dall'alto | {self.topdown.width:.0f} m | "
            f"{width}x{height} | {self.player.speed:.0f} m/s"
            +(f" | Quota: {self.terrain_height():.1f} m" if self.scene.terrain is not None else "")
        )

    def zoom(self, factor):
        """Applica il fattore di zoom rispettando i limiti della camera e aggiorna la visuale."""
        self.topdown.zoom(factor)
        self.follow_player()
        self.refresh_hud()

    def reset_zoom(self):
        """Ripristina lo zoom iniziale e riallinea camera e testo dell'HUD."""
        self.topdown.reset()
        self.follow_player()
        self.refresh_hud()

    def toggle_pixels(self):
        """Alterna resa pixelata e piena risoluzione mantenendo leggibile il puntino."""
        self.pixel_view.set_enabled(not self.pixel_view.enabled)
        multiplier = 1 if self.pixel_view.enabled else self.view_settings.pixel_scale
        self.player_visual.setRenderModeThickness(
            self.view_settings.marker_pixels * multiplier,
        )
        self.follow_player()
        self.refresh_hud()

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
        free = can_stand(
            self.scene,
            self.player.x,
            self.player.y,
            self.player.radius,
        )
        print(
            f"Posizione: {self.player.x:.2f}, "
            f"{self.player.y:.2f}; libera: {free}"
        )

