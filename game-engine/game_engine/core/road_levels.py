"""Profili stradali 2.5D economici: ponti e gallerie da estremi DEM e ordine OSM."""
from math import hypot
import numpy as np
from shapely.geometry import LineString,Point
from shapely.ops import linemerge,unary_union
from .terrain import drape_faces

class RoadProfile:
    """Una catena di tratti allo stesso livello; gli estremi restano connessi al suolo."""
    def __init__(self,road,line,terrain):
        """Precalcola estremi, corridoio e imbocchi della catena stradale."""
        self.road,self.line,self.terrain=road,line,terrain
        self.length=max(.001,line.length)
        self.ends=(tuple(line.coords[0]),tuple(line.coords[-1]))
        self.end_heights=tuple(self.ground(*p) for p in self.ends)
        self.corridor=line.buffer(max(.2,road.width/2-.55),quad_segs=3)
        self.entrances=tuple(Point(*end).buffer(min(road.width/2,self.length*.15),quad_segs=4) for end in self.ends)
        self.entry_vectors=[]
        for index,(ex,ey) in enumerate(self.ends):
            inside=line.interpolate(min(2,self.length*.2) if index==0 else max(0,self.length-min(2,self.length*.2)))
            tx,ty=inside.x-ex,inside.y-ey
            length=max(.00001,hypot(tx,ty))
            self.entry_vectors.append((tx/length,ty/length))
    def ground(self,x,y):
        """Legge il terreno, oppure quota zero quando non e attivo alcun DEM."""
        return float(self.terrain.height_at(x,y)) if self.terrain is not None else 0.
    def height_at(self,x,y):
        """Usa un profilo continuo e una separazione stimata solo se il DEM non basta."""
        if self.road.tunnel_kind in ("building_passage","avalanche_protector","covered"):return self.ground(x,y)
        distance=self.line.project(Point(x,y)); t=distance/self.length
        linear=self.end_heights[0]*(1-t)+self.end_heights[1]*t
        ramp=min(25.,max(1.,self.length*.22))
        taper=min(1.,distance/ramp,(self.length-distance)/ramp)
        clearance=(2. if self.road.highway in ("footway","path","cycleway") and not self.road.tunnel else 5.)*max(1,abs(self.road.layer))*max(0,taper)
        ground=self.ground(x,y)
        return min(linear,ground-clearance) if self.road.tunnel else max(linear,ground+clearance)
    def near_end(self,x,y,margin=0):
        """Consente ingresso e uscita solo dalle estremita della catena, non da un incrocio in pianta."""
        return min(hypot(x-a,y-b) for a,b in self.ends)<=min(self.road.width,self.length*.15)+margin
    def contains(self,x,y):
        """Fascia percorribile con mezzo metro di margine per il puntino."""
        return self.corridor.covers(Point(x,y))
    def allows(self,start,end):
        """Evita cadute laterali dai cavalcavia; agli imbocchi si torna alla normale liberta XY."""
        return self.corridor.covers(Point(start) if start==end else LineString((start,end))) or self.near_end(*end,margin=1)

class RoadLevels:
    """Un piccolo indice dei soli tratti speciali, senza simulazione fisica tridimensionale."""
    def __init__(self,scene):
        """Unisce le ways contigue dello stesso tipo e livello, lasciando invariati gli ID."""
        self.terrain=scene.terrain
        self.profiles={}
        groups={}
        for road in scene.roads:
            if (road.bridge or road.tunnel) and LineString(road.points).length>.05:
                groups.setdefault((road.tunnel,road.layer),[]).append(road)
        for roads in groups.values():
            merged=unary_union([LineString(r.points) for r in roads])
            if merged.geom_type!="LineString":merged=linemerge(merged)
            chains=[merged] if merged.geom_type=="LineString" else list(merged.geoms)
            for road in roads:
                midpoint=LineString(road.points).interpolate(.5,normalized=True)
                chain=min(chains,key=lambda line:line.distance(midpoint))
                self.profiles[road.id]=RoadProfile(road,chain,scene.terrain)
    def select(self,x,y,previous=None,target=None):
        """Mantiene il livello scelto agli attraversamenti; un nuovo livello si prende da un imbocco."""
        current=self.profiles.get(previous)
        if current and current.contains(x,y):return current
        for profile in self.profiles.values():
            if target is None:
                if profile.near_end(x,y) and profile.contains(x,y):return profile
                continue
            vx,vy=target[0]-x,target[1]-y
            movement=max(.00001,hypot(vx,vy))
            if not profile.near_end(x,y,margin=movement):continue
            segment=LineString(((x,y),target))
            for index,(ex,ey) in enumerate(profile.ends):
                tx,ty=profile.entry_vectors[index]
                cosine=(vx*tx+vy*ty)/movement
                entrance=profile.entrances[index]
                if cosine>.70 and segment.intersects(entrance) and profile.corridor.intersects(segment):return profile
        return None
    def faces(self,road,faces):
        """I tratti ordinari seguono il DEM, i ponti e le gallerie il loro profilo continuo."""
        profile=self.profiles.get(road.id)
        if profile is None or profile.road.tunnel_kind in ("building_passage","avalanche_protector","covered"):
            return drape_faces(faces,self.terrain)
        # I nastri vengono divisi lungo il profilo per raccordare gli imbocchi.
        result=[]
        for face in faces:
            pending=[face]
            while pending:
                tri=pending.pop()
                lengths=[hypot(tri[i][0]-tri[(i+1)%3][0],tri[i][1]-tri[(i+1)%3][1]) for i in range(3)]
                i=max(range(3),key=lengths.__getitem__)
                if lengths[i]>12:
                    a,b,c=tri[i],tri[(i+1)%3],tri[(i+2)%3]
                    middle=tuple((a[k]+b[k])/2 for k in range(3))
                    pending.extend(((a,middle,c),(middle,b,c)))
                else:result.append(tuple((x,y,z+profile.height_at(x,y)) for x,y,z in tri))
        return result
