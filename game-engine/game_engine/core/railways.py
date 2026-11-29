"""Geometrie ferroviarie neutrali: massicciata, rotaie e coordinate texture stabili."""
from dataclasses import replace
from math import hypot
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString,Point,box
from shapely.ops import unary_union
from shapely.strtree import STRtree
from .road_levels import RoadLevels


def polygon_parts(geometry):
    """Ignora linee residue ed emette solo aree da triangolare."""
    if geometry.geom_type=="Polygon":yield geometry
    elif hasattr(geometry,"geoms"):
        for part in geometry.geoms:yield from polygon_parts(part)


def faces_at(geometry,height):
    """Triangola le superfici ferroviarie mantenendo i vuoti del ritaglio."""
    return [tuple((x,y,height) for x,y in list(t.exterior.coords)[:3])
            for p in polygon_parts(geometry) if p.area>1e-8
            for t in constrained_delaunay_triangles(p).geoms]


class RailwayLayout:
    """Prepara solo la parte caricata dei binari, conservando i profili completi agli estremi."""
    def __init__(self,scene,*,profile_scene=None):
        """Riusa i profili dei ponti/gallerie e indicizza gli attraversamenti a raso."""
        profile_scene=profile_scene or scene
        self.levels=RoadLevels(replace(profile_scene,roads=tuple(r.as_road() for r in profile_scene.railways)))
        self.levels.terrain=scene.terrain
        self.coverage=unary_union([box(*b) for b in (scene.loaded_bounds or (scene.bounds,))])
        self.roads=[r for r in scene.roads if not r.bridge and not r.tunnel]
        self.lines=[LineString(r.points) for r in self.roads]
        self.tree=STRtree(self.lines)

    def bed(self,track):
        """La massicciata si interrompe sull'asfalto ai passaggi a livello; le rotaie continuano."""
        line=LineString(track.points)
        area=line.buffer(track.width/2,cap_style=2,quad_segs=3).intersection(self.coverage)
        if not track.bridge and not track.tunnel:
            indices=self.tree.query(area,predicate="intersects")
            masks=[self.lines[int(i)].buffer(self.roads[int(i)].width/2,cap_style=2)
                   for i in indices if self.roads[int(i)].layer==track.layer]
            if masks:area=area.difference(unary_union(masks))
        return self.levels.faces(track.as_road(),faces_at(area,.04))

    def rails(self,track):
        """Due strisce sottili seguono lo scartamento, anche nei tratti curvi."""
        line=LineString(track.points)
        faces=[]
        for side in (-1,1):
            offset=line.offset_curve(side*track.gauge/2,join_style=2)
            area=offset.buffer(.105,cap_style=2,quad_segs=2).intersection(self.coverage)
            faces.extend(faces_at(area,.12))
        return self.levels.faces(track.as_road(),faces)


def track_uv(track,positions):
    """U attraversa il binario e V segue la distanza dalla sua origine OSM: le traversine non scorrono."""
    line=LineString(track.points)
    result=[]
    for x,y,*_ in positions:
        distance=line.project(Point(x,y))
        center=line.interpolate(distance)
        before=line.interpolate(max(0,distance-.25))
        after=line.interpolate(min(line.length,distance+.25))
        dx,dy=after.x-before.x,after.y-before.y
        length=max(.00001,hypot(dx,dy))
        lateral=((x-center.x)*(-dy)+(y-center.y)*dx)/length
        result.append((.5+lateral/track.width,distance/.65))
    return result
