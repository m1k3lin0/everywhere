"""Barriere statiche condivise da fisica e grafica, con varchi e livelli OSM."""
from dataclasses import replace
from functools import lru_cache
from shapely.geometry import LineString,Point,box,Polygon
from shapely.ops import unary_union,substring
from shapely.strtree import STRtree
from world_builder.models import Barrier


def lines(geometry):
    """Visita solo componenti lineari non degeneri dopo ritagli e differenze."""
    if geometry.geom_type=='LineString':
        if geometry.length>.05:yield geometry
    elif hasattr(geometry,'geoms'):
        for part in geometry.geoms:yield from lines(part)


class BarrierNetwork:
    """Indice dei segmenti solidi: i varchi vengono tagliati una volta, fuori dal frame."""
    def __init__(self,scene):
        """Legge le barriere mappate e crea protezioni stilizzate autostradali ed extraurbane."""
        bounds=box(*scene.bounds).buffer(40,quad_segs=1)
        roads=tuple(r for r in scene.roads if not r.bridge and
                    (not r.tunnel or r.tunnel_kind=='building_passage'))
        road_lines=[LineString(r.points) for r in roads]
        road_index=STRtree(road_lines)
        gates=list(scene.openings)
        gate_points=[Point(g.point) for g in gates]
        gate_index=STRtree(gate_points)
        mapped=[b for b in scene.barriers if b.kind=='guard_rail']
        mapped_lines=[LineString(b.points) for b in mapped]
        mapped_index=STRtree(mapped_lines)
        candidates=list(scene.barriers)
        buildings=tuple(getattr(scene,'buildings',()))
        city=unary_union([Polygon(b.outer,b.holes).buffer(40,quad_segs=2) for b in buildings]) if buildings else None
        motorway_ids={r.id for r in roads if r.highway in ('motorway','motorway_link')}
        for road,line in zip(roads,road_lines):
            motorway=road.highway in ('motorway','motorway_link')
            rural=road.highway in ('trunk','primary','secondary','tertiary','unclassified')
            if not (motorway or rural):continue
            axes=(line,)  # Ancora i varchi alla way originale, non al bordo del vicinato caricato.
            for axis in axes:
                if not motorway and axis.length<35:continue
                for side in (-1,1):
                    offset=axis.offset_curve(side*(road.width/2+.35),join_style=2)
                    for i,part in enumerate(lines(offset)):
                        nearby=mapped_index.query(part.buffer(2),predicate='intersects')
                        covered=[mapped_lines[int(j)].buffer(2) for j in nearby if mapped[int(j)].layer==road.layer]
                        remaining=(part,)
                        if covered and motorway:
                            # Completa anche il tratto autostradale rimasto scoperto
                            # quando il guardrail OSM descrive soltanto una parte del lato.
                            remaining=tuple(lines(part.difference(unary_union(covered))))
                        elif covered and part.intersection(unary_union(covered)).length>part.length*.6:continue
                        # Varchi stilizzati sulle sole protezioni extraurbane inferite.
                        # Le barriere realmente mappate, i muri e i burroni restano intatti.
                        pieces=remaining if motorway else tuple(substring(part,start,min(start+114,part.length)) for start in range(0,int(part.length)+1,120) if part.length-start>1)
                        for j,piece in enumerate(pieces):
                            visible=piece.intersection(bounds)
                            if not motorway and city is not None:visible=visible.difference(city)
                            for k,clipped in enumerate(lines(visible)):
                                candidates.append(Barrier(f'auto:{road.id}:{side}:{i}:{j}:{k}',tuple(clipped.coords),'guard_rail',.85,road.layer,True,road.id))
        runs=[]
        for barrier in candidates:
            line=LineString(barrier.points).intersection(bounds)
            if line.is_empty:continue
            if barrier.kind=='guard_rail' and not barrier.source_road:
                for index in road_index.query(line.buffer(20),predicate='intersects'):
                    road=roads[int(index)]
                    if road.id not in motorway_ids or road.layer!=barrier.layer:continue
                    corridor=road_lines[int(index)].buffer(road.width/2+3)
                    if line.intersection(corridor).length>=line.length*.8:
                        barrier=replace(barrier,source_road=road.id);break
            near_gates=gate_index.query(line.buffer(12),predicate='intersects')
            nearby=[gates[int(i)] for i in near_gates if gates[int(i)].layer==barrier.layer]
            cuts=[Point(g.point).buffer(g.width/2,quad_segs=4) for g in nearby
                  if g.passable and Point(g.point).distance(line)<.6]
            # Intersezioni vere allo stesso livello aprono gli accessi. Una strada
            # parallela o un ponte non devono cancellare il muro sottostante.
            for index in road_index.query(line.buffer(1),predicate='intersects'):
                road,axis=roads[int(index)],road_lines[int(index)]
                if road.id==barrier.source_road or road.layer!=barrier.layer:continue
                if barrier.source_road in motorway_ids and road.highway not in ("motorway","motorway_link"):continue
                crossing=axis.crosses(line)
                stair_end=False
                if road.highway=='steps' and not crossing:
                    for endpoint,neighbor in ((road.points[0],road.points[1]),(road.points[-1],road.points[-2])):
                        point=Point(endpoint)
                        if point.distance(line)>.3:continue
                        # Una scala parallela al muro non deve cancellarne un intero lato.
                        for component in lines(line):
                            if point.distance(component)>.3:continue
                            distance=component.project(point)
                            a=component.interpolate(max(0,distance-.2));b=component.interpolate(min(component.length,distance+.2))
                            tx,ty=neighbor[0]-endpoint[0],neighbor[1]-endpoint[1]
                            wx,wy=b.x-a.x,b.y-a.y
                            norm=(tx*tx+ty*ty)**.5*(wx*wx+wy*wy)**.5
                            if norm>0 and abs(tx*wx+ty*wy)/norm<.8:stair_end=True
                if not (crossing or stair_end):continue
                if any(not g.passable and Point(g.point).distance(axis)<g.width/2+.5 for g in nearby):continue
                cuts.append(axis.buffer(road.width/2+.25,cap_style=1,quad_segs=3))
            if cuts:line=line.difference(unary_union(cuts))
            for i,part in enumerate(lines(line)):
                runs.append(replace(barrier,id=f'{barrier.id}/run{i}',points=tuple(part.coords)))
        self.runs=tuple(runs)
        self.segments=[];self.levels=[]
        for run in runs:
            for p,q in zip(run.points,run.points[1:]):
                if p!=q:self.segments.append(LineString((p,q)));self.levels.append(run.layer)
        self.index=STRtree(self.segments)

    def free(self,start,end,radius,layer=0):
        """Controllo continuo del cerchio: impedisce di saltare una barriera anche col turbo."""
        if not self.segments:return True
        path=Point(start) if start==end else LineString((start,end))
        margin=radius+.09
        for index in self.index.query(box(path.bounds[0]-margin,path.bounds[1]-margin,
                                          path.bounds[2]+margin,path.bounds[3]+margin),predicate='intersects'):
            i=int(index)
            if self.levels[i]==layer and path.distance(self.segments[i])<=margin+1e-6:return False
        return True


@lru_cache(maxsize=4)
def _network(barriers,openings,roads,bounds,footprints):
    """Piccola cache neutrale per verifiche puntuali su scene non ancora preparate."""
    from types import SimpleNamespace
    return BarrierNetwork(SimpleNamespace(barriers=barriers,openings=openings,roads=roads,bounds=bounds,buildings=tuple(SimpleNamespace(outer=o,holes=h) for o,h in footprints)))


def network_for_scene(scene):
    """Riusa l'indice preparato; le scene senza barriere/autostrade non costruiscono nulla."""
    if scene.barrier_network is not None:return scene.barrier_network
    if not scene.barriers and not any(r.highway in ('motorway','motorway_link','trunk','primary','secondary','tertiary','unclassified') for r in scene.roads):return None
    return _network(scene.barriers,scene.openings,scene.roads,scene.bounds,tuple((b.outer,b.holes) for b in getattr(scene,"buildings",())))


def attach_infrastructure(scene):
    """Pubblica una sola rete coerente per collisioni, verifiche e chunk grafici."""
    network=network_for_scene(scene)
    return replace(scene,barrier_network=network,barrier_runs=network.runs) if network is not None else scene
