"""Piani grafici per tile: invalidazione locale e finestre DEM, senza Panda3D."""
from dataclasses import dataclass,replace,fields,is_dataclass
from hashlib import sha256
import json
import numpy as np
from world_builder.geo import GeoFrame
from .visual_theme import PALETTE_VERSION


def intersects(points,bounds,margin=0):
    """Test economico delle bounding box, conservando intere le geometrie OSM."""
    if not points:return False
    xs,ys=zip(*points)
    l,b,r,t=bounds
    return max(xs)>=l-margin and min(xs)<=r+margin and max(ys)>=b-margin and min(ys)<=t+margin


def terrain_window(terrain,bounds,margin):
    """Copia soltanto le celle DEM necessarie, con almeno una cella attorno ai bordi."""
    if terrain is None:return None
    l,b,r,t=bounds
    def span(values,low,high):
        start=max(0,min(len(values)-2,int(np.searchsorted(values,low))-1))
        stop=min(len(values),max(start+2,int(np.searchsorted(values,high))+2))
        return slice(start,stop)
    ix,iy=span(terrain.xs,l-margin,r+margin),span(terrain.ys,b-margin,t+margin)
    return replace(terrain,xs=terrain.xs[ix].copy(),ys=terrain.ys[iy].copy(),heights=terrain.heights[iy,ix].copy())


def canonical(value):
    """Ignora il rumore submillimetrico delle conversioni, mantenendo stabili le chiavi."""
    if isinstance(value,float):return round(value,3)
    if isinstance(value,dict):return {k:canonical(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [canonical(v) for v in value]
    if is_dataclass(value):return {f.name:canonical(getattr(value,f.name)) for f in fields(value)}
    return value


@dataclass(frozen=True)
class VisualChunk:
    """Contratto neutrale del pezzo renderizzabile e del contesto necessario ai suoi bordi."""
    key: str
    tile: tuple
    scene: object
    context: object
    lighting_terrain: object
    profile_scene: object


def profile_components(values):
    """Raggruppa solo ponti/gallerie connessi: un ponte lontano non invalida tutte le tile."""
    from shapely.geometry import LineString
    from shapely.strtree import STRtree
    roads=[v for v in values if v.bridge or v.tunnel]
    if not roads:return ()
    lines=[LineString(v.points) for v in roads];parents=list(range(len(roads)))
    def root(i):
        """Trova e comprime la componente connessa di un tratto speciale."""
        while parents[i]!=i:parents[i]=parents[parents[i]];i=parents[i]
        return i
    pairs=STRtree(lines).query(lines,predicate='intersects')
    for i,j in zip(*pairs):
        i,j=int(i),int(j)
        if (roads[i].tunnel,roads[i].layer)==(roads[j].tunnel,roads[j].layer):parents[root(i)]=root(j)
    groups={}
    for i,road in enumerate(roads):groups.setdefault(root(i),[]).append(road)
    return tuple(tuple(group) for group in groups.values())


class VisualChunkPlanner:
    """Prepara firme e ritagli sul worker CPU; il backend decide come conservarne la grafica."""
    def attach(self,scene):
        """Una modifica fuori dal contesto di una tile non invalida la sua geometria."""
        frame=GeoFrame.for_tile(scene.reference_tile)
        plans=[]
        halo=max(170,max((b.height*.7+10 for b in scene.buildings),default=0))
        connected={name:profile_components(getattr(scene,name)) for name in ("roads","railways")}
        for tile in scene.tiles:
            bounds=frame.bounds_for(tile)
            context={name:tuple(sorted((v for v in getattr(scene,name)
                       if intersects(v.points if hasattr(v,'points') else (v.point,) if hasattr(v,'point') else v.outer,bounds,halo)),key=lambda v:v.id))
                     for name in ('buildings','roads','railways','surfaces','street_objects','barrier_runs')}
            # Ponti e gallerie contigui possono proseguire fuori dal contesto locale:
            # includerli nella firma impedisce profili obsoleti quando arriva un'estremita.
            profiles={name:tuple(v for group in connected[name]
                                 if any(intersects(r.points,bounds,halo) for r in group) for v in group)
                      for name in ('roads','railways')}
            coverage=tuple(v for v in scene.playable_polygons if intersects(v.outer,bounds))
            terrain=terrain_window(scene.terrain,bounds,60)
            light=terrain_window(scene.terrain,bounds,900)
            params={'recipe':1,'palette':PALETTE_VERSION,'tile':tile,'reference':scene.reference_tile,
                    'coverage':list(sorted(coverage,key=lambda v:v.id)),
                    'features':{k:list(sorted(vs,key=lambda v:v.id)) for k,vs in context.items()},
                    'profiles':{k:list(sorted(vs,key=lambda v:v.id)) for k,vs in profiles.items()}}
            digest=sha256(json.dumps(canonical(params),sort_keys=True,separators=(',',':')).encode())
            if light is not None:
                for building in context['buildings']:
                    digest.update(np.asarray(scene.terrain.height_at(*np.array(building.outer).T),dtype=np.float32).tobytes())
                for array in (light.xs,light.ys,light.heights):digest.update(array.tobytes())
                # Anche le quote degli estremi dei profili entrano nella firma.
                for values in profiles.values():
                    for value in sorted(values,key=lambda v:v.id):
                        digest.update(np.asarray(scene.terrain.height_at(*np.array(value.points).T),dtype=np.float32).tobytes())
            local=replace(scene,**context,bounds=bounds,loaded_bounds=(bounds,),tiles=(tile,),
                          terrain=terrain,playable_polygons=coverage,barriers=(),openings=(),barrier_network=None,visual_chunks=())
            drawing={name:tuple(v for v in context[name] if intersects(
                     v.points if hasattr(v,'points') else (v.point,) if hasattr(v,'point') else v.outer,bounds,
                     max(3,getattr(v,'width',0)/2,getattr(v,'height',0)*.7))) for name in context}
            # Il contesto colora il suolo e ritaglia le strade; solo i volumi vicini
            # al riquadro vengono costruiti. Il backend ritaglia le porzioni ai bordi.
            draw=replace(local,**drawing)
            profile_scene=replace(scene,roads=profiles['roads'],railways=profiles['railways'],buildings=(),surfaces=(),barriers=(),barrier_runs=(),street_objects=(),openings=(),barrier_network=None,visual_chunks=())
            plans.append(VisualChunk(digest.hexdigest(),tile,draw,local,light,profile_scene))
        return replace(scene,visual_chunks=tuple(plans))
