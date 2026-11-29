"""LOD urbano da elicottero: terreno rado, masse edilizie e strade, senza arredi."""
from dataclasses import replace
from panda3d.core import LineSegs
from game_engine.core.road_levels import RoadLevels
from game_engine.core.terrain import building_base
from game_engine.core.triangulation import footprint_triangles
from game_engine.core.ground_palette import ground_colors,PAVEMENT_COLOR
from .terrain import terrain_node
from .terrain_surfaces import surface_node
from .roads import create_mesh,create_ground_node,road_faces
from .settings import ROOF_COLORS

class AerialMaterials:
    """Facciata compatibile: questo LOD usa colori e nessuna texture minuta."""
    def __init__(self):
        """Conserva la preferenza T quando si ritorna al dettaglio pedonale."""
        self.enabled=True
    def toggle(self):
        """Cambia la preferenza senza creare materiali o texture aggiuntive."""
        self.enabled=not self.enabled

class AerialSceneVisuals:
    """Costruttore economico sostituibile: non costruisce dettagli per poi nasconderli."""
    def __init__(self,render,scene,textures,**kwargs):
        """Conserva geometrie e quote reali; non genera scale, alberi, ombre o mobili."""
        self.aerial=True
        self.scene=scene;self.root=render.attachNewNode('helicopter-world');self.root.hide()
        self.root.setLightOff();self.root.setTwoSided(True)
        self.textures=textures
        self.urban=AerialMaterials();self.road_levels=RoadLevels(scene);self.closed=False

    def build_iter(self):
        """Cede il frame fra gruppi; riunisce tetti e pareti in pochi batch per colore."""
        import numpy as np
        terrain=self.scene.terrain
        if terrain is not None:
            xs=np.linspace(terrain.xs[0],terrain.xs[-1],max(2,len(terrain.xs)//4))
            ys=np.linspace(terrain.ys[0],terrain.ys[-1],max(2,len(terrain.ys)//4))
            xx,yy=np.meshgrid(xs,ys)
            patch=replace(terrain,xs=xs,ys=ys,heights=terrain.height_at(xx,yy))
            colors=ground_colors(replace(self.scene,terrain=patch))
            node=self.root.attachNewNode(terrain_node(patch,datum=0,colors=colors))
        else:
            node=self.root.attachNewNode(create_ground_node(self.scene));node.setColor(*PAVEMENT_COLOR)
        node.setZ(-.5);yield
        for surface in self.scene.surfaces:
            if surface.layer not in ('water','green'):continue
            node=surface_node(surface,terrain,bounds=self.scene.bounds,offset=.2)
            if node is not None:
                view=self.root.attachNewNode(node)
                from game_engine.core.nature_style import water_color
                view.setColor(*(water_color(surface) if surface.layer=='water' else (.34,.80,.20,1)))
            yield
        roadfaces=[]
        for road in self.scene.roads:
            if road.tunnel:continue
            profile=self.road_levels.profiles.get(road.id)
            for face in road_faces(road):
                roadfaces.append(tuple((x,y,z+(profile.height_at(x,y) if profile else float(terrain.height_at(x,y)) if terrain is not None else 0)+.3) for x,y,z in face))
        if roadfaces:self.root.attachNewNode(create_mesh('roads',roadfaces)).setColor(.29,.30,.30,1)
        yield
        # Le barriere fisiche restano visibili anche durante l'anteprima a terra.
        lines=LineSegs('preview-barriers');lines.setColor(.14,.15,.16,1);lines.setThickness(2)
        for run in self.scene.barrier_runs:
            for j,(x,y) in enumerate(run.points):
                z=(float(terrain.height_at(x,y)) if terrain is not None else 0)+.8
                if j==0:lines.moveTo(x,y,z)
                else:lines.drawTo(x,y,z)
        if self.scene.barrier_runs:self.root.attachNewNode(lines.create())
        yield
        roofs=[[] for _ in range(3)];walls=[]
        for i,building in enumerate(self.scene.buildings):
            if self.textures is not None:
                from .building_prefabs import prefabs_for
                if prefabs_for(self.textures).place(self.root,building,building_base(building,terrain)) is not None:
                    if i%30==0:yield
                    continue
            if self.textures is not None:
                from .landmarks import landmarks_for
                from game_engine.core.standard_buildings import is_distinctive
                renderer=landmarks_for(self.textures)
                ready=renderer.supports(building) and (renderer.cached(building) or
                    building.landmark.model in ('four_rivers','fountain','statue','obelisk','arch'))
                if is_distinctive(building) and ready:
                    node=self.root.attachNewNode(building.id);node.setZ(building_base(building,terrain))
                    yield from renderer.build_iter(node,building)
                    continue
            ground=building_base(building,terrain)
            for volume in building.parts or (building,):
                base=ground+volume.min_height;top=ground+volume.height
                for triangle in footprint_triangles(volume.outer,volume.holes):
                    roofs[i%3].append(tuple((x,y,top) for x,y in triangle))
                for ring in (volume.outer,*volume.holes):
                    for a,b in zip(ring,(*ring[1:],ring[0])):
                        p=(a[0],a[1],base);q=(b[0],b[1],base);r=(b[0],b[1],top);s=(a[0],a[1],top)
                        walls.extend(((p,q,r),(p,r,s)))
            if i%50==0:yield
        if walls:self.root.attachNewNode(create_mesh('walls',walls)).setColor(.72,.62,.44,1)
        for i,faces in enumerate(roofs):
            if faces:self.root.attachNewNode(create_mesh('roofs',faces)).setColor(*ROOF_COLORS[i%len(ROOF_COLORS)])
            yield

    def set_detail_level(self,level):
        """Tutti i batch di questo LOD sono gia essenziali."""
        pass

    def close(self):
        """Rilascia solo la radice di questa risorsa condivisa."""
        if not self.closed:self.root.removeNode();self.closed=True
