"""Lettura offline dei raster HGT/Skadi con interpolazione bilineare e RAM limitata."""

from collections import OrderedDict
from math import floor,isfinite,isqrt
from pathlib import Path
from typing import Protocol
import gzip
import re
import json
import numpy as np
from data_store.paths import ELEVATION_DATA

ATTRIBUTION = ("Mapzen Terrain Tiles | Europe: Copernicus / EU-DEM; "
               "SRTM, GMTED2010: U.S. Geological Survey")
MAX_RAW_BYTES = 3601*3601*2


class ElevationSource(Protocol):
    """Contratto minimo per sostituire HGT con un altro archivio altimetrico locale."""
    attribution: str

    def sample(self,latitudes,longitudes):
        """Restituisce quote in metri per array di coordinate WGS84 della stessa forma."""
        ...


def tile_name(lat,lon):
    """Identifica il grado geografico, arrotondando verso sud/ovest anche sotto zero."""
    if not isfinite(lat) or not isfinite(lon) or not -90<=lat<90 or not -180<=lon<180:
        raise ValueError("Coordinate DEM fuori intervallo")
    south,west=floor(lat),floor(lon)
    return f"{'N' if south>=0 else 'S'}{abs(south):02d}{'E' if west>=0 else 'W'}{abs(west):03d}"


def read_hgt(path):
    """Controlla dimensione e gzip prima di interpretare i campioni int16 big-endian."""
    path=Path(path)
    opener=gzip.open if path.suffix==".gz" else open
    with opener(path,"rb") as stream:
        raw=stream.read(MAX_RAW_BYTES+1)
    count=len(raw)//2
    side=isqrt(count)
    if len(raw)%2 or side not in (1201,3601) or side*side!=count:
        raise ValueError(f"Raster HGT non valido: {path.name}")
    return np.frombuffer(raw,dtype=">i2").reshape(side,side)


class HgtSource:
    """Apre solo file locali; nessun download o riempimento silenzioso delle quote mancanti."""
    attribution=ATTRIBUTION

    def __init__(self,folder=ELEVATION_DATA,max_tiles=2,*,dataset=None):
        """Limita a due raster decodificati, indipendentemente dal numero di file sul disco."""
        if max_tiles<1:
            raise ValueError("La cache DEM deve contenere almeno un raster")
        self.folder=Path(folder)
        self.allowed_tiles=None
        if dataset is not None:
            path=Path(dataset).resolve()
            document=json.loads(path.read_text(encoding="utf-8"))
            if document.get("format")!="offline-elevation" or document.get("version")!=1:
                raise ValueError("Dataset altimetrico non supportato")
            self.folder=(path.parent/document["folder"]).resolve()
            self.allowed_tiles=frozenset(document["tiles"])
            if not all(re.fullmatch(r"[NS]\d{2}[EW]\d{3}",name) for name in self.allowed_tiles):
                raise ValueError("Identificativo DEM non valido nel dataset")
            self.attribution=document.get("attribution",ATTRIBUTION)
        self.max_tiles=max_tiles
        self.tiles=OrderedDict()

    def path_for(self,name):
        """Cerca prima il raster compresso, poi un HGT importato manualmente."""
        if not re.fullmatch(r"[NS]\d{2}[EW]\d{3}",name):
            raise ValueError("Identificativo DEM non valido")
        if self.allowed_tiles is not None and name not in self.allowed_tiles:
            raise ValueError(f"DEM {name} fuori dal dataset altimetrico selezionato")
        for suffix in (".hgt.gz",".hgt"):
            path=self.folder/(name+suffix)
            if path.is_file():
                return path
        raise ValueError(f"DEM locale assente: {name}. Esegui world-builder/prepare_terrain.py per questa zona.")

    def tile(self,name):
        """Riusa i campioni in RAM ed espelle il raster meno recente oltre il limite."""
        if name not in self.tiles:
            self.tiles[name]=read_hgt(self.path_for(name))
        self.tiles.move_to_end(name)
        while len(self.tiles)>self.max_tiles:
            self.tiles.popitem(last=False)
        return self.tiles[name]

    def sample(self,latitudes,longitudes):
        """Interpola i quattro vicini; i nodata vengono esclusi e i pesi rinormalizzati."""
        lat,lon=np.broadcast_arrays(np.asarray(latitudes,dtype=float),np.asarray(longitudes,dtype=float))
        if not np.all(np.isfinite(lat)&np.isfinite(lon)&(lat>=-90)&(lat<90)&(lon>=-180)&(lon<180)):
            raise ValueError("Coordinate DEM fuori intervallo")
        shape=lat.shape
        lat,lon=lat.ravel(),lon.ravel()
        south,west=np.floor(lat).astype(int),np.floor(lon).astype(int)
        out=np.empty(lat.size,dtype=float)
        for sy,wx in set(zip(south.tolist(),west.tolist())):
            mask=(south==sy)&(west==wx)
            data=self.tile(tile_name(sy,wx))
            side=data.shape[0]
            x=(lon[mask]-wx)*(side-1)
            y=(sy+1-lat[mask])*(side-1)
            ix,iy=np.minimum(x.astype(int),side-2),np.minimum(y.astype(int),side-2)
            dx,dy=x-ix,y-iy
            weights=np.array(((1-dx)*(1-dy),dx*(1-dy),(1-dx)*dy,dx*dy))
            values=np.array((data[iy,ix],data[iy,ix+1],data[iy+1,ix],data[iy+1,ix+1]),dtype=float)
            weights=np.where(values==-32768,0,weights)
            total=weights.sum(axis=0)
            if np.any(total<=1e-12):
                raise ValueError(f"Quote mancanti nel DEM {tile_name(sy,wx)}; nessuna quota fittizia viene generata")
            out[mask]=(values*weights).sum(axis=0)/total
        return out.reshape(shape)

    def height_at(self,lat,lon):
        """Offre una lettura scalare per HUD, edifici o altri futuri utilizzatori."""
        return float(self.sample(lat,lon))
