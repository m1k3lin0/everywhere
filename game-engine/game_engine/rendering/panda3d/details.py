"""Dettagli grafici sostituibili; nessuna modifica alle collisioni."""

from dataclasses import replace
from math import hypot
from zlib import crc32

from game_engine.rendering.panda3d.geometry import create_footprint
from game_engine.core.player import distance_to_segment, point_in_ring
from game_engine.rendering.panda3d.roads import create_mesh, road_faces
from game_engine.rendering.panda3d.textures import texture_mesh
from game_engine.core.terrain import drape_faces
from game_engine.core.road_styles import road_style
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
        yield from self.draw_roof_equipment()

    def mesh(self, name, faces, color, texture=None, tile_m=8,*,on_ground=True):
        """Crea un nodo grafico con colore e materiale all'interno della radice dei dettagli."""
        if not faces:
            return None
        if on_ground:faces=drape_faces(faces,getattr(self.view,"terrain",None))
        visual = self.root.attachNewNode(create_mesh(name, faces))
        visual.setColor(*color)
        if texture:
            texture_mesh(visual, self.textures.get(texture), tile_m)
        relief=getattr(self.view,"relief",None)
        if on_ground and relief is not None:relief.apply(visual,color)
        return visual

    def apply_materials(self):
        """Applica texture deterministiche a terreno, tetti e pareti mantenendo le coordinate nel mondo."""
        view = self.view
        if getattr(view,"terrain",None) is None:view.ground_visual.setColor(0.57, 0.55, 0.49, 1)
        texture_mesh(view.ground_visual, self.textures.get("ground"), 12)
        if hasattr(view, "roads_visual"):
            view.roads_visual.setColor(0.34, 0.35, 0.37, 1)
            texture_mesh(view.roads_visual, self.textures.get("asphalt"), 6)
        yield
        visuals = {child.getName(): child for child in view.buildings_root.getChildren()}
        tile_colors = ((0.72, 0.47, 0.33, 1), (0.64, 0.40, 0.29, 1), (0.70, 0.54, 0.39, 1))
        for building in view.scene.buildings:
            if building.id in getattr(view, "landmark_ids", ()):
                continue  # Il monumento ha gia materiali e copertura propri.
            seed = crc32(building.id.encode("utf-8"))
            flat = building.archetype in ("industrial", "highrise") or seed % 4 == 0
            for child in visuals[building.id].getChildren():
                if child.getName() == building.id:
                    texture_mesh(child, self.textures.get("roof_flat" if flat else "roof_tiles"), 8,
                                 anchor=(min(p[0] for p in building.outer), min(p[1] for p in building.outer)))
                    child.setColor(*(0.66, 0.67, 0.62, 1) if flat else tile_colors[seed % 3])
                else:
                    texture_mesh(child, self.textures.get("facade"), 8, facade=True)
            yield

    def draw_surfaces(self):
        """Disegna acqua, verde e piazze OSM con materiali sostituibili."""
        styles = {
            "green": ("grass", (0.37, 0.51, 0.27, 1), -0.025, 6),
            "squares": ("paving", (0.79, 0.75, 0.64, 1), -0.01, 6),
            "water": ("water", (0.29, 0.51, 0.62, 1), 0.0, 8),
        }
        for surface in sorted(self.view.scene.surfaces, key=lambda s: list(styles).index(s.layer)):
            name, color, height, tile_m = styles[surface.layer]
            visual = self.root.attachNewNode(surface_node(surface,getattr(self.view,"terrain",None)))
            visual.setZ(height)
            visual.setColor(*color)
            texture_mesh(visual, self.textures.get(name), tile_m)
            relief=getattr(self.view,"relief",None)
            if relief is not None and surface.layer!="water":relief.apply(visual,color)
            yield

    def draw_streets(self):
        """Aggiunge marciapiedi e segnaletica decorativa lungo le strade."""
        roads = self.view.scene.roads
        batch=5 if getattr(self.view,"terrain",None) is not None else 20
        for offset in range(0,len(roads),batch):
            curbs, markings = [], []
            for road in roads[offset:offset+batch]:
                style=road_style(road)
                if style.sidewalk and not road.bridge and not road.tunnel:
                    curbs.extend(road_faces(replace(road,width=road.width+2.0),getattr(self.view,"street_layout",None)))
                paint=road_markings(road)
                layout=getattr(self.view,"street_layout",None)
                if layout is not None and not (road.bridge or road.tunnel):paint=layout.markings(paint)
                levels=getattr(self.view,"road_levels",None)
                markings.extend(levels.faces(road,paint) if levels is not None else drape_faces(paint,getattr(self.view,"terrain",None)))
            visual = self.mesh(f"sidewalks-{offset}", curbs, (0.72, 0.70, 0.63, 1), "paving", 4)
            if visual is not None:
                visual.setZ(-0.012)
            self.mesh(f"road-markings-{offset}",markings,(.90,.87,.71,1),on_ground=False)
            yield

    def draw_roof_equipment(self):
        """Posiziona dettagli sui tetti senza farli cadere fuori dall'impronta o dentro i cortili."""
        buildings = self.view.scene.buildings
        for offset in range(0, len(buildings), 32):
            faces = []
            for building in buildings[offset:offset + 32]:
                if building.id in getattr(self.view, "landmark_ids", ()):
                    continue
                for x, y in rooftop_positions(building):
                    base=getattr(self.view,"building_bases",{}).get(building.id,0)
                    faces.extend(box_faces(x, y, base+building.height + 0.06))
                    self.detail_count += 1
            self.mesh(f"roof-equipment-{offset}", faces, (0.65, 0.68, 0.66, 1), "vent", 1.8,on_ground=False)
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
