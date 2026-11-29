"""Camera verticale con prospettiva: nessuna modifica alla simulazione."""

from math import radians, tan

from panda3d.core import PerspectiveLens


class TopDownCamera:
    def __init__(self, camera, camera_node, aspect, settings, highest_roof):
        """Imposta prospettiva verticale, limiti di zoom e quota minima sopra i tetti."""
        self.camera = camera
        self.settings = settings
        self.relief_view=False
        self.half_fov_tangent = tan(radians(settings.horizontal_fov / 2))
        # Evita di portare la camera dentro gli edifici quando si avvicina.
        safe_width = (highest_roof + 25.0) * 2 * self.half_fov_tangent
        self.minimum_width = max(settings.min_view_width, safe_width)
        self.maximum_width = max(settings.max_view_width, self.minimum_width)
        self.width = self.clamp_width(settings.view_width)

        self.lens = PerspectiveLens()
        self.lens.setAspectRatio(aspect)
        self.lens.setFov(settings.horizontal_fov)
        self.lens.setNearFar(1, max(5000, highest_roof * 10))
        camera_node.setLens(self.lens)
        # La camera guarda lungo -Z; il nord rimane in alto.
        self.camera.setHpr(0, -90, 0)

    def clamp_width(self, width):
        """Limita l'ampiezza della vista mantenendo la camera sopra l'edificio piu alto."""
        return max(self.minimum_width, min(self.maximum_width, width))

    def zoom(self, factor):
        """Applica il fattore di zoom rispettando i limiti della camera e aggiorna la visuale."""
        self.width = self.clamp_width(self.width * factor)

    def reset(self):
        """Ripristina l'ampiezza iniziale della camera rispettando il limite di altezza corrente."""
        self.width = self.clamp_width(self.settings.view_width)

    def follow(self, x, y, horizontal_pixels=None,ground_height=0,surface_height=None):
        """Centra la camera verticalmente sul giocatore mantenendo il nord verso l'alto."""
        if horizontal_pixels and self.settings.snap_camera:
            # Passi di un pixel al suolo per limitare lo scintillio della mappa.
            step = self.width / horizontal_pixels
            x = round(x / step) * step
            y = round(y / step) * step

        altitude = self.width / (2 * self.half_fov_tangent)
        # Un near plane proporzionato alla quota conserva precisione fra asfalto,
        # marciapiedi e segnaletica separati di pochi centimetri.
        self.lens.setNearFar(max(1,altitude*.05),max(5000,(altitude+abs(ground_height)+1500)*2))
        if surface_height is not None:altitude=max(altitude,surface_height-ground_height+50)
        tilt=25 if self.relief_view else 0
        self.camera.setPos(x,y-altitude*tan(radians(tilt)),altitude+ground_height)
        self.camera.setHpr(0,-90+tilt,0)
