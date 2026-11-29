"""Dettagli pedonali neutrali: UV delle scale e bordure limitate per tile."""
import numpy as np
from shapely import points,line_locate_point,line_interpolate_point,get_x,get_y,make_valid
from shapely.geometry import LineString,Polygon,box
from shapely.ops import unary_union
from shapely.strtree import STRtree
from .streets import StreetLayout

STAIR_SPACING=.65  # Passo grafico leggibile, non conteggio reale dei gradini OSM.


def stair_uv(road,positions):
    """Segue la distanza dall'origine della way: i gradini non scorrono fra tile o al rebase."""
    if not len(positions):return []
    xy=np.asarray(positions,dtype=float)[:,:2]
    line=LineString(road.points)
    distance=line_locate_point(line,points(xy))
    before=line_interpolate_point(line,np.maximum(0,distance-.1))
    after=line_interpolate_point(line,np.minimum(line.length,distance+.1))
    center=line_interpolate_point(line,distance)
    tx,ty=get_x(after)-get_x(before),get_y(after)-get_y(before)
    length=np.maximum(np.hypot(tx,ty),1e-9)
    lateral=((xy[:,0]-get_x(center))*(-ty)+(xy[:,1]-get_y(center))*tx)/length
    return np.column_stack((.5+lateral/max(.2,road.width),distance/STAIR_SPACING)).tolist()


def stair_faces(road,layout=None,z=.02):
    """Nastro con estremi diritti, ritagliato sui fabbricati come gli altri percorsi."""
    layout=layout or StreetLayout(())
    polygon=LineString(road.points).buffer(road.width/2,cap_style=2,join_style=2)
    return layout.triangles(layout.cut(polygon),z)


def surface_edge_batches(scene,layout=None,*,max_segments=96,batch_size=12):
    """Bordure decorative dentro piazze/parchi: pochi segmenti e niente chiusure sulle strade."""
    if max_segments<1 or batch_size<1:return
    eligible=sorted((s for s in scene.surfaces if s.layer=='squares' or
                    s.layer=='green' and s.kind in ('park','garden')),key=lambda s:s.id)
    if not eligible:return
    layout=layout or StreetLayout(scene.buildings)
    bounds=box(*scene.bounds)
    # Un indice locale evita differenze geometriche con tutte le strade per ogni bordo.
    corridors=[]
    for road in (*scene.roads,*scene.railways):
        if road.bridge or road.tunnel:continue
        # Taglia prima del buffer: un asse ferroviario puo estendersi per chilometri.
        line=LineString(road.points).intersection(bounds.buffer(road.width/2+1,quad_segs=1))
        if not line.is_empty:
            corridors.append(line.buffer(road.width/2+.35,cap_style=2,quad_segs=2))
    index=STRtree(corridors)
    faces=[];used=0
    for surface in eligible:
        polygon=make_valid(Polygon(surface.outer,surface.holes))
        for ring in (surface.outer,*surface.holes):
            for p,q in zip(ring,(*ring[1:],ring[0])):
                if p==q:continue
                line=LineString((p,q)).intersection(bounds)
                if line.is_empty or line.length<.3:continue
                used+=1
                edge=line.buffer(.20,cap_style=2,quad_segs=1).intersection(polygon).intersection(bounds)
                nearby=index.query(edge,predicate='intersects')
                if len(nearby):edge=edge.difference(unary_union([corridors[int(i)] for i in nearby]))
                edge=layout.cut(edge)
                triangles=layout.triangles(edge,.016)
                # Un bordo molto frammentato viene omesso, invece di far crescere
                # senza limite le geometrie decorative di una singola tile.
                if len(triangles)<=24:faces.extend(triangles)
                if used%batch_size==0:
                    yield faces
                    faces=[]
                if used>=max_segments:
                    if faces:yield faces
                    return
    if faces:yield faces
