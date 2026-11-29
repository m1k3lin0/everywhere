"""Maschera marina locale da coste OSM orientate: nessun dataset esterno."""
from hashlib import sha256
from shapely.geometry import LineString,Point,box
from shapely.ops import polygonize,unary_union,linemerge
from shapely.strtree import STRtree
from data_store.codec import decode_paths


def join_endpoints(paths,tolerance=1e-6):
    """Ricongiunge soltanto estremi quasi coincidenti; non chiude interruzioni reali."""
    paths=[list(path) for path in paths if len(path)>1]
    endpoints=[Point(path[i]) for path in paths for i in (0,-1)]
    index=STRtree(endpoints);parents=list(range(len(endpoints)))
    def root(i):
        """Trova il rappresentante di un piccolo gruppo di estremi coincidenti."""
        while parents[i]!=i:parents[i]=parents[parents[i]];i=parents[i]
        return i
    for i,point in enumerate(endpoints):
        for j in index.query(point,predicate='dwithin',distance=tolerance):
            a,b=root(i),root(int(j))
            if a!=b:parents[max(a,b)]=min(a,b)
    for i,path in enumerate(paths):
        path[0]=tuple(endpoints[root(i*2)].coords[0]);path[-1]=tuple(endpoints[root(i*2+1)].coords[0])
    return paths


def sea_polygons(paths,bounds):
    """Poligonizza solo coste che separano davvero l'area; terra a sinistra, mare a destra."""
    rectangle=box(*bounds)
    segments=[]
    for path in join_endpoints(paths):
        for a,b in zip(path,path[1:]):
            if a!=b:
                line=LineString((a,b))
                segments.append(line)
    if not segments:return []
    coast=unary_union(segments).intersection(rectangle)
    edges=STRtree(segments)
    if coast.is_empty:
        # La costa nel margine dell'estratto puo identificare anche un settore
        # interamente marino. Senza alcuna costa non si inventa invece acqua.
        samples=[rectangle.centroid,*[Point(p) for p in rectangle.exterior.coords]]
        signs=[]
        for point in samples:
            a,b=segments[int(edges.nearest(point))].coords
            signs.append((b[0]-a[0])*(point.y-a[1])-(b[1]-a[1])*(point.x-a[0]))
        return [rectangle] if all(value<0 for value in signs) else []
    merged=linemerge(coast) if coast.geom_type!='LineString' else coast
    components=list(merged.geoms) if hasattr(merged,'geoms') else [merged]
    for component in components:
        if component.geom_type!='LineString' or component.is_ring:continue
        if any(Point(p).distance(rectangle.boundary)>1e-8 for p in (component.coords[0],component.coords[-1])):
            return []  # Un ramo interrotto non puo classificare il continente come mare.
    result=[]
    for polygon in polygonize(unary_union((rectangle.boundary,coast))):
        # Un frammento interrotto nell'interno non giustifica riempire tutta la tile.
        if polygon.boundary.intersection(coast).length<1e-10:continue
        point=polygon.representative_point()
        segment=segments[int(edges.nearest(point))]
        a,b=segment.coords
        cross=(b[0]-a[0])*(point.y-a[1])-(b[1]-a[1])*(point.x-a[0])
        if cross<0 and polygon.area>1e-14:result.append(polygon)
    return result


class GeographicCoordinates:
    """Adattatore per lo scrittore: questi punti sono gia lon/lat, non metri locali."""
    def to_latlon(self,x,y):
        """Mantiene la precisione E7 e l'ordine atteso dal codec."""
        return y,x


def write_coastal_water(writer,coverage):
    """Prepara una volta il mare del settore e lo salva come normali superfici d'acqua."""
    from world_builder.sources.processed import LAYERS
    connection=writer.connection
    paths=[]
    for (geometry,) in connection.execute('SELECT geometry FROM features WHERE layer=?',(LAYERS.index('coastlines'),)):
        paths.extend(decode_paths(geometry))
    projector=GeographicCoordinates()
    count=0
    for polygon in sea_polygons(paths,coverage.bounds):
        rings=[list(polygon.exterior.coords)[:-1],*[list(r.coords)[:-1] for r in polygon.interiors]]
        identity='sea:'+sha256(polygon.wkb).hexdigest()[:20]
        writer.store('water',{'id':identity,'kind':'sea','source':'osm-coastline'},'polygon',rings,projector)
        count+=1
    return count
