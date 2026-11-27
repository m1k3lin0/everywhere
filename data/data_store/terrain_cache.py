"""Cache limitata delle griglie altimetriche derivate; i DEM sorgente non vengono eliminati."""

from pathlib import Path
from uuid import uuid4
import hashlib
import json
import os
from zipfile import BadZipFile
import numpy as np
from .paths import TERRAIN_CACHE


class TerrainCache:
    """Conserva solo array numerici NPZ, senza classi del builder o del motore grafico."""
    def __init__(self,folder=TERRAIN_CACHE,max_bytes=128*1024**2):
        """Imposta una quota distinta dalla cache degli oggetti OSM."""
        self.folder=Path(folder)
        if max_bytes<=0:
            raise ValueError("La quota della cache terreno deve essere positiva")
        self.max_bytes=max_bytes

    def key(self,parameters):
        """Versiona il risultato con area, passo e identita dei raster sorgente."""
        raw=json.dumps({"version":1,**parameters},sort_keys=True).encode()
        return hashlib.sha256(raw).hexdigest()

    def load(self,key):
        """Riapre una griglia valida e aggiorna la recenza; un file corrotto viene rigenerato."""
        path=self.folder/(key+".npz")
        try:
            with np.load(path,allow_pickle=False) as data:
                arrays={k:data[k] for k in ("xs","ys","heights")}
            x,y,h=(arrays[k] for k in ("xs","ys","heights"))
            if x.ndim!=1 or y.ndim!=1 or min(len(x),len(y))<2 or h.shape!=(len(y),len(x)):
                return None
            if not all(np.isfinite(a).all() for a in arrays.values()):
                return None
            os.utime(path,None)
            return arrays
        except (OSError,ValueError,KeyError,EOFError,BadZipFile):
            return None

    def save(self,key,*,xs,ys,heights):
        """Pubblica atomicamente e cancella prima le griglie derivate meno recenti."""
        self.folder.mkdir(parents=True,exist_ok=True)
        temporary=self.folder/(uuid4().hex+".tmp.npz")
        try:
            np.savez_compressed(temporary,xs=xs,ys=ys,heights=heights)
            temporary.replace(self.folder/(key+".npz"))
        finally:
            temporary.unlink(missing_ok=True)
        files=sorted(self.folder.glob("*.npz"),key=lambda p:p.stat().st_mtime,reverse=True)
        used=0
        for path in files:
            used+=path.stat().st_size
            if used>self.max_bytes:
                path.unlink()
