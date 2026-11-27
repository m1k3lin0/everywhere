"""Torri a logge inclinate e strutture a traliccio, senza nodi del motore grafico."""

from math import cos, sin, radians, tan, tau
from dataclasses import replace
from .mesh import Mesh, FootprintFrame, beam, PALE
from .amphitheatre import arcades


def build_arcaded_tower(building):
    """Cilindro con logge sovrapposte e inclinazione parametrica per la Torre di Pisa."""
    frame,h = FootprintFrame.fit(building.outer),building.height
    params = dict(building.landmark.parameters)
    levels=max(1,min(9,int(params.get("levels",7))))
    bays=max(8,min(32,int(params.get("bays",20))))
    lean=tan(radians(float(params.get("lean_degrees",0))))

    def point(angle,factor,z):
        """Trasla progressivamente ogni sezione: la pendenza interessa anche le logge."""
        return frame.point(cos(angle)*factor+z*lean/frame.a,sin(angle)*factor,z)

    core = Mesh("leaning-core", (.66,.63,.54,1))
    for i in range(32):
        a,b=tau*i/32,tau*(i+1)/32
        core.quad(point(a,.78,0),point(b,.78,0),point(b,.78,h*.91),point(a,.78,h*.91))
        core.quad(point(a,1,0),point(b,1,0),point(b,1,h*.08),point(a,1,h*.08))
    yield core.finish()
    for level in range(levels):
        mesh=Mesh(f"tower-loggia-{level}",PALE)
        bottom=h*(.08+level*.81/levels)
        row=h*.81/levels
        arcades(mesh,point,bays,bottom,row,lambda angle:h)
        for i in range(32):
            a,b=tau*i/32,tau*(i+1)/32
            z=bottom+row
            mesh.quad(point(a,.77,z),point(b,.77,z),point(b,1.05,z),point(a,1.05,z))
        yield mesh.finish()
    roof=Mesh("belfry-roof",(.76,.72,.63,1))
    center=frame.point(h*lean/frame.a,0,h*.98)
    for i in range(32):
        roof.triangle(point(tau*i/32,1,h*.91),point(tau*(i+1)/32,1,h*.91),center)
    yield roof.finish()


def build_lattice_tower(building):
    """Quattro gambe rastremate, controventi e piattaforme per una silhouette tipo Eiffel."""
    frame,h=FootprintFrame.fit(building.outer),building.height
    levels=((0,1),(.30,.42),(.60,.17),(.91,.035))
    if building.landmark.parameter("profile")=="straight":
        levels=((0,1),(.30,1),(.60,1),(.91,.85))
    corners=((-1,-1),(1,-1),(1,1),(-1,1))
    for level,((z0,r0),(z1,r1)) in enumerate(zip(levels,levels[1:])):
        mesh=Mesh(f"iron-lattice-{level}",(.39,.31,.24,1))
        for u,v in corners:
            beam(mesh,frame.point(u*r0,v*r0,h*z0),frame.point(u*r1,v*r1,h*z1),max(.5,frame.b*.045))
        for side,(a,b) in enumerate(zip(corners,(*corners[1:],corners[0]))):
            for row in range(5):
                t,s=row/5,(row+1)/5
                rt,rs=r0+(r1-r0)*t,r0+(r1-r0)*s
                zt,zs=h*(z0+(z1-z0)*t),h*(z0+(z1-z0)*s)
                beam(mesh,frame.point(a[0]*rt,a[1]*rt,zt),frame.point(b[0]*rs,b[1]*rs,zs),max(.22,frame.b*.014))
                beam(mesh,frame.point(b[0]*rt,b[1]*rt,zt),frame.point(a[0]*rs,a[1]*rs,zs),max(.22,frame.b*.014))
        yield mesh.finish()
    platforms=Mesh("observation-decks",(.46,.37,.27,1))
    for z,r in ((.30,.46),(.60,.21),(.91,.075)):
        ring=[frame.point(u*r,v*r)[:2] for u,v in corners]
        platforms.prism(ring,h*z,h*z+max(.6,h*.006))
    beam(platforms,frame.point(0,0,h*.91),frame.point(0,0,h),max(.4,frame.b*.025))
    yield platforms.finish()


def build_tower(building):
    """Archetipo automatico di torre: usa il footprint e il tetto, senza assumere logge o inclinazioni."""
    from .osm_buildings import build_osm_building
    tags=dict(building.tags)
    tags.setdefault("roof:shape",building.landmark.parameter("roof_shape","flat"))
    if tags["roof:shape"] != "flat":
        tags.setdefault("roof:height",str(building.height*.15))
    yield from build_osm_building(replace(building,tags=tuple(sorted(tags.items()))))
