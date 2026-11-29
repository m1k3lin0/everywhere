"""Vegetazione decorativa stabile: pochi archetipi, nessun database botanico esterno."""
from dataclasses import dataclass
from math import floor,cos,radians
from zlib import crc32
from shapely.geometry import Polygon,Point,LineString,box
from shapely.strtree import STRtree

@dataclass(frozen=True)
class TreeInstance:
    """Posa metrica di un modello condiviso, esportabile a qualunque motore."""
    kind:str
    x:float
    y:float
    z:float
    size:float
    rotation:float


def choose_kind(surface,lat,height,seed):
    """Preferisce leaf_type e coltura; quota e latitudine sono soltanto ripieghi stilistici."""
    tags=dict(surface.tags)
    if surface.kind in ("scrub","heath"):return "shrub"
    text=" ".join(str(v).lower() for v in tags.values())
    if "olive" in text or "olea" in text:return "olive"
    if "pinea" in text:return "stone_pine"
    if any(genus in text for genus in ("pinus","picea","abies","larix")):return "conifer"
    if any(genus in text for genus in ("quercus","fagus","betula","acer","populus")):return "broadleaf"
    if tags.get("leaf_type")=="needleleaved":return "conifer"
    if tags.get("leaf_type")=="broadleaved":return "broadleaf"
    if tags.get("leaf_type")=="mixed":return "conifer" if seed%2 else "broadleaf"
    if height>950:return "conifer"
    if lat<42.5 and height<700 and seed%3==0:return "stone_pine"
    return "broadleaf"


def vegetation(scene,limit=650):
    """Distribuisce sul verde OSM, escludendo case e strade; non aggiunge collisioni."""
    from world_builder.geo import GeoFrame
    frame=GeoFrame.for_tile(scene.reference_tile)
    obstacles=[Polygon(p.outer,p.holes).buffer(2) for b in scene.buildings for p in b.collision_shapes]
    obstacles.extend(LineString(r.points).buffer(r.width/2+3) for r in scene.roads if not r.tunnel)
    obstacles.extend(LineString(r.points).buffer(r.width/2+3) for r in scene.railways if not r.tunnel)
    tree=STRtree(obstacles)
    loaded=box(*scene.bounds)
    allowed={"forest","wood","orchard","park","garden","scrub","heath"}
    candidates={}
    for surface in scene.surfaces:
        if surface.layer!="green" or surface.kind not in allowed:continue
        poly=Polygon(surface.outer,surface.holes)
        if not poly.is_valid:continue
        area=poly.intersection(loaded)
        if area.is_empty:continue
        left,bottom,right,top=area.bounds
        south,west=frame.geographic(left,bottom);north,east=frame.geographic(right,top)
        spacing=27 if surface.kind in ("forest","wood","orchard") else 42
        dy=spacing/111132
        for row in range(floor(south/dy),floor(north/dy)+1):
            lat=(row+.5)*dy
            dx=spacing/(111320*max(.1,cos(radians(lat))))
            for column in range(floor(west/dx),floor(east/dx)+1):
                seed=crc32(f"{spacing}/{row}/{column}".encode())
                lon=(column+.25+(seed%1000)/2000)*dx
                latitude=lat+(((seed>>10)%1000)/1000-.5)*dy*.45
                x,y=frame.project(latitude,lon)
                # Intervallo semiaperto: un centro sul bordo appartiene a una sola tile.
                if not (scene.bounds[0]<=x<scene.bounds[2] and scene.bounds[1]<=y<scene.bounds[3]):continue
                point=Point(x,y)
                if not area.covers(point) or len(tree.query(point,predicate="intersects")):continue
                z=float(scene.terrain.height_at(x,y)) if scene.terrain is not None else 0
                kind=choose_kind(surface,latitude,z,seed)
                size=.80+(seed%600)/1000
                candidates[(spacing,row,column)]=(seed,TreeInstance(kind,x,y,z,size,seed%360))
    # Numero massimo fisso; selezione spaziale vicino al centro per evitare foreste
    # enormi fuori schermo. Le celle geografiche impediscono spostamenti al rebase.
    cx,cy=(scene.bounds[0]+scene.bounds[2])/2,(scene.bounds[1]+scene.bounds[3])/2
    instances=[value[1] for value in candidates.values()]
    instances.sort(key=lambda t:(t.x-cx)**2+(t.y-cy)**2)
    return tuple(instances[:limit])
