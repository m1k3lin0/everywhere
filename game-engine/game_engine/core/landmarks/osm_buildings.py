"""Volumi e coperture da Simple 3D Buildings, senza identita note o motore grafico."""

from dataclasses import replace
from game_engine.core.visual_theme import WALL_LIGHT,FLAT_ROOF_COLOR,TILE_ROOF_COLORS
from math import cos,sin,tau,pi,radians,sqrt,tan,isfinite
from .mesh import Mesh,FootprintFrame,footprint_roof
from world_builder.models import BuildingPart
from world_builder.landmarks.inference import positive_number

COLORS = {"red":(.65,.24,.18,1),"brown":(.43,.30,.19,1),"white":(.86,.84,.78,1),
          "grey":(.55,.56,.54,1),"gray":(.55,.56,.54,1),"black":(.22,.23,.23,1),
          "green":(.30,.48,.35,1),"blue":(.30,.44,.57,1),"yellow":(.82,.71,.44,1),
          "beige":(.76,.70,.57,1),"tan":(.72,.60,.43,1),"silver":(.66,.69,.68,1)}


def osm_color(value,default):
    """Legge i colori comuni e #RRGGBB; valori non riconosciuti usano la palette locale."""
    value=str(value or "").lower().strip()
    if value in COLORS:
        return COLORS[value]
    if len(value)==7 and value.startswith("#"):
        try:
            return tuple(int(value[i:i+2],16)/255 for i in (1,3,5))+(1,)
        except ValueError:
            pass
    return default


def bearing(value):
    """Interpreta gradi o punti cardinali OSM, misurati da nord in senso orario."""
    names={name:i*45 for i,name in enumerate(("N","NE","E","SE","S","SW","W","NW"))}
    text=str(value).strip().upper()
    if text in names:
        return names[text]
    try:
        angle=float(text)
        return angle%360 if isfinite(angle) else None
    except ValueError:
        return None


def aligned_frame(ring,angle):
    """Misura il footprint lungo una direzione del tetto, senza ruotare le geometrie OSM."""
    c,s=cos(angle),sin(angle)
    xs=[x*c+y*s for x,y in ring]
    ys=[-x*s+y*c for x,y in ring]
    u,v=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
    return FootprintFrame(u*c-v*s,u*s+v*c,angle,max(.01,(max(xs)-min(xs))/2),max(.01,(max(ys)-min(ys))/2))


def roof_frame(part):
    """La direzione identifica il versante, l'orientamento along/across il colmo."""
    tags=dict(part.tags)
    frame=FootprintFrame.fit(part.outer)
    heading=bearing(tags.get("roof:direction"))
    if heading is not None:
        return aligned_frame(part.outer,-radians(heading))
    if tags.get("roof:orientation")=="across":
        return aligned_frame(part.outer,frame.angle+pi/2)
    return frame


def volume_for(building):
    """Ricava un volume singolo quando OSM descrive il tetto ma non le parti separate."""
    tags=dict(building.tags)
    shape=tags.get("roof:shape", "flat")
    available=max(.1,building.height-building.min_height)
    roof=positive_number(tags.get("roof:height"))
    if roof is None and positive_number(tags.get("roof:levels")):
        roof=positive_number(tags["roof:levels"])*3.2
    if roof is None:
        angle=positive_number(tags.get("roof:angle"))
        if angle is not None and angle < 89:
            roof=min(FootprintFrame.fit(building.outer).a,FootprintFrame.fit(building.outer).b)*tan(radians(angle))
    if roof is None:
        roof=0 if shape=="flat" else available*.3
    return BuildingPart(building.id,building.outer,building.holes,building.height,building.min_height,
                        shape,min(max(0,roof),available),building.tags)


def polygons(geometry):
    """Visita i poligoni di una differenza/intersezione senza emettere segmenti residui."""
    if geometry.geom_type=="Polygon":
        yield geometry
    elif hasattr(geometry,"geoms"):
        for child in geometry.geoms:
            yield from polygons(child)


def split_roof(polygon,lines):
    """Inserisce colmi e spigoli nei poligoni prima di triangolare i versanti."""
    from shapely.ops import split
    pieces=[polygon]
    for line in lines:
        divided=[]
        for piece in pieces:
            divided.extend(polygons(split(piece,line)))
        pieces=divided
    return pieces


def roof_triangles(mesh,polygon,height):
    """Triangola soltanto superfici interne, lasciando aperti tutti i cortili."""
    from shapely.ops import triangulate
    for triangle in triangulate(polygon):
        if polygon.covers(triangle):
            mesh.triangle(*((x,y,height(x,y)) for x,y in list(triangle.exterior.coords)[:3]))


def curved_triangle(mesh,triangle,footprint):
    """Ritaglia una faccia curva sul footprint e sui fori, interpolando la quota del suo piano."""
    from shapely.geometry import Polygon
    a,b,c=triangle
    denominator=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
    if abs(denominator)<1e-10:
        return
    clipped=Polygon([(p[0],p[1]) for p in triangle]).intersection(footprint)

    def height(x,y):
        """Mantiene il piano della faccia dopo il ritaglio, senza spostare il tetto."""
        u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/denominator
        v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/denominator
        return u*a[2]+v*b[2]+(1-u-v)*c[2]
    for part in polygons(clipped):
        roof_triangles(mesh,part,height)


