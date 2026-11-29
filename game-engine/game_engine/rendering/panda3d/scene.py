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
from game_engine.core.road_levels import RoadLevels
from game_engine.core.road_styles import road_style
from game_engine.core.pedestrian import stair_faces
from .structures import build_structures
from .vegetation import build_vegetation
from .railways import build_railways
from .contours import build_contours
from .pedestrian import texture_stairs
from .infrastructure import build_furniture,build_barriers
from game_engine.core.ground_palette import ground_colors,PAVEMENT_COLOR
from game_engine.core.visual_theme import FOUNDATION_COLOR


class SceneVisuals:
    def __init__(self, render, scene, textures, *, landmark_renderer=None, context=None, lighting_terrain=None, profile_scene=None):
        """Prepara una radice grafica nascosta per costruire la prossima scena senza mostrare parti incomplete."""
        self.scene = scene
        self.context_scene = context or scene
        self.profile_scene = profile_scene or scene
        self.terrain=scene.terrain
        self.relief=ReliefLighting(lighting_terrain or self.terrain) if self.terrain is not None else None
        self.street_layout=StreetLayout(self.context_scene.buildings,bounds=scene.bounds)
        self.road_levels=RoadLevels(self.profile_scene)
        self.road_levels.terrain=self.terrain
        self.building_bases={b.id:building_base(b,self.profile_scene.terrain) for b in scene.buildings}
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
        from .landmarks import landmarks_for
        self.landmarks = landmark_renderer or landmarks_for(textures)
        self.landmark_ids = set()
        self.prototype_ids=set()
        from .building_prefabs import prefabs_for
        self.prefabs=prefabs_for(textures)

    def build_iter(self):
        """Costruisce i nodi grafici a piccoli gruppi e cede il controllo tra un gruppo e l'altro."""
        if self.terrain is not None:
            import numpy as np
            xx,yy=np.meshgrid(self.terrain.xs,self.terrain.ys)
            colors=ground_colors(self.context_scene,self.relief.field.height_at(xx,yy))
            ground=terrain_node(self.terrain,datum=0,colors=colors)
        else:ground=create_ground_node(self.scene)
        self.ground_visual = self.root.attachNewNode(ground)
        self.ground_visual.setZ(-0.05)
        if self.terrain is None:self.ground_visual.setColor(*PAVEMENT_COLOR)
        build_contours(self.root,self.terrain,self.scene.bounds)
        yield
        roads_root = self.root.attachNewNode("roads")
        from game_engine.rendering.panda3d.textures import texture_mesh
        # Una superficie per materiale, senza sovrapposizioni a incroci/raccordi.
        from .roads import ROAD_Z
        for style,faces in self.street_layout.surface_batches(self.scene.roads,ROAD_Z):
            if faces:
                faces=drape_faces(faces,self.terrain)
                visual=roads_root.attachNewNode(create_mesh("road-"+style.texture,faces))
                visual.setColor(*style.color);visual.setDepthOffset(2)
                texture_mesh(visual,self.textures.get(style.texture),6)
                if self.relief is not None:self.relief.apply(visual,style.color)
            yield
        for road in self.scene.roads:
            if not (road.bridge or road.tunnel or road.highway=='steps'):continue
            style=road_style(road)
            layout=None if road.bridge or road.tunnel else self.street_layout
            faces=stair_faces(road,layout) if road.highway=='steps' else road_faces(road,layout)
            faces=self.road_levels.faces(road,faces)
            if faces:
                visual=roads_root.attachNewNode(create_mesh("stairs-"+road.id if road.highway=='steps' else "special-road-"+road.id,faces))
                visual.setColor(*style.color);visual.setDepthOffset(3)
                if road.highway=='steps':texture_stairs(visual,road,self.textures.get("steps"))
                else:texture_mesh(visual,self.textures.get(style.texture),6)
                if self.relief is not None:self.relief.apply(visual,style.color)
            yield
        yield from build_barriers(self)
        yield from build_structures(self.root,self.road_levels)
        yield from build_railways(self.root,self.scene,self.textures,self.relief,profile_scene=self.profile_scene)

        for building in self.scene.buildings:
            visual = self.buildings_root.attachNewNode(building.id)
            base=self.building_bases[building.id]
            visual.setZ(base)
            if self.relief is not None:
                shade=self.relief.building_shade(building)
                visual.setColorScale(shade,shade,shade,1)
            if self.terrain is not None:
                foundation=self.foundation_root.attachNewNode(foundation_node(building,self.terrain,base))
                foundation.setColor(*FOUNDATION_COLOR)
            custom = self.prefabs.place(visual,building,0) is not None
            if custom:self.prototype_ids.add(building.id)
            if not custom and self.landmarks.supports(building):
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
        yield from build_vegetation(self.root,self.scene,textures=self.textures)
        yield from build_furniture(self)
        # Materiali statici condivisi vengono uniti per ridurre le draw call.
        for group in (self.buildings_root,self.foundation_root,self.shadow_root,self.outline_root,roads_root,self.urban.surfaces_root,self.urban.street_root,self.urban.roof_root):
            group.flattenStrong()
            yield
        # Buffer e triangoli intermedi servono solo alla costruzione. I chunk
        # riusati conservano le mesh finali, senza trattenere una seconda copia CPU.
        self.street_layout.cache.clear()

    def set_detail_level(self,level):
        """LOD statico reversibile: preserva superfici, acqua e geometria principale."""
        if self.urban is not None:
            for node,visible in ((self.urban.roof_root,level==0),(self.urban.street_root,level==0)):
                node.show() if visible else node.hide()
        for pattern,visible in (('**/street-furniture',level==0),('**/physical-barriers',level==0),('**/vegetation',level<2),
                                ('**/shadows',level<2),('**/roof-lines',level<2),('**/foundations',level<2)):
            for node in self.root.findAllMatches(pattern):node.show() if visible else node.hide()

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
