"""Formato neutrale dei chunk pronti: dati fisici, riferimenti mesh e istanze."""
from dataclasses import asdict,replace,dataclass
from pathlib import Path
import json,numpy as np
from zipfile import BadZipFile
from shapely.geometry import shape,Point
from data_store.area_package import PackageIndex,inside,FORMAT,VERSION
from data_store.memory import MemoryCache
from .models import WorldScene,Building,BuildingPart,Road,Railway,Surface,StreetObject,Barrier,Opening,PreparedRoadProfile
from .landmarks.catalog import LandmarkAppearance
from .geo import GeoFrame,tile_at
from .terrain.surface import TerrainPatch

CATEGORIES={'buildings':Building,'roads':Road,'railways':Railway,'surfaces':Surface,'playable_polygons':Surface,'street_objects':StreetObject,'barriers':Barrier,'openings':Opening,'barrier_runs':Barrier,'road_profiles':PreparedRoadProfile}

def freeze(value):
    """Rende immutabili anelli, tag e parametri letti dal JSON."""
    return tuple(freeze(v) for v in value) if isinstance(value,list) else value

def scene_document(scene):
    """Salva strutture gia classificate, senza oggetti del motore o indici ricostruibili."""
    result={k:[asdict(v) for v in getattr(scene,k)] for k in CATEGORIES}
    for name in ('reference_tile','origin_latlon','bounds','attribution','loaded_bounds','tiles'):result[name]=getattr(scene,name)
    result['terrain_attribution']=scene.terrain.attribution if scene.terrain is not None else None
    return result

def scene_read(document,arrays):
    """Ripristina i dati immutabili; nessuna classificazione, triangolazione o lettura DEM."""
    values={}
    for name,cls in CATEGORIES.items():
        entries=[]
        for original in document.get(name,[]):
            row={k:freeze(v) for k,v in original.items()}
            if cls is Building:
                row['parts']=tuple(BuildingPart(**{k:freeze(v) for k,v in p.items()}) for p in original.get('parts',[]))
                recipe=original.get('landmark')
                row['landmark']=LandmarkAppearance(**{k:freeze(v) for k,v in recipe.items()}) if recipe else None
            entries.append(cls(**row))
        values[name]=tuple(entries)
    for name in ('reference_tile','origin_latlon','bounds','attribution','loaded_bounds','tiles'):values[name]=freeze(document[name])
    if document.get('terrain_attribution'):
        values['terrain']=TerrainPatch(GeoFrame.for_tile(values['reference_tile']),arrays['terrain_xs'],arrays['terrain_ys'],arrays['terrain_heights'],document['terrain_attribution'])
    return WorldScene(**values)

def transform_scene(scene,frame):
    """Applica solo una trasformazione affine ai dati pronti nel riferimento del giocatore."""
    source=GeoFrame.for_tile(scene.reference_tile);sx=frame.kx/source.kx;sy=frame.ky/source.ky
    dx,dy=frame.project(source.lat,source.lon)
    def point(p):return (p[0]*sx+dx,p[1]*sy+dy)
    def item(obj):
        changes={}
        for attr in ('outer','points'):
            if hasattr(obj,attr):changes[attr]=tuple(point(p) for p in getattr(obj,attr))
        if hasattr(obj,'holes'):changes['holes']=tuple(tuple(point(p) for p in ring) for ring in obj.holes)
        if hasattr(obj,'point'):changes['point']=point(obj.point)
        if isinstance(obj,Building):changes['parts']=tuple(item(p) for p in obj.parts)
        return replace(obj,**changes)
    values={name:tuple(item(v) for v in getattr(scene,name)) for name in CATEGORIES}
    values.update(reference_tile=frame.tile,origin_latlon=(frame.lat,frame.lon),bounds=frame.bounds_for(scene.reference_tile),loaded_bounds=(frame.bounds_for(scene.reference_tile),),barrier_network=None)
    if scene.terrain is not None:
        t=scene.terrain;values['terrain']=replace(t,frame=frame,xs=t.xs*sx+dx,ys=t.ys*sy+dy)
    return replace(scene,**values), (sx,sy,dx,dy)

@dataclass(frozen=True)
class PreparedVisualChunk:
    """Contratto grafico portabile: coordinate locali, trasformazione e file finalizzati."""
    key:str
    tile:tuple
    scene:object
    local_scene:object
    transform:tuple
    entry:dict

class PreparedProvider:
    """Sorgente in sola lettura: non apre PBF, HGT, cache temporanee o rete."""
    offline_only=True
    prepared=True
    def __init__(self,path,settings=None):
        path=Path(path).resolve();self.path=path/'manifest.json' if path.is_dir() else path
        self.root=self.path.parent;self.metadata=json.loads(self.path.read_text(encoding='utf-8'))
        if self.metadata.get('format')!=FORMAT or self.metadata.get('version')!=VERSION or not self.metadata.get('complete'):raise ValueError('Pacchetto incompleto o non supportato: ripeti prepare_area.py')
        self.name=self.metadata['name'];self.id=self.metadata['id'];self.dataset=self
        self.coverage=shape(self.metadata['coverage']);self.index=PackageIndex(inside(self.root,self.metadata['index']))
        self.cache=MemoryCache(128);self.cache_stats={'bytes':0,'removed':0};self.closed=False
    def available(self,tile):
        """Solo le tile realmente presenti sono disponibili; nessun fallback al PBF."""
        return self.index.has(tile)
    def contains(self,lat,lon):
        """Rifiuta la partenza o discesa fuori dal pacchetto preparato."""
        return self.coverage.covers(Point(lon,lat)) and self.available(tile_at(lat,lon))
    def seed(self,tile):
        """Carica dati gia pronti e conserva una LRU limitata dei soli chunk recenti."""
        tile=tuple(tile)
        if not self.available(tile):return None
        if tile not in self.cache:
            entry=self.index.entry(tile);path=inside(self.root,entry['mesh'])
            try:
                with np.load(path,allow_pickle=False) as arrays:scene=scene_read(self.index.scene(tile),arrays)
            except (OSError,ValueError,KeyError,EOFError,BadZipFile) as error:raise ValueError(f'Chunk preparato corrotto {tile}: ripeti la preparazione con --force') from error
            self.cache[tile]={'z':tile[0],'x':tile[1],'y':tile[2],'prepared_scene':scene,'entry':entry}
            self.cache.trim()
        self.cache.move_to_end(tile);return self.cache[tile]
    def fetch(self,tile,protected=()):
        """Lo streaming esegue soltanto letture locali indicizzate."""
        chunk=self.seed(tile)
        if chunk is None:raise ValueError('Zona non preparata')
        return {'chunk':chunk,'cache':self.cache_stats}
    def snapshot(self,sources,frame):
        """Assembla dati fisici e riferimenti grafici pronti, lasciando il rendering al frontend."""
        from game_engine.core.prepared_scene import combine_prepared
        return combine_prepared(self,sources,frame)
    def close(self):
        """Chiude il database una sola volta; nessun sorgente viene modificato."""
        if not self.closed:self.index.close();self.closed=True
