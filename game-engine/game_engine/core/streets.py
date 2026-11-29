"""Superfici stradali adattate alle impronte reali, senza spostare edifici o collisioni."""

from shapely import make_valid,constrained_delaunay_triangles
from shapely.geometry import LineString,Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree


def polygon_parts(geometry):
    """Visita solo poligoni, ignorando segmenti residui dei ritagli."""
    if geometry.geom_type=="Polygon":yield geometry
    elif hasattr(geometry,"geoms"):
        for child in geometry.geoms:yield from polygon_parts(child)


class StreetLayout:
    """Le larghezze OSM/default non devono dipingere asfalto sotto le case."""
    def __init__(self,buildings):
        """Indicizza solo volumi a terra: cortili e veri passaggi sospesi restano aperti."""
        self.urban_cache={}
        self.obstacles=[]
        for building in buildings:
            for volume in building.collision_shapes:
                geometry=make_valid(Polygon(volume.outer,volume.holes))
                self.obstacles.extend(polygon_parts(geometry))
        self.tree=STRtree(self.obstacles)
        self.cache={}

    def cut(self,geometry):
        """Sottrae soltanto gli edifici che intersecano davvero la superficie richiesta."""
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
            line=LineString(road.points)
            self.urban_cache[road.id]=len(self.tree.query(line,predicate='dwithin',distance=40))>=2
        return self.urban_cache[road.id]

    def road_faces(self,road,z):
        """Ritaglia anche marciapiedi e raccordi, usando una sola superficie per strada."""
        key=(road.id,road.width,z)
        if key not in self.cache:
            line=LineString(road.points)
            geometry=line.buffer(road.width/2,quad_segs=3)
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
            groups.setdefault(style,[]).append(LineString(road.points).buffer(road.width/2,quad_segs=3))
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
        touching=set(map(int,self.tree.query(geometries,predicate='intersects')[0]))
        result=[]
        for i,face in enumerate(faces):
            if not valid[i]:continue
            if i not in touching:result.append(face)
            else:result.extend(self.triangles(self.cut(geometries[i]),face[0][2]))
        return result