def curved_roof(mesh,part,frame,base,roof_height,polygon):
    """Genera cupole, tetti conici e bulbi a cipolla da un profilo generale, non da nomi noti."""
    shape=part.roof_shape
    if shape=="conical":
        profile=((1,0),(0,1))
    elif shape=="onion":
        profile=((.65,0),(.9,.2),(1,.4),(.72,.6),(.28,.82),(0,1))
    else:
        profile=tuple((cos(pi*i/16),sin(pi*i/16)) for i in range(9))
    # Il basamento copre gli angoli quando una cupola poggia su una pianta rettangolare.
    roof_triangles(mesh,polygon,lambda x,y:base)
    for (r0,z0),(r1,z1) in zip(profile,profile[1:]):
        for i in range(32):
            a,b=tau*i/32,tau*(i+1)/32
            quad=(frame.point(cos(a)*r0,sin(a)*r0,base+z0*roof_height),
                  frame.point(cos(b)*r0,sin(b)*r0,base+z0*roof_height),
                  frame.point(cos(b)*r1,sin(b)*r1,base+z1*roof_height),
                  frame.point(cos(a)*r1,sin(a)*r1,base+z1*roof_height))
            curved_triangle(mesh,(quad[0],quad[1],quad[2]),polygon)
            curved_triangle(mesh,(quad[0],quad[2],quad[3]),polygon)


def planar_roof(mesh,part,frame,base,roof_height,polygon):
    """Costruisce falde e colmi misurati, compresi tetti a padiglione e a botte."""
    if roof_height<=0 or part.roof_shape=="flat":
        roof_triangles(mesh,polygon,lambda x,y:base)
        return  # Un tetto piano non ha frontoni: evita 16 facce degeneri per lato.
    from shapely.geometry import LineString
    shape=part.roof_shape
    lines=[]
    if shape in ("gabled","hipped","pyramidal"):
        lines.append(LineString([frame.point(-3,0)[:2],frame.point(3,0)[:2]]))
    if shape=="pyramidal":
        for sign in (-1,1):
            lines.append(LineString([frame.point(-3,-3*sign)[:2],frame.point(3,3*sign)[:2]]))
    if shape=="hipped":
        ridge=max(0,1-frame.b/frame.a)
        for sign in (-1,1):
            lines.append(LineString([frame.point(sign,-1)[:2],frame.point(sign*ridge,0)[:2],frame.point(sign,1)[:2]]))
    if shape=="round":
        for i in range(1,12):
            v=-1+i/6
            lines.append(LineString([frame.point(-3,v)[:2],frame.point(3,v)[:2]]))

    def height(x,y):
        """Valuta il profilo nel riferimento del tetto; la quota massima resta height di OSM."""
        u,v=frame.local(x,y)
        if shape=="gabled":
            factor=1-abs(v)
        elif shape=="pyramidal":
            factor=1-max(abs(u),abs(v))
        elif shape=="hipped":
            factor=min(1,(1-abs(u))*frame.a/max(.01,frame.b),1-abs(v))
        elif shape=="skillion":
            factor=(1-v)/2
        elif shape=="round":
            factor=sqrt(max(0,1-v*v))
        else:
            factor=0
        return base+roof_height*max(0,min(1,factor))
    for piece in split_roof(polygon,lines):
        roof_triangles(mesh,piece,height)
    # I frontoni chiudono lo spazio fra pareti e falde, anche lungo i cortili.
    for ring in (part.outer,*part.holes):
        for a,b in zip(ring,(*ring[1:],ring[0])):
            # Campionamento evita frontoni mancanti quando il colmo cade a meta lato.
            samples=[(a[0]+(b[0]-a[0])*i/8,a[1]+(b[1]-a[1])*i/8) for i in range(9)]
            for p,q in zip(samples,samples[1:]):
                mesh.quad((*p,base),(*q,base),(*q,height(*q)),(*p,height(*p)))


def build_osm_building(building):
    """Rispetta parti, min_height, tetti e colori descritti da OSM; non consulta il catalogo."""
    from shapely.geometry import Polygon
    for part in building.parts or (volume_for(building),):
        tags=dict(part.tags)
        shape=part.roof_shape
        roof_height=part.roof_height if shape!="flat" else 0
        base=max(part.min_height,part.height-roof_height)
        roof_only=tags.get("building:part")=="roof"
        color=osm_color(tags.get("building:colour",tags.get("building:color")),WALL_LIGHT)
        walls=Mesh(part.id+"-osm-walls",color)
        if not roof_only:
            for ring in (part.outer,*part.holes):
                walls.prism(list(ring),part.min_height,base,cap=False)
        if walls.faces:
            yield walls.finish()
        roof_color=osm_color(tags.get("roof:colour",tags.get("roof:color")),
                             FLAT_ROOF_COLOR if shape=="flat" else TILE_ROOF_COLORS[0])
        roof=Mesh(part.id+"-osm-roof-"+shape,roof_color)
        polygon=Polygon(part.outer,part.holes)
        frame=roof_frame(part) if roof_height>0 else None
        if shape in ("dome","onion","conical") and roof_height>0:
            curved_roof(roof,part,frame,base,roof_height,polygon)
        else:
            planar_roof(roof,part,frame,base,roof_height,polygon)
        yield roof.finish()
