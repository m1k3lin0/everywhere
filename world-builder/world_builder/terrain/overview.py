"""Quote ridotte e colori del rilievo per mappe regionali e globi, senza renderer."""
from pathlib import Path
import numpy as np
from .hgt import tile_name
from data_store.paths import DATA_ROOT

DEFAULT_RELIEF=DATA_ROOT/'geography'/'italy.relief.npz'

class GlobalElevation:
    """Griglia globale piccola, bilineare e ciclica in longitudine; sola lettura."""
    def __init__(self,path):
        """Carica circa 2 MB di quote; il sorgente NetCDF/HDF5 non viene mai aperto."""
        self.heights=None
        if Path(path).is_file():
            with np.load(path,allow_pickle=False) as data:
                if int(data['version'])!=1:raise ValueError('Rilievo globale non supportato')
                self.heights=data['heights'];self.lat=data['lat'];self.lon=data['lon']
    def sample(self,lat,lon):
        """Campiona senza nuovi raster o mesh; i due poli sono limitati al bordo noto."""
        lat,lon=np.broadcast_arrays(np.asarray(lat,float),np.asarray(lon,float))
        if self.heights is None:return np.full(lat.shape,np.nan)
        x=(((lon+180)%360)-180-self.lon[0])/(self.lon[1]-self.lon[0])
        y=(np.clip(lat,self.lat[0],self.lat[-1])-self.lat[0])/(self.lat[1]-self.lat[0])
        ix=np.clip(x.astype(int),0,len(self.lon)-2);iy=np.clip(y.astype(int),0,len(self.lat)-2)
        dx=x-ix;dy=y-iy;h=self.heights
        return h[iy,ix]*(1-dx)*(1-dy)+h[iy,ix+1]*dx*(1-dy)+h[iy+1,ix]*(1-dx)*dy+h[iy+1,ix+1]*dx*dy

class CoarseElevation:
    """Apre pochi MB di quote ridotte, evitando letture HGT durante il movimento."""
    def __init__(self,path=DEFAULT_RELIEF):
        """I dati assenti restano esplicitamente sconosciuti, mai montagne inventate."""
        self.global_relief=GlobalElevation(Path(path).with_name('world.relief.npz'))
        self.grids={}
        if Path(path).is_file():
            with np.load(path,allow_pickle=False) as data:
                self.grids={str(name):grid for name,grid in zip(data['names'],data['heights'])}

    def sample(self,lat,lon):
        """Interpola vettorialmente le quote note; restituisce NaN fuori copertura."""
        lat,lon=np.broadcast_arrays(np.asarray(lat,float),np.asarray(lon,float))
        shape=lat.shape;lat,lon=lat.ravel(),lon.ravel();out=self.global_relief.sample(lat,lon)
        south=np.floor(lat).astype(int);west=np.floor(lon).astype(int)
        for code in np.unique((south+90)*360+west+180):
            sy,wx=divmod(int(code),360);sy-=90;wx-=180
            if not -90<=sy<90 or not -180<=wx<180:continue
            grid=self.grids.get(tile_name(sy,wx))
            if grid is None:continue
            mask=(south==sy)&(west==wx);size=grid.shape[0]-1
            x=(lon[mask]-wx)*size;y=(sy+1-lat[mask])*size
            ix=np.minimum(x.astype(int),size-1);iy=np.minimum(y.astype(int),size-1);dx=x-ix;dy=y-iy
            weights=np.array(((1-dx)*(1-dy),dx*(1-dy),(1-dx)*dy,dx*dy))
            values=np.array((grid[iy,ix],grid[iy,ix+1],grid[iy+1,ix],grid[iy+1,ix+1]),float)
            weights=np.where(values==-32768,0,weights);total=weights.sum(axis=0)
            local=np.divide((values*weights).sum(axis=0),total,out=np.full(total.shape,np.nan),where=total>1e-12)
            out[mask]=np.where(np.isfinite(local),local,out[mask])
        return out.reshape(shape)

    def colors(self,lat,lon):
        """Luce nord-ovest e tinte altimetriche; nessun rumore e nessuna modifica alla fisica."""
        lat,lon=np.broadcast_arrays(np.asarray(lat,float),np.asarray(lon,float));h=self.sample(lat,lon)
        valid=np.isfinite(h);filled=np.where(valid,h,0)
        spacing_y=max(1,abs(float(lat[-1,0]-lat[0,0]))*111132/max(1,len(lat)-1))
        spacing_x=max(1,abs(float(lon[0,-1]-lon[0,0]))*111320*max(.09,np.cos(np.deg2rad(float(np.mean(lat)))))/max(1,lat.shape[1]-1))
        dy,dx=np.gradient(filled,spacing_y,spacing_x)
        # Evita pareti finte dove finisce il dataset altimetrico.
        surrounded=valid.copy();surrounded[1:,:]&=valid[:-1,:];surrounded[:-1,:]&=valid[1:,:];surrounded[:,1:]&=valid[:,:-1];surrounded[:,:-1]&=valid[:,1:]
        shade=np.where(surrounded,.98+.30*np.tanh((dx-dy)*5),1)
        stops=np.array([0,250,650,1200,2200,3500,4800]);palette=np.array([[.32,.78,.17],[.42,.82,.23],[.57,.77,.31],[.69,.67,.39],[.75,.73,.59],[.87,.88,.81],[.98,.99,.94]])
        rgb=np.stack([np.interp(np.maximum(0,filled),stops,palette[:,c]) for c in range(3)],axis=-1)
        rgb=np.where(valid[...,None],np.clip(rgb*shade[...,None],0,1),palette[0])
        # Campiture geografiche stabili, di pochi toni: niente rumore per pixel.
        step=max(1/32,abs(float(lon[0,-1]-lon[0,0]))/max(1,lat.shape[1]-1)*6)
        cells=(np.floor(lon/step)*17+np.floor(lat/step)*23)%11
        tone=np.where(cells<2,.96,np.where(cells>8,1.035,1.))
        if abs(float(lon[0,-1]-lon[0,0]))/max(1,lat.shape[1]-1)>.05:tone=np.ones_like(tone)
        return np.uint8(np.round(np.clip(rgb*tone[...,None],0,1)*255)),valid
