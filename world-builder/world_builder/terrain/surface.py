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


def smooth_relief(values,radius):
    """Media separabile in NumPy: mette in evidenza vallate e dorsali a scala ampia."""
    radius=max(1,int(radius));size=radius*2+1
    padded=np.pad(values,((0,0),(radius,radius)),mode="edge")
    sums=np.cumsum(np.pad(padded,((0,0),(1,0))),axis=1,dtype=float)
    result=(sums[:,size:]-sums[:,:-size])/size
    padded=np.pad(result,((radius,radius),(0,0)),mode="edge")
    sums=np.cumsum(np.pad(padded,((1,0),(0,0))),axis=0,dtype=float)
    return (sums[size:]-sums[:-size])/size


def relief_shade(patch):
    """Combina luce locale, forma ampia dei versanti e ombre del rilievo precalcolate."""
    h=patch.heights
    sy=float(patch.ys[1]-patch.ys[0]);sx=patch.spacing
    dy,dx=np.gradient(h,sy,sx)
    direction=(dx-dy)/np.sqrt(2)
    broad=smooth_relief(h,max(1,min(8,round(150/sx))))
    shape=np.tanh((h-broad)/40)
    shadow=np.zeros_like(h)
    rows=np.arange(h.shape[0]);columns=np.arange(h.shape[1])
    # Cinque letture vettoriali verso nord-ovest, fino a circa 800 m. Non ci
    # sono luci dinamiche, ray tracing o calcoli ripetuti durante il movimento.
    for distance in (90,180,330,540,810):
        ox=max(1,round(distance/(np.sqrt(2)*sx)))
        oy=max(1,round(distance/(np.sqrt(2)*sy)))
        neighbor=h[np.ix_(np.minimum(rows+oy,h.shape[0]-1),np.maximum(columns-ox,0))]
        actual_distance=np.hypot(ox*sx,oy*sy)
        obstruction=neighbor-h-actual_distance*.4663
        shadow=np.maximum(shadow,np.clip(obstruction/55,0,1))
    shadow=smooth_relief(shadow,1)
    shade=.97+.25*np.tanh(direction*3.0)+.09*shape-.06*np.tanh(np.hypot(dx,dy))-.20*shadow
    return np.clip(shade,.66,1.19).astype(np.float32)


def contour_segments(patch,interval=25,max_segments=12000):
    """Interseca i triangoli DEM con quote regolari; restituisce linee, senza cambiare il suolo."""
    from math import ceil,floor
    if interval<=0 or max_segments<1:raise ValueError("Parametri delle curve di quota non validi")
    count=0
    h=patch.heights
    for j in range(len(patch.ys)-1):
        for i in range(len(patch.xs)-1):
            a=(float(patch.xs[i]),float(patch.ys[j]),float(h[j,i]))
            b=(float(patch.xs[i+1]),float(patch.ys[j]),float(h[j,i+1]))
            c=(float(patch.xs[i+1]),float(patch.ys[j+1]),float(h[j+1,i+1]))
            d=(float(patch.xs[i]),float(patch.ys[j+1]),float(h[j+1,i]))
            for triangle in ((a,b,c),(a,c,d)):
                lower=min(p[2] for p in triangle);upper=max(p[2] for p in triangle)
                if upper-lower<1e-6:continue
                for index in range(ceil(lower/interval),floor(upper/interval)+1):
                    level=index*interval;points=[]
                    for p,q in zip(triangle,(*triangle[1:],triangle[0])):
                        if p[2]<=level<q[2] or q[2]<=level<p[2]:
                            t=(level-p[2])/(q[2]-p[2])
                            points.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1]),level))
                    if len(points)==2:
                        yield points[0],points[1],index%4==0
                        count+=1
                        if count>=max_segments:return


def relief_colors(patch,shaded=True,shade=None,*,palette=None):
    """Combina una tinta altimetrica continua e luce da nord-ovest, senza ombre nere."""
    h=patch.heights
    # La vecchia scala si saturava a 1400 m, rendendo indistinguibili molti
    # versanti alpini. Questa progressione rimane continua anche sopra i 3000 m.
    stops=np.array((0,600,1400,2400,3400,4800))
    # Il client puo sostituire la scala cromatica senza introdurre dipendenze
    # dal motore o cambiare la palette delle anteprime del builder.
    palette=np.asarray(palette if palette is not None else
                       ((.35,.52,.29),(.48,.58,.33),(.65,.65,.45),
                        (.73,.69,.56),(.80,.79,.73),(.91,.91,.88)),dtype=float)
    if palette.shape!=(len(stops),3) or not np.isfinite(palette).all():
        raise ValueError("La palette terreno deve contenere sei tinte RGB finite")
    colors=np.stack([np.interp(h,stops,palette[:,i]) for i in range(3)],axis=-1)
    if shaded:
        colors*=(relief_shade(patch) if shade is None else shade)[...,None]
    return np.clip(colors,0,1).astype(np.float32)
