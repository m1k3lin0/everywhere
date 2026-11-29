"""Superfici stradali adattate alle impronte reali, senza spostare edifici o collisioni."""

from shapely import make_valid,constrained_delaunay_triangles
from shapely.geometry import LineString,Polygon,box
from shapely.ops import unary_union
from shapely.strtree import STRtree


def polygon_parts(geometry):
    """Visita solo poligoni, ignorando segmenti residui dei ritagli."""
    if geometry.geom_type=="Polygon":yield geometry
    elif hasattr(geometry,"geoms"):
        for child in geometry.geoms:yield from polygon_parts(child)


class StreetLayout:
    """Le larghezze OSM/default non devono dipingere asfalto sotto le case."""
    def __init__(self,buildings,*,bounds=None):
        """Indicizza solo volumi a terra: cortili e veri passaggi sospesi restano aperti."""
        # Il margine conserva i raccordi oltre il piano di ritaglio GPU.
        self.bounds=tuple(bounds) if bounds is not None else None
        self.clip_box=box(bounds[0]-1,bounds[1]-1,bounds[2]+1,bounds[3]+1) if bounds is not None else None
        self.urban_cache={}
        self.obstacles=[]
        for building in buildings:
            for volume in building.collision_shapes:
                geometry=make_valid(Polygon(volume.outer,volume.holes))
                self.obstacles.extend(polygon_parts(geometry))
        self.tree=STRtree(self.obstacles)
        self.cache={}

    def clip(self,geometry):
        """Limita il lavoro alla tile visibile prima di sottrazioni e triangolazioni."""
        if self.clip_box is None or geometry.is_empty:return geometry
        l,b,r,t=geometry.bounds;cl,cb,cr,ct=self.clip_box.bounds
        if r<cl or l>cr or t<cb or b>ct:return Polygon()
        if cl<=l and b>=cb and r<=cr and t<=ct:return geometry
        return geometry.intersection(self.clip_box)

    def axis(self,road):
        """Riusa l'asse OSM per fronte urbano, carreggiata e marciapiede."""
        key=('axis',road.points)
        if key not in self.cache:self.cache[key]=LineString(road.points)
        return self.cache[key]

    def footprint(self,road,width=None):
        """Un solo buffer per asse/larghezza, gia limitato al riquadro grafico."""
        width=road.width if width is None else width
        key=('footprint',road.points,width)
        if key not in self.cache:self.cache[key]=self.clip(self.axis(road).buffer(width/2,quad_segs=3))
        return self.cache[key]

    def ground_network(self,roads):
        """Unisce le carreggiate una sola volta, anche per ritagliare i marciapiedi."""
        roads=tuple(r for r in roads if not (r.bridge or r.tunnel))
        key=('network',roads)
        if key not in self.cache:self.cache[key]=unary_union([self.footprint(r) for r in roads])
        return self.cache[key]

    def sidewalk_faces(self,roads,z):
        """Unisce le fasce pedonali prima del ritaglio: nessuna copia agli incroci."""
        from .road_styles import road_style
        roads=tuple(roads);key=('sidewalks',roads,z)
        if key not in self.cache:
            outer=[]
            for road in roads:
                if road.bridge or road.tunnel:continue
                eligible=self.urban_frontage(road) if road.highway in ('trunk','primary','secondary','tertiary','unclassified') else road_style(road).sidewalk
                if eligible:outer.append(self.footprint(road,road.width+2))
            ring=unary_union(outer).difference(self.ground_network(roads)) if outer else Polygon()
            self.cache[key]=self.triangles(self.cut(ring),z)
        return self.cache[key]

    def cut(self,geometry):
        """Sottrae soltanto gli edifici che intersecano davvero la superficie richiesta."""
        geometry=self.clip(geometry)
        if geometry.is_empty:return geometry
        indices=self.tree.query(geometry,predicate="intersects")
        if not len(indices):return geometry
        return geometry.difference(unary_union([self.obstacles[int(i)] for i in indices]))

    def triangles(self,geometry,z):
        """Triangola i frammenti ritagliati conservando i fori e la quota grafica relativa."""
        return [tuple((x,y,z) for x,y in list(t.exterior.coords)[:3])
                for p in polygon_parts(geometry) if p.area>1e-8
                for t in constrained_delaunay_triangles(p).geoms]

    def urban_frontage(self,road):
        """Riconosce il fronte urbano dai volumi vicini, senza altri dataset."""
        if road.id not in self.urban_cache:
            line=self.axis(road)
            self.urban_cache[road.id]=len(self.tree.query(line,predicate='dwithin',distance=40))>=2
        return self.urban_cache[road.id]

    def road_faces(self,road,z):
        """Ritaglia anche marciapiedi e raccordi, usando una sola superficie per strada."""
        key=("road-faces",road.points,road.width,z)
        if key not in self.cache:
            geometry=self.footprint(road)
            self.cache[key]=self.triangles(self.cut(geometry),z)
        return self.cache[key]

    def surface_batches(self,roads,z):
        """Unisce le strade a terra e assegna ogni incrocio a un solo materiale.

        Elimina triangoli coplanari concorrenti; ponti, gallerie e scale restano
        separati per mantenere i rispettivi profili e la texture dei gradini.
        """
        from .road_styles import road_style
        groups={};widths={}
        for road in roads:
            if road.bridge or road.tunnel or road.highway=='steps':continue
            style=road_style(road)
            groups.setdefault(style,[]).append(self.footprint(road))
            widths[style]=max(widths.get(style,0),road.width)
        claimed=None
        for style in sorted(groups,key=lambda v:(-widths[v],repr(v))):
            geometry=unary_union(groups[style])
            visible=geometry if claimed is None else geometry.difference(claimed)
            claimed=geometry if claimed is None else claimed.union(geometry)
            yield style,self.triangles(self.cut(visible),z)

    def markings(self,faces):
        """Evita che la segnaletica resti disegnata nelle parti d'asfalto eliminate."""
        if not faces:return []
        import numpy as np
        from shapely import polygons,area
        # Quasi tutta la segnaletica e gia fuori dalle case: una sola query
        # vettoriale evita migliaia di Polygon/triangolazioni Python per chunk.
        array=np.asarray(faces,dtype=float);geometries=polygons(array[:,:,:2])
        valid=area(geometries)>1e-10
        needs_clip=np.zeros(len(faces),dtype=bool)
        if self.clip_box is not None:
            l,b,r,t=self.clip_box.bounds
            low=array[:,:,:2].min(axis=1);high=array[:,:,:2].max(axis=1)
            valid&=(high[:,0]>=l)&(low[:,0]<=r)&(high[:,1]>=b)&(low[:,1]<=t)
            needs_clip=(low[:,0]<l)|(high[:,0]>r)|(low[:,1]<b)|(high[:,1]>t)
        touching=set(map(int,self.tree.query(geometries,predicate='intersects')[0]))
        result=[]
        for i,face in enumerate(faces):
            if not valid[i]:continue
            if i not in touching and not needs_clip[i]:result.append(face)
            else:result.extend(self.triangles(self.cut(geometries[i]),face[0][2]))
        return result
