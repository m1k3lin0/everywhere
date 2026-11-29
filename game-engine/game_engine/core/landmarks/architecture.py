"""Archetipi storici riutilizzabili: cupole, chiese, castelli e piccoli monumenti."""

from math import cos, sin, tau
from .mesh import Mesh, FootprintFrame, circle, dome, footprint_roof, footprint_walls, STONE, PALE
from math import sqrt


def safe_anchor(building, frame, u, v, radius):
    """Colloca un dettaglio solo se il suo basamento e interamente nell'impronta, fuori dai cortili."""
    from shapely.geometry import Polygon, Point
    x, y, _ = frame.point(u, v)
    return (x, y) if Polygon(building.outer, building.holes).covers(Point(x, y).buffer(radius)) else None


def build_church(building):
    """Mantiene l'impronta e aggiunge tetto a falde, campanile e croce, entro l'altezza prevista."""
    frame, h = FootprintFrame.fit(building.outer), building.height
    body = Mesh("church-masonry", (.72,.66,.54,1))
    footprint_walls(body, building, h*.58)
    yield body.finish()
    roof = Mesh("church-pitched-roof", (.55,.31,.23,1))
    footprint_roof(roof, building, lambda x,y: h*(.58+.19*max(0,1-abs(frame.local(x,y)[1]))))
    yield roof.finish()
    tower = Mesh("bell-tower", PALE)
    radius = min(frame.b*.18, frame.a*.16)
    anchor = safe_anchor(building, frame, -.67, 0, radius) or safe_anchor(building, frame, .67, 0, radius)
    if anchor:
        x,y = anchor
        tower.prism([(x-radius,y-radius),(x+radius,y-radius),(x+radius,y+radius),(x-radius,y+radius)], 0, h*.88)
        roof_ring = circle(x,y,radius*1.4,4)
        for a,b in zip(roof_ring, roof_ring[1:]+roof_ring[:1]):
            tower.triangle((*a,h*.88), (*b,h*.88), (x,y,h*.97))
        from .mesh import beam
        beam(tower, (x,y,h*.93), (x,y,h), max(.2,radius*.13))
        beam(tower, (x-radius*.4,y,h*.97), (x+radius*.4,y,h*.97), max(.2,radius*.13))
    yield tower.finish()


def build_mosque(building):
    """Genera cupola e minareti come archetipo, senza pretendere una ricostruzione del singolo luogo."""
    frame, h = FootprintFrame.fit(building.outer), building.height
    body = Mesh("mosque-body", (.81,.76,.64,1))
    footprint_walls(body, building, h*.45)
    footprint_roof(body, building, h*.45)
    yield body.finish()
    roof = Mesh("mosque-dome", (.39,.53,.48,1))
    radius = frame.b*.55
    anchor = safe_anchor(building, frame, 0, 0, radius)
    if anchor:
        dome(roof, *anchor, radius, h*.45, h*.4)
    yield roof.finish()
    towers = Mesh("minarets", PALE)
    for u,v in ((-.7,-.65),(.7,.65)):
        radius = min(frame.a,frame.b)*.09
        anchor = safe_anchor(building, frame, u,v,radius)
        if anchor:
            x,y = anchor
            towers.prism(circle(x,y,radius,12), 0,h*.92)
            for a,b in zip(circle(x,y,radius,12),circle(x,y,radius,12)[1:]+circle(x,y,radius,12)[:1]):
                towers.triangle((*a,h*.92),(*b,h*.92),(x,y,h))
    yield towers.finish()


def build_castle(building):
    """Distingue mura merlate e torri, lasciando intatti i cortili mappati."""
    frame, h = FootprintFrame.fit(building.outer), building.height
    walls = Mesh("castle-walls", (.57,.55,.46,1))
    footprint_walls(walls, building, h*.6)
    footprint_roof(walls, building, h*.6)
    yield walls.finish()
    towers = Mesh("castle-towers", (.66,.63,.52,1))
    radius = min(frame.a,frame.b)*.18
    for u,v in ((-.65,-.6),(-.65,.6),(.65,-.6),(.65,.6)):
        anchor = safe_anchor(building,frame,u,v,radius)
        if anchor:
            x,y = anchor
            towers.prism(circle(x,y,radius,16), 0,h*.88)
            for i in range(8):
                a=tau*i/8
                cx,cy=x+radius*.8*cos(a),y+radius*.8*sin(a)
                r=radius*.19
                towers.prism([(cx-r,cy-r),(cx+r,cy-r),(cx+r,cy+r),(cx-r,cy+r)],h*.88,h)
    yield towers.finish()


def build_pantheon(building):
    """Cupola aperta sull'oculo e portico a colonne, adattati al corpo circolare dominante."""
    from shapely.geometry import Polygon, Point
    frame, h = FootprintFrame.fit(building.outer), building.height
    poly = Polygon(building.outer)
    candidates = [frame.point(u,v)[:2] for u in (-.3,-.15,0,.15,.3) for v in (-.2,0,.2)]
    center = max(candidates, key=lambda p: Point(p).distance(poly.boundary) if poly.covers(Point(p)) else -1)
    radius = Point(center).distance(poly.boundary)*.97
    base = Mesh("pantheon-drum", (.65,.57,.44,1))
    footprint_walls(base, building, h*.47)
    footprint_roof(base, building, h*.47)
    yield base.finish()
    cupola = Mesh("coffered-dome", (.68,.64,.54,1))
    oculus = bool(building.landmark.parameter("oculus", True))
    dome(cupola,*center,radius,h*.47,h*.50,oculus=oculus,sides=48)
    yield cupola.finish()
    if oculus:
        opening = Mesh("oculus-dark-interior", (.12,.12,.10,1))
        opening.prism(circle(*center,radius*.14,32),h*.47+.01,h*.48)
        yield opening.finish()
    columns = Mesh("pantheon-portico", PALE)
    direction = -1 if frame.local(*center)[0] >= 0 else 1
    for i in range(8):
        anchor = safe_anchor(building,frame,direction*.85,(i-3.5)*.19,frame.b*.04)
        if anchor:
            columns.prism(circle(*anchor,frame.b*.04,12),0,h*.43)
    yield columns.finish()


