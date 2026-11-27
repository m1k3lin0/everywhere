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
    margin=max((b.height*.7 for b in scene.buildings),default=0)+90
    width=max(right-left,top-bottom)+2*margin
    lat,lon=frame.geographic((left+right)/2,(bottom+top)/2)
    # Le gallerie lunghe richiedono anche i due imbocchi: resta entro una
    # griglia di circa 400 campioni per lato senza aumentare senza limite la RAM.
    patch=load_patch(lat,lon,width,max(30,width/400),source=source,cache=cache)
    # Il centro dell'area puo cadere in una tile diversa dal riferimento OSM.
    # Si cambiano solo le coordinate della griglia, mai le quote assolute.
    xs=((patch.frame.lon+patch.xs/patch.frame.kx-frame.lon+180)%360-180)*frame.kx
    ys=(patch.frame.lat+patch.ys/patch.frame.ky-frame.lat)*frame.ky
    terrain=TerrainPatch(frame,np.asarray(xs),np.asarray(ys),patch.heights,patch.attribution)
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
