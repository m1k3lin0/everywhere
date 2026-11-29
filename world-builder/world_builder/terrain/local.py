"""Composizione della sorgente DEM e della cache delle anteprime, senza rete."""

from data_store.terrain_cache import TerrainCache
from world_builder.geo import GeoFrame,tile_at
from .hgt import HgtSource
from .surface import TerrainPatch,sample_patch


def open_elevation(*,folder=None,dataset=None):
    """Preferisce un dataset esplicito, altrimenti il catalogo Italia o la cartella locale."""
    from data_store.paths import DEFAULT_ELEVATION_DATASET
    if folder is not None and dataset is not None:
        raise ValueError("Scegli --dem-folder oppure --elevation-dataset")
    if dataset is not None:return HgtSource(dataset=dataset)
    if folder is not None:return HgtSource(folder)
    if DEFAULT_ELEVATION_DATASET.is_file():return HgtSource(dataset=DEFAULT_ELEVATION_DATASET)
    return HgtSource()


def attach_terrain(scene,*,source=None,cache=None):
    """Prepara il suolo nel riferimento della scena, lasciando immutata ogni geometria OSM."""
    from dataclasses import replace
    import numpy as np
    frame=GeoFrame.for_tile(scene.reference_tile)
    left,bottom,right,top=scene.bounds
    for building in scene.buildings:
        xs,ys=zip(*building.outer)
        left,bottom=min(left,min(xs)),min(bottom,min(ys))
        right,top=max(right,max(xs)),max(top,max(ys))
    # I binari ordinari sono ritagliati sui chunk caricati: non occorre
    # campionare un lungo asse ferroviario fuori schermo. Solo ponti e gallerie
    # richiedono le quote degli imbocchi completi.
    for road in (*scene.roads,*(r for r in scene.railways if r.bridge or r.tunnel)):
        xs,ys=zip(*road.points)
        left,bottom=min(left,min(xs)),min(bottom,min(ys))
        right,top=max(right,max(xs)),max(top,max(ys))
    # La griglia resta ancorata al riferimento, non al centro della finestra:
    # aggiungere una tile conserva vertici, quote e diagonali del suolo esistente.
    margin=max(1000,max((b.height*.7 for b in scene.buildings),default=0)+90)
    spacing=30
    while (max(right-left,top-bottom)+2*margin)/spacing>400:spacing*=2
    xs=np.arange(np.floor((left-margin)/spacing),np.ceil((right+margin)/spacing)+1)*spacing
    ys=np.arange(np.floor((bottom-margin)/spacing),np.ceil((top+margin)/spacing)+1)*spacing
    source=source or open_elevation()
    cache=cache or TerrainCache()
    files=sorted(p for p in source.folder.glob("*.hgt*") if p.name.endswith((".hgt",".hgt.gz")))
    allowed=getattr(source,"allowed_tiles",None)
    key=cache.key({"recipe":"scene-grid-v1","reference":scene.reference_tile,
                   "bounds":[float(xs[0]),float(ys[0]),float(xs[-1]),float(ys[-1])],"spacing":spacing,
                   "sources":[(str(p.resolve()),p.stat().st_size,p.stat().st_mtime_ns) for p in files],
                   "allowed_tiles":sorted(allowed) if allowed is not None else None})
    arrays=cache.load(key)
    if arrays is None:
        xx,yy=np.meshgrid(xs,ys)
        heights=np.asarray(source.sample(frame.lat+yy/frame.ky,(frame.lon+xx/frame.kx+180)%360-180),dtype=np.float32)
        cache.save(key,xs=xs,ys=ys,heights=heights)
    else:xs,ys,heights=(arrays[k] for k in ("xs","ys","heights"))
    terrain=TerrainPatch(frame,xs,ys,heights,source.attribution)
    return replace(scene,terrain=terrain)



def load_patch(lat,lon,width=8000,spacing=60,*,source=None,cache=None):
    """Riusa la griglia se i DEM locali non sono cambiati; altrimenti campiona l'area."""
    source=source or open_elevation()
    cache=cache or TerrainCache()
    files=sorted(p for p in source.folder.glob("*.hgt*") if p.name.endswith((".hgt",".hgt.gz")))
    fingerprint=[(str(p.resolve()),p.stat().st_size,p.stat().st_mtime_ns) for p in files]
    allowed=getattr(source,"allowed_tiles",None)
    key=cache.key({"lat":lat,"lon":lon,"width":width,"spacing":spacing,"sources":fingerprint,
                   "allowed_tiles":sorted(allowed) if allowed is not None else None})
    arrays=cache.load(key)
    if arrays is not None:
        print("[terreno cache] griglia locale",flush=True)
        return TerrainPatch(GeoFrame.for_tile(tile_at(lat,lon)),arrays["xs"],arrays["ys"],arrays["heights"],source.attribution)
    patch=sample_patch(source,lat,lon,width,spacing)
    cache.save(key,xs=patch.xs,ys=patch.ys,heights=patch.heights)
    print(f"[terreno] griglia {len(patch.xs)} x {len(patch.ys)} salvata in cache",flush=True)
    return patch