def build_pyramid(building):
    """Crea quattro facce inclinate; il modello sostituisce completamente il tetto piatto."""
    frame, h = FootprintFrame.fit(building.outer), building.height
    corners = [(-1,-1),(1,-1),(1,1),(-1,1)]
    for side in range(4):
        part = Mesh(f"pyramid-face-{side}", (.77-side*.025,.66-side*.02,.44-side*.015,1))
        a,b = corners[side],corners[(side+1)%4]
        part.triangle(frame.point(*a),frame.point(*b),frame.point(0,0,h))
        yield part.finish()


def build_ruins(building):
    """Rende visibile il perimetro come muri bassi e irregolari, evitando un tetto generico."""
    walls = Mesh("ruined-masonry", (.57,.52,.40,1))
    for ring in (building.outer,*building.holes):
        for i,(a,b) in enumerate(zip(ring,(*ring[1:],ring[0]))):
            h = building.height*(.25+.05*(i%4))
            walls.quad((*a,0),(*b,0),(*b,h),(*a,h))
    yield walls.finish()


def build_small_monument(building):
    """Genera basamenti e sagome per obelischi, statue e fontane identificate dai tag."""
    frame,h = FootprintFrame.fit(building.outer),building.height
    model = building.landmark.model
    base = Mesh("monument-plinth", (.72,.68,.58,1))
    footprint_walls(base,building,h*.12)
    footprint_roof(base,building,h*.12)
    yield base.finish()
    shape = Mesh("monument", PALE)
    r = min(frame.a,frame.b)
    x,y = frame.cx,frame.cy
    if model == "fountain":
        water = Mesh("fountain-water", (.21,.50,.63,1))
        water.prism(circle(x,y,r*.9,32),h*.12+.02,h*.13)
        yield water.finish()
        shape.prism(circle(x,y,r*.12,12),h*.13,h*.65)
        shape.prism(circle(x,y,r*.42,24),h*.55,h*.62)
        dome(shape,x,y,r*.16,h*.65,h*.26)
    elif model == "obelisk":
        ring = [(x-r*.3,y-r*.3),(x+r*.3,y-r*.3),(x+r*.3,y+r*.3),(x-r*.3,y+r*.3)]
        shape.prism(ring,h*.12,h*.84)
        for a,b in zip(ring,(*ring[1:],ring[0])):
            shape.triangle((*a,h*.84),(*b,h*.84),(x,y,h))
    else:
        from .mesh import beam
        shape.prism(circle(x,y,r*.4,8),h*.12,h*.32)
        for side in (-1,1):beam(shape,(x+side*r*.12,y,h*.32),(x+side*r*.10,y,h*.56),r*.16)
        shape.prism(((x-r*.22,y-r*.14),(x+r*.22,y-r*.14),(x+r*.22,y+r*.14),(x-r*.22,y+r*.14)),h*.52,h*.80)
        shape.prism(((x-r*.16,y-r*.16),(x+r*.16,y-r*.16),(x+r*.16,y+r*.16),(x-r*.16,y+r*.16)),h*.80,h)
        for side in (-1,1):beam(shape,(x+side*r*.2,y,h*.74),(x+side*r*.4,y,h*.55),r*.12)
    yield shape.finish()


def build_arch(building):
    """Portale a pilastri e volta curva per archi e porte storiche riconosciuti dai tag."""
    frame,h=FootprintFrame.fit(building.outer),building.height
    stone=Mesh("arch-piers",PALE)
    for lo,hi in ((-1,-.60),(.60,1)):
        ring=[frame.point(u,v)[:2] for u,v in ((lo,-1),(hi,-1),(hi,1),(lo,1))]
        stone.prism(ring,0,h*.88)
    yield stone.finish()
    vault=Mesh("arch-vault",(.72,.67,.55,1))
    for i in range(12):
        a,b=-1+i/6,-1+(i+1)/6
        za,zb=h*(.48+.29*sqrt(max(0,1-a*a))),h*(.48+.29*sqrt(max(0,1-b*b)))
        p,q=frame.point(a*.6,-1,za),frame.point(b*.6,-1,zb)
        r,s=frame.point(a*.6,1,za),frame.point(b*.6,1,zb)
        pa,pb=frame.point(a*.6,-1,h*.88),frame.point(b*.6,-1,h*.88)
        ra,rb=frame.point(a*.6,1,h*.88),frame.point(b*.6,1,h*.88)
        vault.quad(p,q,pb,pa)
        vault.quad(s,r,ra,rb)
        vault.quad(r,s,q,p)
        vault.quad(pa,pb,rb,ra)
    yield vault.finish()
    crown=Mesh("arch-attic",(.78,.72,.61,1))
    ring=[frame.point(u,v)[:2] for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
    crown.prism(ring,h*.88,h)
    yield crown.finish()
