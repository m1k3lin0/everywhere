"""Cartografia geografica offline a tile grossolane, indipendente dal renderer e da OSM."""
from functools import lru_cache
from math import pi,asinh,tan,radians,atan,sinh,degrees,cos,log2,floor
from pathlib import Path
import gzip,json
from shapely.geometry import shape,box
from shapely.strtree import STRtree
from shapely import make_valid,constrained_delaunay_triangles
from data_store.paths import DATA_ROOT

WORLD_METERS=40075016.686
MAX_LAT=85.05112878
DEFAULT_OVERVIEW=DATA_ROOT/'geography'/'natural-earth.json.gz'

def world_point(lat,lon):
    """Coordinate Mercatore normalizzate: est e nord crescenti, antimeridiano ciclico."""
    lat=max(-MAX_LAT,min(MAX_LAT,lat))
    return ((lon+180)/360)%1,.5+asinh(tan(radians(lat)))/(2*pi)

def latitude(y):
    """Inversa Mercatore usata per ritagliare le tile sul dato geografico originale."""
    return degrees(atan(sinh((y-.5)*2*pi)))

def visible_tiles(lat,lon,width,aspect=16/9,margin=2):
    """Sceglie un LOD e una corona di anticipo, senza mai espandere tile urbane z16."""
    circumference=WORLD_METERS*max(.09,cos(radians(lat)))
    z=max(1,min(12,round(log2(circumference*3/max(1,width)))))
    n=2**z;x,y=world_point(lat,lon);unit=circumference/n
    half_x=width/unit/2;half_y=width/unit/aspect/2
    keys=set()
    for ix in range(floor(x*n-half_x)-margin,floor(x*n+half_x)+margin+1):
        for iy in range(max(0,floor(y*n-half_y)-margin),min(n-1,floor(y*n+half_y)+margin)+1):
            keys.add((z,ix%n,n-1-iy))
    return tuple(sorted(keys,key=lambda k: min(abs(k[1]+.5-x*n),n-abs(k[1]+.5-x*n))**2+(n-.5-k[2]-y*n)**2))

def polygon_parts(geometry):
    """Restituisce solo poligoni, anche dopo il ritaglio di una geometria riparata."""
    if geometry.geom_type=='Polygon':yield geometry
    elif hasattr(geometry,'geoms'):
        for child in geometry.geoms:yield from polygon_parts(child)

class OverviewSource:
    """Indicizza una volta paesi e citta; conserva al massimo 96 tile CPU triangolate."""
    def __init__(self,path=DEFAULT_OVERVIEW):
        """Apre esclusivamente il pacchetto locale preparato dallo script dedicato."""
        document=json.loads(gzip.decompress(Path(path).read_bytes()))
        if document.get('version')!=1:raise ValueError('Cartografia mondiale non supportata')
        self.layers={}
        for key in ('countries','continents'):
            rows=document['layers'][key];geometries=[make_valid(shape(row[1])) for row in rows]
            self.layers[key]=(rows,geometries,STRtree(geometries))
        self.cities=document['layers']['cities']
        settlements=Path(path).with_name('settlements.json.gz')
        if settlements.is_file():
            regional=json.loads(gzip.decompress(settlements.read_bytes()))
            if regional.get('version')==1:
                # I paesi OSM hanno coordinate reali; evita doppioni dello stesso centro NE.
                rows=regional['cities'];names={(r[0].casefold(),floor(r[1][0]),floor(r[1][1])) for r in rows}
                self.cities=[r for r in self.cities if (r[0].casefold(),floor(r[1][0]),floor(r[1][1])) not in names]+rows
        from .terrain.overview import CoarseElevation
        self.relief=CoarseElevation(Path(path).with_name('italy.relief.npz'))
        from shapely.geometry import Point
        self.city_index=STRtree([Point(*row[1]) for row in self.cities])

    @lru_cache(maxsize=96)
    def tile(self,key,continents=False):
        """Ritaglia prima di triangolare; restituisce facce normalizzate riusabili da ogni motore."""
        z,x,y=key;n=2**z;bottom=n-1-y
        bounds=box(x/n*360-180,latitude(bottom/n),(x+1)/n*360-180,latitude((bottom+1)/n))
        rows,geometries,index=self.layers['continents' if continents else 'countries']
        groups=[]
        for i in index.query(bounds,predicate='intersects'):
            faces=[]
            for part in polygon_parts(geometries[int(i)].intersection(bounds)):
                for triangle in constrained_delaunay_triangles(part).geoms:
                    face=[]
                    for lon,lat in tuple(triangle.exterior.coords)[:3]:
                        # Non avvolgere +180 a -180 dentro una tile sul bordo orientale.
                        gx=(lon+180)/360;gy=world_point(lat,lon)[1]
                        face.append((gx*n-x,gy*n-bottom,0))
                    faces.append(tuple(face))
            if faces:groups.append((int(i)%3,tuple(faces)))
        cities=[]
        if not continents:
            for i in self.city_index.query(bounds,predicate='intersects'):
                name,(lon,lat),population=self.cities[int(i)]
                gx=(lon+180)/360;gy=world_point(lat,lon)[1]
                cities.append((gx*n-x,gy*n-bottom,population))
        return tuple(groups),tuple(cities)

    @lru_cache(maxsize=72)
    def relief_tile(self,key,size=129):
        """Texture di rilievo regionale campionata una volta, senza aprire gli HGT."""
        import numpy as np
        z,x,y=key;n=2**z;bottom=n-1-y
        xs=np.linspace(x/n*360-180,(x+1)/n*360-180,size)
        ys=np.array([latitude(v) for v in np.linspace(bottom/n,(bottom+1)/n,size)])
        lon,lat=np.meshgrid(xs,ys);rgb,known=self.relief.colors(lat,lon)
        return np.dstack((rgb,np.full(known.shape,255,np.uint8)))

    @lru_cache(maxsize=1)
    def globe_texture(self,size=2048):
        """Raster globale leggero: coste vere, rilievo mondiale e precedenza ai dati locali."""
        import numpy as np
        from shapely import contains_xy
        from shapely.ops import unary_union
        lon,lat=np.meshgrid(np.linspace(-180,180,size,endpoint=False)+180/size,
                            np.linspace(-90,90,size//2,endpoint=False)+180/size)
        land=contains_xy(unary_union(self.layers['continents'][1]),lon,lat)
        rgb,known=self.relief.colors(lat,lon)
        ocean=np.array([26,128,245],np.uint8)
        rgb=np.where(land[...,None],rgb,ocean)
        return np.dstack((rgb,np.full(land.shape,255,np.uint8)))
