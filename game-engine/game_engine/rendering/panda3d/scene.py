"""Costruzione incrementale di una scena nascosta, poi pubblicazione atomica."""

from panda3d.core import LineSegs, TransparencyAttrib

from game_engine.rendering.panda3d.geometry import create_footprint
from game_engine.rendering.panda3d.geometry import create_walls, ROOF_COLOR
from game_engine.rendering.panda3d.roads import create_mesh, create_ground_node, road_faces
from game_engine.rendering.panda3d.details import UrbanDetails
from game_engine.rendering.panda3d.settings import GROUND_COLOR, SHADOW_COLOR, ROOF_EDGE_COLOR
from game_engine.rendering.panda3d.landmarks import PandaLandmarkRenderer
from game_engine.core.terrain import drape_faces,building_base
from .terrain_surfaces import surface_node,foundation_node
from .terrain import terrain_node
from game_engine.core.streets import StreetLayout
from .relief import ReliefLighting


class SceneVisuals:
    def __init__(self, render, scene, textures, *, landmark_renderer=None):
        """Prepara una radice grafica nascosta per costruire la prossima scena senza mostrare parti incomplete."""
        self.scene = scene
        self.terrain=scene.terrain
        self.relief=ReliefLighting(self.terrain) if self.terrain is not None else None
        self.street_layout=StreetLayout(scene.buildings)
        self.building_bases={b.id:building_base(b,self.terrain) for b in scene.buildings}
        self.root = render.attachNewNode("streamed-world")
        self.root.hide()
        self.root.setLightOff()
        self.root.setTwoSided(True)
        # UrbanDetails usa questa facciata senza dipendere dall'applicazione.
        self.render = self.root
        self.textures = textures
        self.buildings_root = self.root.attachNewNode("buildings")
        self.foundation_root=self.root.attachNewNode("foundations")
        self.shadow_root = self.root.attachNewNode("shadows")
        self.outline_root = self.root.attachNewNode("roof-lines")
        self.shadow_root.setColor(*SHADOW_COLOR)
        self.shadow_root.setTransparency(TransparencyAttrib.MAlpha)
        self.shadow_root.setDepthWrite(False)
        self.shadow_root.setTextureOff(100)
        self.urban = None
        self.landmarks = landmark_renderer or PandaLandmarkRenderer()
        self.landmark_ids = set()

    def build_iter(self):
        """Costruisce i nodi grafici a piccoli gruppi e cede il controllo tra un gruppo e l'altro."""
        ground=terrain_node(self.terrain,datum=0) if self.terrain is not None else create_ground_node(self.scene)
        self.ground_visual = self.root.attachNewNode(ground)
        self.ground_visual.setZ(-0.05)
        if self.terrain is None:self.ground_visual.setColor(*GROUND_COLOR)
        roads_root = self.root.attachNewNode("roads")
        from game_engine.rendering.panda3d.textures import texture_mesh
        road_batch=5 if self.terrain is not None else 20
        for offset in range(0, len(self.scene.roads),road_batch):
            faces = [face for road in self.scene.roads[offset:offset + road_batch] for face in road_faces(road,self.street_layout)]
            if faces:
                visual = roads_root.attachNewNode(create_mesh("road-batch", drape_faces(faces,self.terrain)))
                visual.setColor(0.34, 0.35, 0.37, 1)
                texture_mesh(visual, self.textures.get("asphalt"), 6)
                if self.relief is not None:self.relief.apply(visual,(.34,.35,.37,1))
            yield

        for building in self.scene.buildings:
            visual = self.buildings_root.attachNewNode(building.id)
            base=self.building_bases[building.id]
            visual.setZ(base)
            if self.relief is not None:
                shade=self.relief.building_shade(building)
                visual.setColorScale(shade,shade,shade,1)
            if self.terrain is not None:
                foundation=self.foundation_root.attachNewNode(foundation_node(building,self.terrain,base))
                foundation.setColor(.62,.57,.50,1)
            custom = False
            if self.landmarks.supports(building):
                try:
                    yield from self.landmarks.build_iter(visual, building)
                    self.landmark_ids.add(building.id)
                    custom = True
                except Exception as error:
                    print(f"[monumento] {building.name or building.id}: {error}; uso il modello generico")
            if not custom:
                visual.attachNewNode(create_walls(building))
                roof = visual.attachNewNode(create_footprint(building))
                roof.setZ(building.height)
                roof.setColor(*ROOF_COLOR)

            outlines = LineSegs("roof-edge")
            outlines.setThickness(1)
            outlines.setColor(*ROOF_EDGE_COLOR)
            sides = []
            dx, dy, z = building.height * 0.55, -building.height * 0.35, 0.04
            for ring in (building.outer, *building.holes):
                if not custom:
                    outlines.moveTo(*ring[0], building.height + 0.03)
                    for x, y in (*ring[1:], ring[0]):
                        outlines.drawTo(x, y, building.height + 0.03)
                for i, (x1, y1) in enumerate(ring):
                    x2, y2 = ring[(i + 1) % len(ring)]
                    a, b = (x1, y1, z), (x2, y2, z)
                    c, d = (x2 + dx, y2 + dy, z), (x1 + dx, y1 + dy, z)
                    sides.extend(((a, b, c), (a, c, d)))
            outline=self.outline_root.attachNewNode(outlines.create())
            outline.setZ(base)
            shadow=self.shadow_root.attachNewNode(surface_node(building,self.terrain,offset=z,shift=(dx,dy)))
            self.shadow_root.attachNewNode(create_mesh("shadow-sides", drape_faces(sides,self.terrain)))
            yield

        self.urban = UrbanDetails(self, self.textures, defer=True)
        yield from self.urban.build_iter()
        # Materiali statici condivisi vengono uniti per ridurre le draw call.
        for group in (self.buildings_root,self.foundation_root,self.shadow_root,self.outline_root,roads_root,self.urban.root):
            group.flattenStrong()
            yield

    def close(self):
        """Rilascia le risorse possedute dal componente e annulla eventuali lavori attivi."""
        if self.urban is not None:
            self.urban.root.removeNode()
            self.urban.view = None
            self.urban = None
        for name in ("buildings_root","foundation_root","shadow_root","outline_root","ground_visual"):
            node = getattr(self, name, None)
            if node is not None and not node.isEmpty():
                node.removeNode()
        self.root.removeNode()
        self.street_layout.cache.clear()
