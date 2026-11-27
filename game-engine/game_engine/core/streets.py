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

    def road_faces(self,road,z):
        """Ritaglia anche marciapiedi e raccordi, usando una sola superficie per strada."""
        key=(road.id,road.width,z)
        if key not in self.cache:
            line=LineString(road.points)
            geometry=line.buffer(road.width/2,quad_segs=3)
            self.cache[key]=self.triangles(self.cut(geometry),z)
        return self.cache[key]

    def markings(self,faces):
        """Evita che la segnaletica resti disegnata nelle parti d'asfalto eliminate."""
        result=[]
        for face in faces:
            geometry=Polygon([(p[0],p[1]) for p in face])
            if geometry.area>1e-10:
                result.extend(self.triangles(self.cut(geometry),face[0][2]))
        return result
