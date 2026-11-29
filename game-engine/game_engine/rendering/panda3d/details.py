"""Dettagli grafici sostituibili; nessuna modifica alle collisioni."""

from dataclasses import replace
from math import hypot,ceil
from panda3d.core import LineSegs
from zlib import crc32

from game_engine.rendering.panda3d.geometry import create_footprint
from game_engine.core.player import distance_to_segment, point_in_ring
from game_engine.rendering.panda3d.roads import create_mesh, road_faces
from game_engine.rendering.panda3d.textures import texture_mesh
from game_engine.core.terrain import drape_faces
from game_engine.core.building_style import building_style
from game_engine.core.pedestrian import surface_edge_batches
from game_engine.core.road_styles import road_style
from game_engine.core.visual_theme import (
    PAVEMENT_COLOR,SIDEWALK_COLOR,SQUARE_COLOR,GRASS_COLOR,WATER_COLOR,
    ROAD_MARKING_COLOR,ROAD_COLORS,URBAN_EDGE_COLOR,
)
from .terrain_surfaces import surface_node


def strip_faces(start, end, width, z):
    """Crea triangoli per una striscia piana usata da marciapiedi e segnaletica."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    if not length:
        return []
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    a = (start[0] + nx, start[1] + ny, z)
    b = (start[0] - nx, start[1] - ny, z)
    c = (end[0] - nx, end[1] - ny, z)
    d = (end[0] + nx, end[1] + ny, z)
    return [(a, b, c), (a, c, d)]


def road_markings(road):
    """Segnaletica stilizzata, non una ricostruzione dei segni stradali OSM."""
    if not road_style(road).markings:
        return []
    faces = []
    travelled = 0.0
    period, dash = 5.0, 2.0
    for start, end in zip(road.points, road.points[1:]):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = hypot(dx, dy)
        if not length:
            continue
        offset = 0.0
        while offset < length:
            phase = (travelled + offset) % period
            remaining = (dash - phase) if phase < dash else (period - phase)
            advance = min(max(remaining, 1e-6), length - offset)
            if phase < dash and advance > 1e-6:
                a = (start[0] + dx * offset / length, start[1] + dy * offset / length)
                b = (start[0] + dx * (offset + advance) / length,
                     start[1] + dy * (offset + advance) / length)
                faces.extend(strip_faces(a, b, 0.32, 0.031))
            offset += advance
        travelled += length
    return faces


def rooftop_positions(building):
    """Piccoli impianti, posati solo dove l'intera base sta dentro il tetto."""
    xs, ys = zip(*building.outer)
    left, bottom, right, top = min(xs), min(ys), max(xs), max(ys)
    seed = crc32(building.id.encode("utf-8"))
    count = 1 + seed % 3
    positions = []
    for fy in (0.5, 0.3, 0.7):
        for fx in (0.5, 0.3, 0.7):
            x, y = left + (right - left) * fx, bottom + (top - bottom) * fy
            if not point_in_ring(x, y, building.outer):
                continue
            if any(point_in_ring(x, y, ring) for ring in building.holes):
                continue
            if any(
                distance_to_segment(x, y, point, ring[(i + 1) % len(ring)]) < 1.4
                for ring in (building.outer, *building.holes)
                for i, point in enumerate(ring)
            ):
                continue
            if any(hypot(x - px, y - py) < 3 for px, py in positions):
                continue
            positions.append((x, y))
            if len(positions) == count:
                return positions
    return positions


def box_faces(x, y, z, width=1.8, depth=1.2, height=0.7):
    """Genera le facce di un piccolo volume decorativo per gli impianti sui tetti."""
    a, b = (x - width / 2, y - depth / 2, z), (x + width / 2, y - depth / 2, z)
    c, d = (x + width / 2, y + depth / 2, z), (x - width / 2, y + depth / 2, z)
    upper = [(p[0], p[1], z + height) for p in (a, b, c, d)]
    faces = [(upper[0], upper[1], upper[2]), (upper[0], upper[2], upper[3])]
    for i, point in enumerate((a, b, c, d)):
        nxt = (a, b, c, d)[(i + 1) % 4]
        up, up_next = upper[i], upper[(i + 1) % 4]
        faces.extend(((point, nxt, up_next), (point, up_next, up)))
    return faces


