"""Passaggio grafico sostituibile: bassa risoluzione e ingrandimento nearest."""

from direct.filter.FilterManager import FilterManager
from panda3d.core import AntialiasAttrib, FrameBufferProperties, Texture, TextureStage


class PixelView:
    def __init__(self, window, camera, scale=4):
        """Prepara il filtro grafico e il framebuffer che verra ingrandito con nearest."""
        if not isinstance(scale, int) or scale < 1:
            raise ValueError("La scala dei pixel deve essere un intero positivo")
        self.window = window
        self.camera = camera
        self.scale = scale
        self.manager = None
        self.quad = None
        self.texture = None
        self.enabled = False

    @property
    def resolution(self):
        """Restituisce la risoluzione del framebuffer usato per l'effetto pixelato."""
        divisor = self.scale if self.enabled else 1
        return (
            max(1, self.window.getXSize() // divisor),
            max(1, self.window.getYSize() // divisor),
        )

    def set_enabled(self, enabled):
        """Attiva o disattiva il framebuffer a bassa risoluzione con ingrandimento nearest."""
        self.close()
        if not enabled:
            return

        width = max(1, self.window.getXSize() // self.scale)
        height = max(1, self.window.getYSize() // self.scale)
        self.texture = Texture("pixel-world")
        self.texture.setMinfilter(Texture.FTNearest)
        self.texture.setMagfilter(Texture.FTNearest)
        self.texture.setWrapU(Texture.WMClamp)
        self.texture.setWrapV(Texture.WMClamp)

        self.manager = FilterManager(
            self.window, self.camera, forcex=width, forcey=height,
        )
        properties = FrameBufferProperties()
        properties.setMultisamples(0)
        self.quad = self.manager.renderSceneInto(
            colortex=self.texture, fbprops=properties,
        )
        if self.quad is None:
            self.close()
            raise RuntimeError("Impossibile creare il buffer per la visuale pixelata")
        # FilterManager applica un colore dimostrativo: ripristiniamo il bianco.
        self.quad.setColor(1, 1, 1, 1)
        # Alcuni driver allocano 512x256 per un buffer 320x180.
        # Mostriamo soltanto la parte effettivamente disegnata della texture.
        self.quad.setTexScale(
            TextureStage.getDefault(),
            width / self.texture.getXSize(),
            height / self.texture.getYSize(),
        )
        self.quad.setAntialias(AntialiasAttrib.MNone)
        self.enabled = True

    def close(self):
        """Rilascia le risorse possedute dal componente e annulla eventuali lavori attivi."""
        if self.manager is not None:
            self.manager.cleanup()
            self.manager.ignoreAll()
            self.manager = None
        if self.quad is not None:
            self.quad.removeNode()
            self.quad = None
        self.texture = None
        self.enabled = False
