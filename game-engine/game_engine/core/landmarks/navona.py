"""Fontana dei Quattro Fiumi: ricetta offline riconoscibile e stilizzata, non rilievo fotogrammetrico."""
from math import cos,sin,tau
from .mesh import Mesh,FootprintFrame,beam


def build_four_rivers(building):
    """Vasca lobata, scogliera, quattro figure e obelisco: dettagli distintivi della fontana."""
    f=FootprintFrame.fit(building.outer);h=building.height
    def ring(radius,count=32):
        """Segue il volume OSM disponibile con una sagoma lobata contenuta nell'ingombro."""
        return tuple(f.point(cos(tau*i/count)*radius*(.86-.09*cos(tau*i/count*4)),sin(tau*i/count)*radius*(.86-.09*cos(tau*i/count*4)))[:2] for i in range(count))
    basin=Mesh('navona-scalloped-basin',(.95,.85,.64,1));basin.prism(ring(1),0,h*.028);yield basin.finish()
    water=Mesh('navona-water',(.15,.76,.93,1));water.prism(ring(.9),h*.029,h*.032);yield water.finish()
    rock=Mesh('navona-travertine',(.86,.80,.62,1))
    for u,v in ((-.18,-.18),(.18,-.18),(-.18,.18),(.18,.18)):
        points=tuple(f.point(u+x,v+y)[:2] for x,y in ((-.22,-.16),(.19,-.20),(.22,.13),(-.18,.23)))
        rock.prism(points,h*.035,h*.15)
    yield rock.finish()
    figures=Mesh('navona-four-rivers',(.99,.94,.80,1))
    for u,v in ((-.45,-.35),(.45,-.35),(-.45,.35),(.45,.35)):
        x,y,_=f.point(u,v);r=min(f.a,f.b)*.065
        figures.prism(((x-r,y-r),(x+r,y-r),(x+r,y+r),(x-r,y+r)),h*.09,h*.16)
        figures.prism(((x-r*.7,y-r*.7),(x+r*.7,y-r*.7),(x+r*.7,y+r*.7),(x-r*.7,y+r*.7)),h*.16,h*.20)
        beam(figures,(x,y,h*.14),(x+r*2,y+r,h*.18),max(.08,r*.5))
    yield figures.finish()
    shaft=Mesh('navona-obelisk',(.96,.73,.45,1));r=min(f.a,f.b)*.065;x,y=f.cx,f.cy
    points=((x-r,y-r),(x+r,y-r),(x+r,y+r),(x-r,y+r));shaft.prism(points,h*.15,h*.94)
    for a,b in zip(points,points[1:]+points[:1]):shaft.triangle((*a,h*.94),(*b,h*.94),(x,y,h))
    yield shaft.finish()