class UrbanDetails:
    def __init__(self, view, textures, *, defer=False):
        """Prepara il gruppo dei dettagli e permette di costruirlo subito o in modo incrementale."""
        self.view = view
        self.textures = textures
        self.root = view.render.attachNewNode("urban-details")
        self.root.setLightOff()
        self.root.setTwoSided(True)
        self.surfaces_root=self.root.attachNewNode("surface-materials")
        self.street_root=self.root.attachNewNode("street-details")
        self.roof_root=self.root.attachNewNode("roof-details")
        self.enabled = True
        self.detail_count = 0
        if not defer:
            for _ in self.build_iter():
                pass

    def build_iter(self):
        """Costruisce i nodi grafici a piccoli gruppi e cede il controllo tra un gruppo e l'altro."""
        yield from self.apply_materials()
        yield from self.draw_surfaces()
        yield from self.draw_streets()
        yield from self.draw_surface_edges()
        yield from self.draw_roof_equipment()

    def mesh(self, name, faces, color, texture=None, tile_m=8,*,on_ground=True,parent=None):
        """Crea un nodo grafico con colore e materiale all'interno della radice dei dettagli."""
        if not faces:
            return None
        if on_ground:faces=drape_faces(faces,getattr(self.view,"terrain",None))
        visual = (parent or self.street_root).attachNewNode(create_mesh(name, faces))
        visual.setColor(*color)
        if texture:
            texture_mesh(visual, self.textures.get(texture), tile_m)
        relief=getattr(self.view,"relief",None)
        if on_ground and relief is not None:relief.apply(visual,color)
        return visual

    def apply_materials(self):
        """Applica texture deterministiche a terreno, tetti e pareti mantenendo le coordinate nel mondo."""
        view = self.view
        flat=getattr(view,"terrain",None) is None
        if flat:view.ground_visual.setColor(*PAVEMENT_COLOR)
        texture_mesh(view.ground_visual,self.textures.get("ground"),16 if flat else 12)
        if hasattr(view, "roads_visual"):
            view.roads_visual.setColor(*ROAD_COLORS["major"])
            texture_mesh(view.roads_visual, self.textures.get("asphalt"), 6)
        yield
        visuals = {child.getName(): child for child in view.buildings_root.getChildren()}
        for building in view.scene.buildings:
            if building.id in getattr(view, "landmark_ids", ()) or building.id in getattr(view,"prototype_ids",()):
                continue  # Il monumento ha gia materiali e copertura propri.
            style = building_style(building)
            for child in visuals[building.id].getChildren():
                if child.getName() == building.id:
                    texture_mesh(child, self.textures.get(style.roof), 8,
                                 anchor=(min(p[0] for p in building.outer), min(p[1] for p in building.outer)))
                    child.setColor(*style.roof_color)
                else:
                    texture_mesh(child,self.textures.get(style.facade),style.bay_width,facade=True,
                                 storey_m=style.storey_height)
                    child.setColorScale(*style.wall_color)
            yield

    def draw_surfaces(self):
        """Disegna acqua, verde e piazze OSM con materiali sostituibili."""
        styles = {
            "green": ("grass", GRASS_COLOR, -0.025, 6),
            "squares": ("paving", SQUARE_COLOR, -0.01, 6),
            "water": ("water", WATER_COLOR, 0.0, 8),
        }
        for surface in sorted(self.view.scene.surfaces, key=lambda s: list(styles).index(s.layer)):
            name, color, height, tile_m = styles[surface.layer]
            if surface.layer=="water":
                from game_engine.core.nature_style import water_color
                color=water_color(surface)
            l,b,r,t=self.view.scene.bounds
            visual = self.surfaces_root.attachNewNode(surface_node(surface,getattr(self.view,"terrain",None),
                                                          bounds=(l-1,b-1,r+1,t+1)))
            visual.setZ(height)
            visual.setColor(*color)
            texture_mesh(visual, self.textures.get(name), tile_m)
            relief=getattr(self.view,"relief",None)
            if relief is not None and surface.layer!="water":relief.apply(visual,color)
            if surface.layer in ('green','squares'):
                # Le coste sono contornate dal filtro colore, senza disegnare i
                # bordi artificiali dei settori marini. Parchi e piazze hanno bordi reali.
                outline=LineSegs('surface-black-outline');outline.setColor(0,0,0,1);outline.setThickness(1)
                terrain=getattr(self.view,'terrain',None)
                from shapely.geometry import LineString,box
                from game_engine.core.barriers import lines
                clip=box(l-1,b-1,r+1,t+1)
                for ring in (surface.outer,*surface.holes):
                    boundary=LineString((*ring,ring[0])).intersection(clip)
                    for part in lines(boundary):
                        points=tuple(part.coords)
                        for start,end in zip(points,points[1:]):
                            count=max(1,ceil(hypot(end[0]-start[0],end[1]-start[1])/15))
                            for j in range(count+1):
                                x=start[0]+(end[0]-start[0])*j/count;y=start[1]+(end[1]-start[1])*j/count
                                z=(float(terrain.height_at(x,y)) if terrain is not None else 0)+.18
                                if j==0:outline.moveTo(x,y,z)
                                else:outline.drawTo(x,y,z)
                self.surfaces_root.attachNewNode(outline.create())
            yield

    def draw_streets(self):
        """Aggiunge marciapiedi e segnaletica decorativa lungo le strade."""
        roads = self.view.scene.roads
        from shapely.geometry import LineString
        from shapely.ops import unary_union
        from .roads import ROAD_Z
        all_roads=unary_union([LineString(r.points).buffer(r.width/2,quad_segs=3)
                              for r in roads if not (r.bridge or r.tunnel)])
        batch=5 if getattr(self.view,"terrain",None) is not None else 20
        for offset in range(0,len(roads),batch):
            curbs, markings = [], []
            for road in roads[offset:offset+batch]:
                style=road_style(road)
                sidewalk=style.sidewalk
                if road.highway in ('trunk','primary','secondary','tertiary','unclassified'):
                    layout=getattr(self.view,'street_layout',None)
                    sidewalk=layout is not None and layout.urban_frontage(road)
                if sidewalk and not road.bridge and not road.tunnel:
                    layout=getattr(self.view,"street_layout",None)
                    ring=LineString(road.points).buffer(road.width/2+1,quad_segs=3).difference(all_roads)
                    if layout is not None:curbs.extend(layout.triangles(layout.cut(ring),ROAD_Z-.012))
                paint=road_markings(road)
                layout=getattr(self.view,"street_layout",None)
                if layout is not None and not (road.bridge or road.tunnel):paint=layout.markings(paint)
                levels=getattr(self.view,"road_levels",None)
                markings.extend(levels.faces(road,paint) if levels is not None else drape_faces(paint,getattr(self.view,"terrain",None)))
            visual = self.mesh(f"sidewalks-{offset}", curbs, SIDEWALK_COLOR, "paving", 4)
            if visual is not None:
                visual.setZ(-0.012)
            paint=self.mesh(f"road-markings-{offset}",markings,ROAD_MARKING_COLOR,on_ground=False)
            if paint is not None:paint.setDepthOffset(4)
            yield

    def draw_surface_edges(self):
        """Raggruppa bordure statiche; il limite per tile contiene preparazione e draw call."""
        scene=getattr(self.view,"context_scene",self.view.scene)
        for i,faces in enumerate(surface_edge_batches(scene,getattr(self.view,"street_layout",None))):
            self.mesh(f"urban-edges-{i}",faces,URBAN_EDGE_COLOR)
            yield

    def draw_roof_equipment(self):
        """Posiziona dettagli sui tetti senza farli cadere fuori dall'impronta o dentro i cortili."""
        buildings = self.view.scene.buildings
        for offset in range(0, len(buildings), 32):
            faces = []
            for building in buildings[offset:offset + 32]:
                if building.id in getattr(self.view, "landmark_ids", ()) or building.id in getattr(self.view,"prototype_ids",()):
                    continue
                if not building_style(building).equipment:continue
                for x, y in rooftop_positions(building):
                    base=getattr(self.view,"building_bases",{}).get(building.id,0)
                    faces.extend(box_faces(x, y, base+building.height + 0.06))
                    self.detail_count += 1
            self.mesh(f"roof-equipment-{offset}", faces, (0.65, 0.68, 0.66, 1), "vent", 1.8,on_ground=False,parent=self.roof_root)
            yield

    def toggle(self):
        """Attiva o disattiva materiali e dettagli grafici senza modificare la scena fisica."""
        self.enabled = not self.enabled
        if self.enabled:
            self.view.render.clearTexture()
            self.root.show()
        else:
            self.view.render.setTextureOff(100)
            self.root.hide()
