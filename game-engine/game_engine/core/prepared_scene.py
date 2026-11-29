"""Assemblaggio leggero di pacchetti pronti: niente parsing OSM o costruzione mesh."""
from dataclasses import replace
import numpy as np
from world_builder.models import WorldScene
from world_builder.prepared import CATEGORIES,PreparedVisualChunk,transform_scene
from world_builder.terrain.surface import TerrainPatch
from .collision import CollisionWorld
from .barriers import network_from_runs
from .navigation import navigation_for

def stitch_terrain(scenes,frame):
    """Copia griglie gia campionate e allineate; non legge o interpola i DEM sorgente."""
    patches=[s.terrain for s in scenes if s.terrain is not None]
    if not patches:return None
    first=patches[0];sx=float(first.xs[1]-first.xs[0]);sy=float(first.ys[1]-first.ys[0])
    left=min(t.xs[0] for t in patches);bottom=min(t.ys[0] for t in patches)
    columns=round((max(t.xs[-1] for t in patches)-left)/sx)+1
    rows=round((max(t.ys[-1] for t in patches)-bottom)/sy)+1
    if rows*columns>4_000_000:raise ValueError('Vicinato preparato troppo grande in RAM')
    values=np.full((rows,columns),np.nan,np.float32)
    for t in patches:
        x=round((t.xs[0]-left)/sx);y=round((t.ys[0]-bottom)/sy);h,w=t.heights.shape
        values[y:y+h,x:x+w]=t.heights
    # Eventuali buchi appartengono a tile non caricate/non percorribili. La
    # camera usa solo una continuazione ai bordi, mai una falsa nuova copertura.
    for row in values:
        valid=np.isfinite(row)
        if valid.any() and not valid.all():row[:]=np.interp(np.arange(columns),np.flatnonzero(valid),row[valid])
    known=np.flatnonzero(np.isfinite(values[:,0]))
    for j in np.flatnonzero(~np.isfinite(values[:,0])):values[j]=values[known[np.argmin(abs(known-j))]]
    return TerrainPatch(frame,left+np.arange(columns)*sx,bottom+np.arange(rows)*sy,values,first.attribution)

def combine_prepared(provider,sources,frame):
    """Allinea istanze, ricrea solo gli indici di ricerca fisici e pubblica lo snapshot."""
    scenes=[];plans=[];categories={name:{} for name in CATEGORIES}
    for source in sources:
        local=source['prepared_scene'];scene,transform=transform_scene(local,frame);scenes.append(scene)
        tile=local.reference_tile
        plans.append(PreparedVisualChunk(provider.id+'/'+ '/'.join(map(str,tile)),tile,scene,local,transform,source['entry']))
        for name in CATEGORIES:
            for obj in getattr(scene,name):categories[name].setdefault(obj.id,obj)
    if not scenes:raise ValueError('Nessun chunk pronto disponibile')
    bounds=tuple(s.bounds for s in scenes)
    overall=(min(b[0] for b in bounds),min(b[1] for b in bounds),max(b[2] for b in bounds),max(b[3] for b in bounds))
    scene=WorldScene(frame.tile,(frame.lat,frame.lon),overall,tuple(categories.pop('buildings').values()),scenes[0].attribution,
                     **{name:tuple(v.values()) for name,v in categories.items()},loaded_bounds=bounds,
                     tiles=tuple(s.reference_tile for s in (v['prepared_scene'] for v in sources)),
                     terrain=stitch_terrain(scenes,frame),visual_chunks=tuple(plans))
    scene=replace(scene,barrier_network=network_from_runs(scene.barrier_runs))
    world=CollisionWorld(scene);navigation_for(scene,world)
    return frame,scene,world
