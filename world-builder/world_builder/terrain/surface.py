"""Griglie metriche e ombreggiatura del rilievo, indipendenti da Panda3D e dalle collisioni."""

from dataclasses import dataclass
from math import ceil,isfinite
import numpy as np
from world_builder.geo import GeoFrame,tile_at
from .hgt import ElevationSource


@dataclass(frozen=True)
class TerrainPatch:
    """Quote assolute in metri, righe da sud a nord e colonne da ovest a est."""
    frame: GeoFrame
    xs: np.ndarray
    ys: np.ndarray
    heights: np.ndarray
    attribution: str

    @property
    def spacing(self):
        """Restituisce il passo metrico effettivo della griglia regolare."""
        return float(self.xs[1]-self.xs[0])

    def height_at(self,x,y):
        """Interpola gli stessi due triangoli della mesh; accetta scalari o array metrici."""
        if isinstance(x,(int,float,np.number)) and isinstance(y,(int,float,np.number)):
            u=max(0.,min(len(self.xs)-1,(float(x)-self.xs[0])/(self.xs[1]-self.xs[0])))
            v=max(0.,min(len(self.ys)-1,(float(y)-self.ys[0])/(self.ys[1]-self.ys[0])))
            i,j=min(int(u),len(self.xs)-2),min(int(v),len(self.ys)-2)
            dx,dy=u-i,v-j
            a,b,c,d=(float(h) for h in (self.heights[j,i],self.heights[j,i+1],self.heights[j+1,i+1],self.heights[j+1,i]))
            return a+(b-a)*dx+(c-b)*dy if dx>=dy else a+(c-d)*dx+(d-a)*dy
        x,y=np.broadcast_arrays(np.asarray(x,dtype=float),np.asarray(y,dtype=float))
        u=np.clip((x-self.xs[0])/(self.xs[1]-self.xs[0]),0,len(self.xs)-1)
        v=np.clip((y-self.ys[0])/(self.ys[1]-self.ys[0]),0,len(self.ys)-1)
        i=np.minimum(u.astype(int),len(self.xs)-2)
        j=np.minimum(v.astype(int),len(self.ys)-2)
        dx,dy=u-i,v-j
        a,b,c,d=self.heights[j,i],self.heights[j,i+1],self.heights[j+1,i+1],self.heights[j+1,i]
        return np.where(dx>=dy,a+(b-a)*dx+(c-b)*dy,a+(c-d)*dx+(d-a)*dy)


def sample_patch(source:ElevationSource,lat,lon,width=8000,spacing=60):
    """Campiona solo l'area richiesta, con un limite esplicito al numero di vertici."""
    if not all(isfinite(v) for v in (width,spacing)) or width<=0 or spacing<=0:
        raise ValueError("Area e passo del terreno devono essere positivi")
    count=ceil(width/spacing)+1
    if count>513 or width>50000:
        raise ValueError("Anteprima troppo grande: massimo 513 campioni per lato e 50 km")
    frame=GeoFrame.for_tile(tile_at(lat,lon))
    cx,cy=frame.project(lat,lon)
    xs=np.linspace(cx-width/2,cx+width/2,count)
    ys=np.linspace(cy-width/2,cy+width/2,count)
    xx,yy=np.meshgrid(xs,ys)
    heights=source.sample(frame.lat+yy/frame.ky,(frame.lon+xx/frame.kx+180)%360-180)
    return TerrainPatch(frame,xs,ys,np.asarray(heights,dtype=np.float32),source.attribution)


def relief_shade(patch):
    """Luce cartografica da nord-ovest: pendii leggibili, senza modificare le quote."""
    dy,dx=np.gradient(patch.heights,float(patch.ys[1]-patch.ys[0]),patch.spacing)
    direction=(dx-dy)/np.sqrt(2)
    shade=.96+.27*np.tanh(direction*3.5)-.08*np.tanh(np.hypot(dx,dy))
    return np.clip(shade,.66,1.15).astype(np.float32)


def relief_colors(patch,shaded=True):
    """Combina una tinta altimetrica continua e luce da nord-ovest, senza ombre nere."""
    h=patch.heights
    # La vecchia scala si saturava a 1400 m, rendendo indistinguibili molti
    # versanti alpini. Questa progressione rimane continua anche sopra i 3000 m.
    stops=np.array((0,600,1400,2400,3400,4800))
    palette=np.array(((.35,.52,.29),(.48,.58,.33),(.65,.65,.45),
                      (.73,.69,.56),(.80,.79,.73),(.91,.91,.88)))
    colors=np.stack([np.interp(h,stops,palette[:,i]) for i in range(3)],axis=-1)
    if shaded:
        colors*=relief_shade(patch)[...,None]
    return np.clip(colors,0,1).astype(np.float32)
